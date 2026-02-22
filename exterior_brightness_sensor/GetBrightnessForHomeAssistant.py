# File: GetBrightnessForHomeAssistant.py
#   Read the add-on configuration.
#   Periodically read a frame from the specified camera.
#   Compute the average brightness within a cropped area.
#   Send an MQTT message to be used by Home Assistant.

import ffmpeg
import numpy as np
import os
import random
import time
import json

from PIL import Image, ImageDraw
from paho.mqtt import client as mqtt_client
from urllib.parse import urlparse, urlunparse


def redact_password(url: str) -> str:
    """
    Return the URL with the password removed.
    Example:
      rtsp://user:pass@host:554/path → rtsp://user:*REDACTED*@host:554/path
    """
    parsed = urlparse(url)

    # No username/password present
    if not parsed.username:
        return url

    # Build new netloc with username but no password
    if parsed.password:
        netloc = f"{parsed.username}:*REDACTED*@{parsed.hostname}"
    else:
        netloc = f"{parsed.username}@{parsed.hostname}"

    # Add port if present
    if parsed.port:
        netloc += f":{parsed.port}"

    # Rebuild full URL
    redacted = urlunparse(
        (
            parsed.scheme,
            netloc,
            parsed.path or "",
            parsed.params or "",
            parsed.query or "",
            parsed.fragment or "",
        )
    )

    return redacted


# ----------------------------------------------------
# Heartbeat
#   - called once per successful brightness report
#   - approximately every report_interval_seconds
# ----------------------------------------------------

HEARTBEAT_FILE = "/run/exterior_brightness_heartbeat"
TIMEOUT_FILE = "/run/heartbeat_timeout"  # file containing configured timeout in seconds


def heartbeat():
    """Write the current timestamp to the heartbeat file for the watchdog to monitor."""
    now = int(time.time())
    try:
        with open(HEARTBEAT_FILE, "w") as f:
            f.write(str(now))
            f.flush()
            os.fsync(f.fileno())
    except Exception as e:
        print(f"Failed to write heartbeat: {e}")


# ----------------------------------------------------
# Debug Image Helper (optional)
# ----------------------------------------------------


def save_debug_frame(frame, name, crop=None):
    """Save numpy frame to /share for debugging, plus PNG with crop box."""
    if not debug_save_frames:
        return

    if not os.path.ismount("/share"):
        print("Waiting for /share mount...")
        return

    try:
        # Ensure debug path exists
        os.makedirs(debug_path, exist_ok=True)

        # Convert to uint8
        frame_uint8 = frame.astype(np.uint8)

        # Timestamped base filename
        timestamp = int(time.time())
        base = f"{timestamp}_{name}"
        # npy_path = f"{debug_path}/{base}.npy"
        png_path = f"{debug_path}/{base}.png"

        # Save .npy (lossless)
        # np.save(npy_path, frame_uint8)
        # print(f"Saved debug frame: {npy_path}")

        # Convert to image
        if frame_uint8.ndim == 2:
            # grayscale
            img = Image.fromarray(frame_uint8, mode="L")
        else:
            # RGB
            img = Image.fromarray(frame_uint8, mode="RGB")

        # Draw crop box if provided
        if crop:
            x, y, w, h = crop
            draw = ImageDraw.Draw(img)
            draw.rectangle([(x, y), (x + w, y + h)], outline="red", width=3)

        # Save PNG
        img.save(png_path)
        print(f"Saved debug PNG: {png_path}")

    except Exception as e:
        print(f"Failed to save debug frame: {e}")


# ----------------------------------------------------
# Brightness Helpers (ffmpeg + numpy)
# ----------------------------------------------------

last_brightness = None


def smooth_brightness(value, alpha=0.25, max_delta=10):
    global last_brightness

    if last_brightness is None:
        last_brightness = value
        return value

    # exponential smoothing
    smoothed = alpha * value + (1 - alpha) * last_brightness

    # clamp rate of change
    delta = smoothed - last_brightness
    if abs(delta) > max_delta:
        smoothed = last_brightness + np.sign(delta) * max_delta

    last_brightness = smoothed
    return smoothed


def probe_dimensions(video_path):
    """Probe the stream to get width/height."""
    try:
        probe = ffmpeg.probe(video_path)
        stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        return int(stream["width"]), int(stream["height"])
    except Exception as e:
        print(f"Failed to probe video: {e}")
        return None, None


def video_brightness(video_path, crop=None):
    """Extract one frame using ffmpeg and compute brightness."""
    width, height = probe_dimensions(video_path)
    if not width or not height:
        print("Could not determine video dimensions")
        return None

    try:
        out, _ = (
            ffmpeg.input(video_path, ss=0)  # grab first frame
            .output("pipe:", vframes=1, format="rawvideo", pix_fmt="rgb24")
            .run(capture_stdout=True, capture_stderr=True)
        )
    except ffmpeg.Error as e:
        print(f"Error reading frame: {e}")
        return None

    # Convert raw bytes → numpy array
    frame = np.frombuffer(out, np.uint8)
    if frame.size != width * height * 3:
        print("Unexpected frame size")
        return None

    frame = frame.reshape((height, width, 3))

    # Apply crop
    if crop:
        x, y, w, h = crop
        cropped = frame[y : y + h, x : x + w]

    # Convert to grayscale manually
    grey = np.dot(cropped[..., :3], [0.299, 0.587, 0.114])

    # Debug: save grayscale frame
    # save_debug_frame(grey, "grey")

    brightness = float(np.average(grey))

    # Debug: save raw frame
    save_debug_frame(frame, f"raw {brightness:.1f}", crop)

    brightness = smooth_brightness(brightness)

    return brightness


# ----------------------------------------------------
# Configuration Loader
# ----------------------------------------------------
def load_config_file():
    print("--------------------------------------------------------")

    configfile_location = "/data/options.json"

    if not os.path.isfile(configfile_location):
        print("Configuration file not found.")
        return None

    try:
        with open(configfile_location, "r") as stream:
            config = json.loads(stream.read())
    except Exception as e:
        print(f"Error reading configuration: {e}")
        return None

    print("Configuration:")
    config_valid = True

    global broker, port, client_id, username, password
    global discovery_prefix, home_assistant_name, state_topic
    global camera_url, crop, report_interval_seconds
    global debug_save_frames, debug_path
    global scale_maximum, scale_minimum

    # MQTT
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

    # Home Assistant
    ha_cfg = config.get("home_assistant", {})
    print("  home_assistant")
    discovery_prefix = ha_cfg.get("discovery_prefix")
    print(f"  - discovery_prefix = {discovery_prefix}")

    # Device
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

    if all(k in dev_cfg for k in ("crop-x", "crop-y", "crop-width", "crop-height")):
        crop = [
            dev_cfg["crop-x"],
            dev_cfg["crop-y"],
            dev_cfg["crop-width"],
            dev_cfg["crop-height"],
        ]
    else:
        crop = None

    print(f"  - crop = {crop}")

    report_interval_seconds = dev_cfg.get("report_interval_seconds", 300)
    print(f"  - report_interval_seconds = {report_interval_seconds}")

    scale_maximum = dev_cfg.get("scale_maximum")
    scale_minimum = dev_cfg.get("scale_minimum")
    print(f"  - scale_maximum = {scale_maximum}")
    print(f"  - scale_minimum = {scale_minimum}")

    # Debug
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

    # Ensure debug_path is absolute and inside /share
    if not debug_path.startswith("/share"):
        print(
            f"Invalid debug path '{debug_path}', forcing /share/exterior_brightness_sensor"
        )
        debug_path = "/share/exterior_brightness_sensor"

    # save the timeout value for the healthcheck
    timeout = (report_interval_seconds * 2) + 1
    with open(TIMEOUT_FILE, "w") as f:
        f.write(str(timeout))

    print("--------------------------------------------------------")

    return config if config_valid else None


# ----------------------------------------------------
# MQTT
# ----------------------------------------------------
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
    except Exception as e:
        print(f"Exception `{e}` connecting to MQTT Broker")
        return None


# ----------------------------------------------------
# Main Loop
# ----------------------------------------------------
def run():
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

        # Home Assistant Discovery
        if discovery_prefix:
            state_topic_underscore = state_topic.replace("/", "_")
            disco_name = f"{client_id}_{state_topic_underscore}"
            config_topic = f"{discovery_prefix}/sensor/{disco_name}/config"

            config_payload = json.dumps(
                {
                    "name": home_assistant_name,
                    "state_topic": state_topic,
                    "icon": "mdi:brightness-percent",
                    "unit_of_measurement": "%",
                    "value_template": "{{ value }}",
                }
            )

            result = client.publish(config_topic, config_payload, retain=True)
            if result[0] != 0:
                print(f"Failed to send discovery config to {config_topic}")

        # Main brightness loop
        while True:
            brightness = video_brightness(camera_url, crop)

            if brightness is not None:
                # msg = f"{brightness * 100 / 255:0.1f}"
                # Scale the brightness to the range (scale_minimum to scale_maximum)
                brightness_percent = (
                    (brightness - scale_minimum) * 100 / (scale_maximum - scale_minimum)
                )
                if brightness_percent > 100:
                    print(
                        f"scale_maximum ({scale_maximum}) is too low for brightness {brightness}"
                    )

                    brightness_percent = 100.0
                elif brightness_percent < 0:
                    print(
                        f"scale_minimum ({scale_minimum}) is too high for brightness {brightness}"
                    )
                    brightness_percent = 0.0
                msg = f"{brightness_percent:0.1f}"
                result = client.publish(state_topic, msg)

                if result[0] == 0:
                    print(f"Sent `{msg}` to topic `{state_topic}`")
                else:
                    print(f"Failed to send `{msg}` to topic {state_topic}")
                # Record brightness is not None for watchdog heartbeat
                heartbeat()

            # Sleep
            sleep_remaining = report_interval_seconds
            while sleep_remaining > 0:
                time.sleep(1)
                sleep_remaining -= 1


if __name__ == "__main__":
    run()
