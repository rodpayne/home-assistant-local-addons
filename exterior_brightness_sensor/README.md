
# Exterior Brightness Sensor

A lightweight Home Assistant app that samples an RTSP camera frame,
calculates average image brightness with FFmpeg and NumPy, and publishes
a percentage to MQTT.

Home Assistant apps (formerly add-ons) are managed by Home Assistant OS.
This app is designed for Alpine-based environments and does not require
OpenCV or a Debian-based image.

**Source repository:**
https://github.com/rodpayne/home-assistant-local-addons


---

## 🌟 Features

-   Lightweight FFmpeg-based brightness extraction; no OpenCV required.
-   MQTT brightness output from 0--100%.
-   Optional Home Assistant MQTT Discovery.
-   Optional debug PNG frame saving.
-   Optional backup camera with automatic failover after a persistent
    primary-camera failure.
-   Optional crop region for either camera.
-   Independent dimensions, crop settings, brightness scaling, and
    smoothing for each camera.
-   Conservative primary-camera recovery checks before switching back.
-   Bounded FFprobe/FFmpeg execution and child-process cleanup.

---

## 🧰 Manual Local Installation

1.  Copy the `exterior_brightness_sensor` source folder into Home
    Assistant's `/local_apps` folder using Samba or SSH.

2.  If needed, restart Supervisor and reload add-ons:

    ``` bash
    ha supervisor restart
    ha app reload
    ```

3.  Install the app from **Settings → Apps → Install app → App store →
    Local apps**.

4.  Configure MQTT, camera, scaling, and optional backup settings in the
    app's Configuration tab.

5.  Start the app from its Info tab.

6.  If MQTT Discovery is configured, the brightness sensor should be
    added to Home Assistant automatically.

---

## ⚙️ Configuration

The configuration sections are `mqtt`, `home_assistant`, `device`,
`backup_device`, and `debug`. The `backup_device` section is optional.

### MQTT

| Key | Description |
|-----|-------------|
| `broker`         | MQTT broker hostname or IP address
| `port`           | MQTT port, normally `1883`
| `client_id`      | MQTT client ID
| `username`       | MQTT username
| `password`       | MQTT password

### Home Assistant

| Key | Description |
|-----|-------------|
| `discovery_prefix` | MQTT Discovery prefix, usually `homeassistant`. Leave unset/empty to disable discovery.

### Primary device

| Key | Description |
|-----|-------------|
| `name`           | Home Assistant sensor name
| `state_topic`    | MQTT topic for brightness
| `camera_url`     | Primary camera stream URL, normally RTSP
| `crop-x`         | Crop's left coordinate in pixels
| `crop-y`         | Crop's top coordinate in pixels
| `crop-width`     | Crop width in pixels
| `crop-height`    | Crop height in pixels
| `report_interval_seconds` | Time between sampling/reporting cycles
| `scale_maximum`  | Raw brightness value mapped to 100%
| `scale_minimum`  | Raw brightness value mapped to 0%

The four crop values are optional, but must be supplied together to
enable cropping. If omitted, the complete frame is used. Both scale
values are required, and `scale_maximum` must be greater than
`scale_minimum`.

### Backup device

Configure `backup_device` to enable automatic failover.

| Key | Description |
|-----|-------------|
| `camera_url`     | Backup camera stream URL
| `scale_maximum`  | Backup camera raw brightness value mapped to 100%
| `scale_minimum`  | Backup camera raw brightness value mapped to 0%
| `crop-x`         | Optional backup crop's left coordinate in pixels
| `crop-y`         | Optional backup crop's top coordinate in pixels
| `crop-width`     | Optional backup crop width in pixels
| `crop-height`    | Optional backup crop height in pixels

To enable the backup, configure `camera_url`, `scale_minimum`, and
`scale_maximum`. The backup scale values are independent of the primary
camera's values; `scale_maximum` must be greater than `scale_minimum`.

Backup cropping is optional. If all four backup crop values are omitted,
the entire backup image is averaged. To crop the backup image, provide
all four values. An incomplete or invalid crop definition is ignored
with a warning, and the full image is used.

The cameras maintain separate cached dimensions and brightness smoothing
state. Readings from one camera are not blended into the smoothing
history of the other camera.

### Debug

| Key | Description |
|-----|-------------|
| `save_frames`    | When enabled, save sampled frames as PNG images
| `path`           | Destination under `/share/`, for example `/share/exterior_brightness_sensor/`

Debug saving is optional. Saved images show the sampled frame and, when
cropping is enabled, the crop boundary.

---

## Camera Failover and Recovery

The app starts using the primary camera. A single failed connection does
not immediately trigger a switch.

Current policy:

1.  The primary camera is sampled at the configured report interval.
2.  A failed primary sample increments the consecutive-failure counter.
    A successful primary sample resets the failure sequence.
3.  The app switches to the backup only after **at least 3 consecutive
    primary failures and at least 5 minutes since the first failure**.
4.  While the backup is active, brightness is calculated with the backup
    camera's own crop and scale settings.
5.  The app tests the primary camera for recovery every **5 minutes**.
6.  It switches back only after **3 consecutive successful recovery
    checks**. At five-minute intervals, this requires approximately 15
    minutes of successful checks. A failed check resets the
    recovery-success count.

These thresholds are constants near the top of
`GetBrightnessForHomeAssistant.py`:

``` python
PRIMARY_FAILURE_THRESHOLD = 3
PRIMARY_FAILURE_DURATION_SECONDS = 300
PRIMARY_RECOVERY_CHECK_INTERVAL_SECONDS = 300
PRIMARY_RECOVERY_SUCCESS_THRESHOLD = 3
```

The conservative policy avoids switching cameras for brief
interruptions. It also accounts for differences in camera dimensions and
brightness characteristics.

If neither camera can provide a usable frame, no new brightness value is
published for that sampling cycle. The service remains running and
continues trying the cameras.

---

## 📡 MQTT Output

Brightness is published as a **percentage (0–100)** to the configured `state_topic`.

Example:

``` JSON
{
  "brightness": 42.7,
  "camera_source": "Primary"
}
```

The raw average is mapped using the active camera's `scale_minimum` and
`scale_maximum`. Values outside the configured range are limited to 0%
or 100%.

If Home Assistant Discovery is enabled, the sensor appears automatically.

---

# 🔧 Developer Section

This section documents the internal architecture, build pipeline, and debugging tools for contributors.

---

## 🏗 Architecture Overview

A sampling cycle:

1.  Selects the active camera.
2.  Probes stream dimensions if they are not already cached for that
    camera.
3.  Extracts one frame using FFmpeg.
4.  Converts the raw RGB frame to a NumPy array.
5.  Applies that camera's optional crop.
6.  Converts the selected pixels to grayscale and calculates their mean
    brightness.
7.  Applies that camera's independent smoothing state.
8.  Maps the result to a percentage using that camera's scale limits.
9.  Publishes the percentage to MQTT.
10. Updates the watchdog heartbeat.

Primary and backup cameras have separate dimension caches and smoothing
state. Their crop and scale settings are selected with the active
camera.

### FFmpeg process management

FFprobe and FFmpeg run in their own process groups with bounded
execution times:

-   FFprobe: 20-second timeout.
-   Frame extraction: 25-second timeout.

If an operation times out, its process group is terminated so child
processes do not remain running. The Python process also handles
termination signals to clean up active FFmpeg processes.

The FFmpeg commands do not use `rw_timeout`, because that option was not
supported by the FFmpeg build used by this app.

## Watchdog Behavior

A separate watchdog service (`brightness-watchdog`) monitors the Python
service using a heartbeat file.

### Heartbeat

-   Python writes the current timestamp to
    `/run/exterior_brightness_heartbeat`.
-   The watchdog reads its timeout from `/run/heartbeat_timeout`.
-   The timeout is based on the configured report interval.

The heartbeat is updated after a completed sampling cycle, including a
cycle where neither camera provides a usable frame. This distinguishes
camera unavailability from a Python process that has stopped making
progress. A camera outage alone should not cause repeated watchdog
restarts.

### Startup grace period

At startup, the watchdog waits for a fresh heartbeat. The grace period
is calculated dynamically:

``` text
grace = min(max(timeout / 2, 30), timeout)
```

### Failure handling

If the heartbeat is missing or stale, the watchdog logs the failure and
restarts the supervised `brightness` service using `s6-svc`. It then
continues monitoring.

The watchdog removes stale heartbeat state before waiting for a fresh
heartbeat after startup/restart, so an old heartbeat is not mistaken for
proof that the newly started service is healthy.

### Logging policy

-   **FAIL:** logged immediately when a heartbeat is missing or stale.
-   **OK:** healthy status is logged every 10 minutes.

The watchdog detects a stalled or stopped brightness process. It does
not determine camera availability; camera selection and failover are
handled by the Python service.

## 🐋 Multi‑Stage Dockerfile

The app uses a multi-stage Dockerfile:

-   **Builder stage:** builds Python wheels for dependencies such as
    `numpy` and `paho-mqtt`.
-   **Runtime stage:** installs required runtime packages, including
    FFmpeg, and the prebuilt Python wheels.

This keeps build tools out of the final runtime image.

## Debug Mode (Frame Saving)

When `debug.save_frames` is enabled, the app saves a PNG of the sampled
RGB frame under the configured directory, for example:

``` text
/share/exterior_brightness_sensor/
```

The saved image includes a rectangle showing the crop region when
cropping is enabled. This helps verify crop coordinates and the area
used for brightness calculation.

Debug images are saved only when `/share` is mounted and frame saving is
enabled.

---

## Directory Structure

### Source tree (maintained in GitHub)

``` text
exterior_brightness_sensor/
├── config.yaml
├── Dockerfile
├── GetBrightnessForHomeAssistant.py   # main processing script
├── icon.png
├── README.md
└── rootfs/
    └── etc/
        └── services.d/
            ├── brightness/
            │   └── run                # runs Python in the foreground
            └── watchdog/
                └── run                # monitors heartbeat and restarts brightness
```

**No `finish` scripts are used intentionally.** Services are supervised
and designed to restart and continue running rather than stopping the
container on an application failure.

### Runtime Filesystem (inside the running container)
```
/app/
└── GetBrightnessForHomeAssistant.py  

/share/
└── exterior_brightness_sensor/        # (configurable)
    ├── 1768841550_raw 196.8.png 
    ├── 1768841484_raw 196.5.png
    └── etc.

/run/
├── exterior_brightness_heartbeat
├── heartbeat_timeout
└── restart_total_file

```

## Contributing

Submit enhancement suggestions as "issues" on GitHub.

Pull requests are welcome. Please ensure:

- Code is formatted consistently  
- README updates accompany functional changes  
- Debug mode remains optional and lightweight 
- Camera failover and recovery behavior are tested when camera-selection logic changes.
- FFmpeg subprocesses remain bounded and are cleaned up on timeout or termination.

---

## License

MIT License

---
