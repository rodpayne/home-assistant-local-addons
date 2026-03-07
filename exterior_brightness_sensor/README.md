
# Exterior Brightness Sensor

A lightweight Home Assistant app that measures outdoor brightness by sampling a single frame per interval from an RTSP camera stream, analyzing it with `ffmpeg` + `numpy`, and publishing the brightness percentage to MQTT.

Apps (formerly called add-ons) are separate apps managed by Home Assistnt OS.

This app is redesigned for **Alpine‑based Home Assistant environments**, avoiding the need for OpenCV or Debian‑based images.

Source Repository: https://github.com/rodpayne/home-assistant-local-addons

---

## 🌟 Features

- Fast, lightweight brightness extraction using `FFmpeg`
- Fully compatible with Alpine (no OpenCV required)
- Publishes brightness to MQTT as a percentage
- Optional Home Assistant MQTT Discovery
- Optional debug mode that saves frames to `/share/exterior_brightness/`
- Supports cropping to isolate a region of interest, avoiding house lights, etc.

---

## 🧰 Manual Local Installation

1. Copy the source `exterior_brightness_sensor` folder to the Home Assistant `/addons` folder through Samba or SSH.
2. Supervisor may need to then be restarted to see the app. (`ha supervisor restart` and `ha addons reload |grep -E 'slug|version'` commands)
3. Install the app in **Settings> Apps> Install app> App store> Local apps**.
4. Configure your camera URL and other options in the App Configuration tab. 
5. Start the app in the App Info tab.
6. The `Exterior Brightness` sensor should then be automatically added to Home Assistant.  

---

## ⚙️ Configuration

### **MQTT**
| Key | Description |
|-----|-------------|
| `broker` | MQTT broker hostname/IP |
| `port` | MQTT port (default: 1883) |
| `client_id` | MQTT client ID |
| `username` | MQTT username |
| `password` | MQTT password |

### **Home Assistant**
| Key | Description |
|-----|-------------|
| `discovery_prefix` | Usually `homeassistant` |

### **Device**
| Key | Description |
|-----|-------------|
| `name` | Sensor name |
| `state_topic` | MQTT topic for brightness |
| `camera_url` | RTSP/HTTP video stream |
| `crop-x` | Crop left |
| `crop-y` | Crop top |
| `crop-width` | Crop width |
| `crop-height` | Crop height |
| `report_interval_seconds` | How often to publish brightness |
| `scale_maximum` | Brightness value to scale to 100% |
| `scale_minimum` | Brightness value to scale to 0% |

### **Debug**
| Key | Description |
|-----|-------------|
| `save_frames` | When enabled, save the working images |
| `path` | Location of the saved images, e.g. `/share/exterior_brightness_sensor/` |

---

## 📡 MQTT Output

Brightness is published as a **percentage (0–100)** to the configured `state_topic`.

Example:

`exterior/brightness → "42.7"`

If Home Assistant Discovery is enabled, the sensor appears automatically.

---

# 🔧 Developer Section

This section documents the internal architecture, build pipeline, and debugging tools for contributors.

---

## 🏗 Architecture Overview

The app performs the following steps:

1. Probe the RTSP stream to determine width/height  
2. Extract a single frame using `FFmpeg`  
3. Convert the raw RGB frame to a NumPy array  
4. Apply optional cropping  
5. Compute brightness as the mean pixel value  
6. Publish brightness to MQTT  
7. Write a heartbeat timestamp to `/run/exterior_brightness_heartbeat`
8. A separate `brightness-watchdog` service:
   - Monitors the heartbeat file age
   - Applies a dynamic startup grace period
   - Restarts the `brightness` service on failure
   - Logs failures immediately and healthy status every 10 minutes

This avoids OpenCV entirely and works reliably on Alpine.

## 🩺 Watchdog Behavior

The app includes a dedicated watchdog service (`brightness-watchdog`) that
monitors application health using a heartbeat mechanism.

### Heartbeat
- The Python process writes a timestamp to:
  - `/run/exterior_brightness_heartbeat`
- For configuration, the watchdog reads:
  - `/run/heartbeat_timeout` (seconds)

### Startup Grace Period
- At startup, the watchdog waits for the first heartbeat
- Grace duration is calculated dynamically:
  - `grace = min(max(timeout / 2, 30), timeout)`
- This prevents false failures during initialization

### Failure Handling
- If the heartbeat file is missing or stale:
  - A failure is logged immediately
  - The `brightness` service is restarted via `s6-svc`
  - The watchdog continues running

### Logging Policy
- **FAIL**: logged immediately
- **OK**: logged every 10 minutes, aligned to wall-clock boundaries
  (`:00`, `:10`, `:20`, etc.)
---

## 🐋 Multi‑Stage Dockerfile

The app uses a multi‑stage Dockerfile:

- **Builder stage:**  
  Builds Python wheels for `numpy`, `ffmpeg-python`, and `paho-mqtt`.

- **Runtime stage:**  
  Installs only `ffmpeg` and the prebuilt wheels for a minimal final image.

This keeps the app small and fast.

---

## Debug Mode (Frame Saving)

When enabled, the app saves 
a png image of the raw RGB frame (with a bounding box for the cropped area)  

into:

`/share/exterior_brightness_sensor/`

This is can be used for tuning crop regions and verifying brightness calculations.

---

## Directory Structure

### Source Tree (what you maintain in GitHub)
```
exterior_brightness_sensor/
├── config.yaml
├── Dockerfile
├── GetBrightnessForHomeAssistant.py   # main processing script
├── icon.png
├── README.md
└── rootfs/                            # copied to root in the image
    └── etc/
        └── services.d/
            ├── brightness/
            │   └── run                # runs Python (foreground, supervised)
            └── watchdog/
                └── run                # monitors heartbeat and restarts brightness
```

Note: **No `finish` scripts are used (intentionally).**
Services are designed to restart and continue running rather than stopping
the container on failure.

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

---

## License

MIT License

---
