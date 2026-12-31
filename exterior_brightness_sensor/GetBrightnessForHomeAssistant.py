#!/usr/bin/env python3

# File: local_apps\exterior_brightness_sensor\GetBrightnessForHomeAssistant.py

# Read the add-on configuration, sample a camera frame, calculate brightness,
# publish the result to MQTT, and update the watchdog heartbeat.

import json
import os
import random
import signal
import subprocess
import time
from urllib.parse import urlparse, urlunparse

import numpy as np
from PIL import Image, ImageDraw
from paho.mqtt import client as mqtt_client

VERSION = "2026.12.12"

HEARTBEAT_FILE = "/run/exterior_brightness_heartbeat"
TIMEOUT_FILE = "/run/heartbeat_timeout"

# Bound both network operations with subprocess timeouts.
FFPROBE_TIMEOUT_SECONDS = 20
FFMPEG_TIMEOUT_SECONDS = 25
SUBPROCESS_STOP_GRACE_SECONDS = 2

# Fail over only after repeated primary-camera failures spanning at least
# five minutes. Once on the backup, test the primary every five minutes and
# require three successful tests before switching back.
PRIMARY_FAILURE_THRESHOLD = 3
PRIMARY_FAILURE_DURATION_SECONDS = 300
PRIMARY_RECOVERY_CHECK_INTERVAL_SECONDS = 300
PRIMARY_RECOVERY_SUCCESS_THRESHOLD = 3

_active_process_groups = set()
_cached_dimensions = {}
_last_brightness_by_camera = {}


def redact_password(url: str) -> str:
    """Return a URL with any password removed."""
    parsed = urlparse(url)
    if not parsed.username:
        return url

    host = parsed.hostname or ""
    netloc = (
        f"{parsed.username}:*REDACTED*@{host}"
        if parsed.password
        else f"{parsed.username}@{host}"
    )
    if parsed.port:
        netloc += f":{parsed.port}"

    return urlunparse(
        (
            parsed.scheme,
            netloc,
            parsed.path or "",
            parsed.params or "",
            parsed.query or "",
            parsed.fragment or "",
        )
    )


def _terminate_process_group(pgid: int) -> None:
    """Stop a subprocess and any descendants in its private process group."""
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except Exception as exc:
        print(f"Could not send SIGTERM to process group {pgid}: {exc}")

    deadline = time.monotonic() + SUBPROCESS_STOP_GRACE_SECONDS
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)

    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except Exception as exc:
        print(f"Could not send SIGKILL to process group {pgid}: {exc}")


def _handle_termination(signum, _frame) -> None:
    """Ensure FFmpeg children do not survive a watchdog service restart."""
    print(f"Received signal {signum}; stopping active FFmpeg processes...")
    for pgid in tuple(_active_process_groups):
        _terminate_process_group(pgid)
    raise SystemExit(128 + signum)


def run_command(command, timeout_seconds: int, operation: str) -> bytes:
    """Run a command in its own process group with a hard timeout."""
    proc = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    pgid = proc.pid
    _active_process_groups.add(pgid)

    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            print(
                f"{operation} timed out after {timeout_seconds}s; terminating process group"
            )
            _terminate_process_group(pgid)
            stdout, stderr = proc.communicate()
            raise TimeoutError(f"{operation} exceeded {timeout_seconds}s")

        if proc.returncode != 0:
            detail = stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"{operation} exited with status {proc.returncode}: {detail[-1500:]}"
            )
        return stdout
    finally:
        _active_process_groups.discard(pgid)


def heartbeat() -> None:
    """Write the current timestamp after a completed sampling cycle."""
    now = int(time.time())
    try:
        with open(HEARTBEAT_FILE, "w", encoding="ascii") as stream:
            stream.write(str(now))
            stream.flush()
            os.fsync(stream.fileno())
    except Exception as exc:
        print(f"Failed to write heartbeat: {exc}")


def save_debug_frame(frame, name, crop=None) -> None:
    """Save a PNG to /share when optional debug-frame saving is enabled."""
    if not debug_save_frames:
        return
    if not os.path.ismount("/share"):
        print("Waiting for /share mount...")
        return

    try:
        os.makedirs(debug_path, exist_ok=True)
        frame_uint8 = frame.astype(np.uint8)
        timestamp = int(time.time())
        png_path = os.path.join(debug_path, f"{timestamp}_{name}.png")

        if frame_uint8.ndim == 2:
            image = Image.fromarray(frame_uint8, mode="L")
        else:
            image = Image.fromarray(frame_uint8, mode="RGB")

        if crop:
            x, y, width, height = crop
            ImageDraw.Draw(image).rectangle(
                [(x, y), (x + width, y + height)], outline="red", width=3
            )

        image.save(png_path)
        print(f"Saved debug PNG: {png_path}")
    except Exception as exc:
        print(f"Failed to save debug frame: {exc}")


def smooth_brightness(value, camera_key):
    """Smooth readings independently so camera changes do not blend scales."""
    previous = _last_brightness_by_camera.get(camera_key)
    if previous is None:
        _last_brightness_by_camera[camera_key] = value
        return value

    alpha = 0.25
    max_delta = 10
    smoothed = alpha * value + (1 - alpha) * previous
    delta = smoothed - previous
    if abs(delta) > max_delta:
        smoothed = previous + np.sign(delta) * max_delta

    _last_brightness_by_camera[camera_key] = smoothed
    return smoothed


def reset_brightness_smoothing(camera_key):
    """Start a fresh smoothing series after changing camera sources."""
    _last_brightness_by_camera.pop(camera_key, None)


def probe_dimensions(video_path):
    """Probe and cache dimensions independently for each camera URL."""
    if video_path in _cached_dimensions:
        return _cached_dimensions[video_path]

    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type,width,height",
        "-of",
        "json",
        video_path,
    ]

    try:
        raw = run_command(command, FFPROBE_TIMEOUT_SECONDS, "ffprobe")
        probe = json.loads(raw.decode("utf-8"))
        stream = next(s for s in probe["streams"] if s.get("codec_type") == "video")
        width, height = int(stream["width"]), int(stream["height"])
        if width <= 0 or height <= 0:
            raise ValueError(f"Invalid video dimensions: {width}x{height}")
        _cached_dimensions[video_path] = (width, height)
        print(
            f"Camera dimensions detected for {redact_password(video_path)}: {width}x{height}"
        )
        return width, height
    except Exception as exc:
        print(
            f"Failed to probe video dimensions for {redact_password(video_path)}: {exc}"
        )
        return None, None


def video_brightness(video_path, crop=None, camera_label="camera"):
    """Extract one frame and calculate raw average brightness."""
    width, height = probe_dimensions(video_path)
    if not width or not height:
        print(f"Could not determine {camera_label} camera video dimensions")
        return None

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        "0",
        "-i",
        video_path,
        "-frames:v",
        "1",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]

    try:
        output = run_command(
            command, FFMPEG_TIMEOUT_SECONDS, f"{camera_label} FFmpeg frame extraction"
        )
    except Exception as exc:
        print(f"Error reading {camera_label} camera frame: {exc}")
        return None

    frame_data = np.frombuffer(output, dtype=np.uint8)
    expected_size = width * height * 3
    if frame_data.size != expected_size:
        print(
            f"Unexpected {camera_label} frame size: received {frame_data.size} bytes; "
            f"expected {expected_size}"
        )
        return None

    frame = frame_data.reshape((height, width, 3))

    # A missing crop means use the complete frame. This is the default for
    # the backup camera, but optional backup crop coordinates are supported.
    if crop:
        x, y, crop_width, crop_height = crop
        if (
            x < 0
            or y < 0
            or crop_width <= 0
            or crop_height <= 0
            or x + crop_width > width
            or y + crop_height > height
        ):
            print(
                f"{camera_label} crop {crop} is outside frame bounds {width}x{height}"
            )
            return None
        cropped = frame[y : y + crop_height, x : x + crop_width]
        if cropped.size == 0:
            print(f"{camera_label} crop produced an empty frame")
            return None
    else:
        cropped = frame

    grey = np.dot(cropped[..., :3], [0.299, 0.587, 0.114])
    brightness = float(np.average(grey))
    save_debug_frame(frame, f"{camera_label}_{brightness:.1f}", crop)
    return brightness


def parse_crop(config_section, section_name):
    """Read an optional crop; require all four coordinates when any are set."""
    keys = ("crop-x", "crop-y", "crop-width", "crop-height")
    present = [
        key in config_section and config_section.get(key) is not None for key in keys
    ]
    if not any(present):
        return None
    if not all(present):
        print(f"  - {section_name} crop is incomplete; cropping disabled")
        return None

    try:
        crop_value = tuple(int(config_section[key]) for key in keys)
    except (TypeError, ValueError):
        print(f"  - {section_name} crop contains invalid values; cropping disabled")
        return None

    if (
        crop_value[0] < 0
        or crop_value[1] < 0
        or crop_value[2] <= 0
        or crop_value[3] <= 0
    ):
        print(f"  - {section_name} crop values are invalid; cropping disabled")
        return None
    return crop_value


def scale_brightness(brightness, scale_minimum, scale_maximum, camera_label):
    """Convert raw brightness to a clamped percentage using camera-specific limits."""
    brightness_percent = (
        (brightness - scale_minimum) * 100 / (scale_maximum - scale_minimum)
    )
    if brightness_percent > 100:
        print(
            f"{camera_label} scale_maximum ({scale_maximum}) is too low "
            f"for brightness {brightness}; clamping to 100%"
        )
        brightness_percent = 100.0
    elif brightness_percent < 0:
        print(
            f"{camera_label} scale_minimum ({scale_minimum}) is too high "
            f"for brightness {brightness}; clamping to 0%"
        )
        brightness_percent = 0.0
    return brightness_percent


def load_config_file():
    print("--------------------------------------------------------")
    configfile_location = "/data/options.json"

    if not os.path.isfile(configfile_location):
        print("Configuration file not found.")
        return None

    try:
        with open(configfile_location, "r", encoding="utf-8") as stream:
            config = json.load(stream)
    except Exception as exc:
        print(f"Error reading configuration: {exc}")
        return None

    print("Configuration:")
    config_valid = True

    global broker, port, client_id, username, password
    global discovery_prefix, home_assistant_name, state_topic
    global camera_url, crop, report_interval_seconds
    global debug_save_frames, debug_path, scale_maximum, scale_minimum
    global backup_camera_url, backup_crop, backup_scale_maximum, backup_scale_minimum

    mqtt_cfg = config.get("mqtt")
    if not mqtt_cfg:
        print("  mqtt parameter is missing")
        return None

    print("  mqtt")
    broker = mqtt_cfg.get("broker", "?")
    port = mqtt_cfg.get("port", 1883)
    client_id = mqtt_cfg.get("client_id", "ffmpeg-python")
    username = mqtt_cfg.get("username", "pi")
    password = mqtt_cfg.get("password")

    print(f"  - broker = {broker}")
    print(f"  - port = {port}")
    print(f"  - client_id = {client_id}")
    print(f"  - username = {username}")
    print("  - password = <redacted>" if password else "  - password missing")
    if not password:
        config_valid = False

    ha_cfg = config.get("home_assistant", {})
    print("  home_assistant")
    discovery_prefix = ha_cfg.get("discovery_prefix")
    print(f"  - discovery_prefix = {discovery_prefix}")

    dev_cfg = config.get("device")
    if not dev_cfg:
        print("  device parameter is missing")
        return None

    print("  device")
    home_assistant_name = dev_cfg.get("name", "Exterior Brightness")
    state_topic = dev_cfg.get("state_topic", "exterior/brightness")
    camera_url = dev_cfg.get("camera_url")
    print(f"  - name = {home_assistant_name}")
    print(f"  - state_topic = {state_topic}")
    if not camera_url:
        print("  - camera_url is missing")
        config_valid = False
    else:
        print(f"  - camera_url = {redact_password(camera_url)}")

    crop = parse_crop(dev_cfg, "primary")
    print(f"  - crop = {crop}")

    report_interval_seconds = int(dev_cfg.get("report_interval_seconds", 300))
    if report_interval_seconds <= 0:
        print("  - report_interval_seconds must be greater than zero")
        config_valid = False
    print(f"  - report_interval_seconds = {report_interval_seconds}")

    scale_maximum = dev_cfg.get("scale_maximum")
    scale_minimum = dev_cfg.get("scale_minimum")
    print(f"  - scale_maximum = {scale_maximum}")
    print(f"  - scale_minimum = {scale_minimum}")
    if scale_maximum is None or scale_minimum is None or scale_maximum <= scale_minimum:
        print("  - primary scale maximum/minimum are missing or invalid")
        config_valid = False

    # The backup section is optional. If supplied, it must include a usable
    # URL and its own scale range because its image brightness can differ.
    backup_cfg = config.get("backup_device") or {}
    backup_camera_url = backup_cfg.get("camera_url")
    backup_crop = parse_crop(backup_cfg, "backup")
    backup_scale_maximum = backup_cfg.get("scale_maximum")
    backup_scale_minimum = backup_cfg.get("scale_minimum")

    print("  backup_device")
    if backup_camera_url:
        print(f"  - camera_url = {redact_password(backup_camera_url)}")
        print(f"  - crop = {backup_crop}")
        print(f"  - scale_maximum = {backup_scale_maximum}")
        print(f"  - scale_minimum = {backup_scale_minimum}")
        if (
            backup_scale_maximum is None
            or backup_scale_minimum is None
            or backup_scale_maximum <= backup_scale_minimum
        ):
            print("  - backup scale maximum/minimum are missing or invalid")
            config_valid = False
    else:
        backup_camera_url = None
        backup_crop = None
        print("  - camera_url missing; backup camera disabled")

    debug_cfg = config.get("debug")
    if debug_cfg is None:
        print("  debug section missing; using defaults")
        debug_save_frames = False
        debug_path = "/share/exterior_brightness_sensor"
    else:
        print("  debug")
        debug_save_frames = debug_cfg.get("save_frames", False)
        debug_path = debug_cfg.get("path", "/share/exterior_brightness_sensor")

    print(f"  - save_frames = {debug_save_frames}")
    print(f"  - path = {debug_path}")
    if not debug_path.startswith("/share/") and debug_path != "/share":
        print(f"Invalid debug path '{debug_path}', using default")
        debug_path = "/share/exterior_brightness_sensor"

    # A recovery check can sample the primary and then the backup in one
    # cycle. Allow enough time for both bounded FFprobe/FFmpeg attempts.
    timeout = max((report_interval_seconds * 2) + 1, 120)
    with open(TIMEOUT_FILE, "w", encoding="ascii") as stream:
        stream.write(str(timeout))

    print("--------------------------------------------------------")
    return config if config_valid else None


def connect_mqtt():
    def on_connect(client, userdata, flags, rc):
        if rc == 0:
            print("Connected to MQTT Broker")
        else:
            print(f"Failed to connect to MQTT Broker, rc={rc}")

    client = mqtt_client.Client(f"{client_id}-{random.randint(0, 1000)}")
    client.username_pw_set(username, password)
    client.on_connect = on_connect

    try:
        client.connect(broker, port)
        return client
    except Exception as exc:
        print(f"Exception `{exc}` connecting to MQTT Broker")
        return None


def run():
    print(f"Exterior Brightness Sensor version {VERSION} starting...")

    if not load_config_file():
        print("Invalid configuration. Exiting.")
        return

    while True:
        client = connect_mqtt()
        if not client:
            print("Pausing 30 seconds before retrying connection to MQTT Broker...")
            time.sleep(30)
            continue

        client.loop_start()

        if discovery_prefix:
            state_topic_underscore = state_topic.replace("/", "_")
            discovery_name = f"{client_id}_{state_topic_underscore}"
            config_topic = f"{discovery_prefix}/sensor/{discovery_name}/config"
            config_payload = json.dumps(
                {
                    "name": home_assistant_name,
                    "state_topic": state_topic,
                    "unique_id": discovery_name,
                    "icon": "mdi:brightness-percent",
                    "unit_of_measurement": "%",
                    "value_template": "{{ value_json.brightness }}",
                    "json_attributes_topic": state_topic,
                    "json_attributes_template": (
                        "{{ {'camera_source': value_json.camera_source} | tojson }}"
                    ),
                }
            )
            result = client.publish(config_topic, config_payload, retain=True)
            if result[0] != 0:
                print(f"Failed to send discovery config to {config_topic}")

        active_camera = "primary"
        primary_failure_count = 0
        primary_failure_started_at = None
        primary_recovery_success_count = 0
        last_primary_recovery_check = time.monotonic()

        while True:
            cycle_started_at = time.monotonic()
            brightness = None
            selected_scale_minimum = scale_minimum
            selected_scale_maximum = scale_maximum
            selected_camera_label = "primary"

            if active_camera == "primary":
                brightness = video_brightness(camera_url, crop, "primary")
                if brightness is None:
                    now = time.monotonic()
                    primary_failure_count += 1
                    if primary_failure_started_at is None:
                        primary_failure_started_at = now
                    failure_duration = now - primary_failure_started_at
                    print(
                        f"Primary camera failure {primary_failure_count}; failure duration "
                        f"{failure_duration:.0f}s"
                    )

                    should_fail_over = (
                        backup_camera_url
                        and primary_failure_count >= PRIMARY_FAILURE_THRESHOLD
                        and failure_duration >= PRIMARY_FAILURE_DURATION_SECONDS
                    )
                    if should_fail_over:
                        active_camera = "backup"
                        primary_recovery_success_count = 0
                        last_primary_recovery_check = now
                        reset_brightness_smoothing("backup")
                        print(
                            "Primary camera has failed persistently; "
                            "switching to backup camera"
                        )
                        brightness = video_brightness(
                            backup_camera_url, backup_crop, "backup"
                        )
                        selected_scale_minimum = backup_scale_minimum
                        selected_scale_maximum = backup_scale_maximum
                        selected_camera_label = "backup"
                    else:
                        print("Keeping primary selected while it is retried")
                else:
                    primary_failure_count = 0
                    primary_failure_started_at = None
            else:
                now = time.monotonic()
                if (
                    now - last_primary_recovery_check
                    >= PRIMARY_RECOVERY_CHECK_INTERVAL_SECONDS
                ):
                    last_primary_recovery_check = now
                    print("Checking whether the primary camera has recovered...")
                    primary_test = video_brightness(
                        camera_url, crop, "primary recovery test"
                    )
                    if primary_test is None:
                        primary_recovery_success_count = 0
                        print(
                            "Primary camera recovery test failed; remaining on backup"
                        )
                    else:
                        primary_recovery_success_count += 1
                        print(
                            "Primary camera recovery test succeeded "
                            f"({primary_recovery_success_count}/"
                            f"{PRIMARY_RECOVERY_SUCCESS_THRESHOLD})"
                        )
                        if (
                            primary_recovery_success_count
                            >= PRIMARY_RECOVERY_SUCCESS_THRESHOLD
                        ):
                            active_camera = "primary"
                            primary_failure_count = 0
                            primary_failure_started_at = None
                            primary_recovery_success_count = 0
                            reset_brightness_smoothing("primary")
                            brightness = primary_test
                            selected_scale_minimum = scale_minimum
                            selected_scale_maximum = scale_maximum
                            selected_camera_label = "primary"
                            print(
                                "Primary camera has demonstrated sustained recovery; "
                                "switching back to primary"
                            )

                if active_camera == "backup":
                    brightness = video_brightness(
                        backup_camera_url, backup_crop, "backup"
                    )
                    selected_scale_minimum = backup_scale_minimum
                    selected_scale_maximum = backup_scale_maximum
                    selected_camera_label = "backup"

            if brightness is not None:
                brightness = smooth_brightness(brightness, active_camera)
                brightness_percent = scale_brightness(
                    brightness,
                    selected_scale_minimum,
                    selected_scale_maximum,
                    selected_camera_label,
                )
                message = f"{brightness_percent:0.1f}"
                camera_source = (
                    "Primary" if selected_camera_label == "primary" else "Backup"
                )
                payload = json.dumps(
                    {
                        "brightness": float(message),
                        "camera_source": camera_source,
                    }
                )
                result = client.publish(state_topic, payload)
                if result[0] == 0:
                    print(
                        f"Sent `{message}` to topic `{state_topic}` "
                        f"using {selected_camera_label} camera"
                    )
                else:
                    print(f"Failed to send `{message}` to topic {state_topic}")
            else:
                print(
                    "No usable frame from the selected camera; "
                    "no brightness value published"
                )

            # This heartbeat indicates that the service completed a sampling
            # cycle, even when cameras are unavailable. Camera outages should
            # not cause watchdog restart loops or leave FFmpeg children behind.
            heartbeat()

            elapsed = time.monotonic() - cycle_started_at
            sleep_seconds = max(0, report_interval_seconds - elapsed)
            time.sleep(sleep_seconds)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _handle_termination)
    signal.signal(signal.SIGINT, _handle_termination)
    run()
