
# Exterior Brightness Sensor

A lightweight Home Assistant add‑on that measures outdoor brightness by sampling a single frame per interval from an RTSP camera stream, analyzing it with `ffmpeg` + `numpy`, and publishing the brightness percentage to MQTT.

This add‑on is redesigned for **Alpine‑based Home Assistant environments**, avoiding the need for OpenCV or Debian‑based images.

---

## 🌟 Features

- Fast, lightweight brightness extraction using `ffmpeg`
- Fully compatible with Alpine (no OpenCV required)
- Publishes brightness to MQTT as a percentage
- Optional Home Assistant MQTT Discovery
- Optional debug mode that saves frames to `/share/exterior_brightness/`
- Supports cropping to isolate a region of interest, avoiding house lights, etc.

---

## 🧰 Manual Local Installation

1. Copy the source `exterior_brightness_sensor` folder to the Home Assistant `/addons` folder through Samba or SSH.
2. Supervisor may need to then be restarted to see the add-on.
3. Install the add-on in **Settings> Add-on> Add-on store**.
4. Configure your camera URL and other options in the add-on Configuration tab. 
5. Start the add-on in the add-on Info tab.
6. The `Exterior Brightness` sensor should then be added to Home Assistant.  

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

The add‑on performs the following steps:

1. Probe the RTSP stream to determine width/height  
2. Extract a single frame using `ffmpeg`  
3. Convert the raw RGB frame to a NumPy array  
4. Apply optional cropping  
5. Compute brightness as the mean pixel value  
6. Publish brightness to MQTT  
7. Sleep, with periodic heartbeat writes to `/run/exterior_brightness_heartbeat`

This avoids OpenCV entirely and works reliably on Alpine.

---

## 🐋 Multi‑Stage Dockerfile

The add‑on uses a multi‑stage Dockerfile:

- **Builder stage:**  
  Builds Python wheels for `numpy`, `ffmpeg-python`, and `paho-mqtt`.

- **Runtime stage:**  
  Installs only `ffmpeg` and the prebuilt wheels for a minimal final image.

This keeps the add‑on small and fast.

---

## Debug Mode (Frame Saving)

When enabled, the add-on saves 
a png image of the raw RGB frame (with a bounding box for the cropped area)  

into:

`/share/exterior_brightness_sensor/`

This is can be used for tuning crop regions and verifying brightness calculations.

---

## Directory Layout

### Source Tree (what you maintain in GitHub)
```
exterior_brightness_sensor/
├── config.yaml  # add-on configuration
├── Dockerfile   # add-on Dockerfile
├── GetBrightnessForHomeAssistant.py
├── icon.png
├── README.md
└── rootfs/      # Files copied directly into the container root
    ├── etc/
    │   └── services.d/
    │       └── brightness/     # s6 service definition
    │           ├── run
    │           └── finish
    └── usr/
        └── local/
            └── bin/
                └── check
```

### Runtime Filesystem (inside the running container)
```
/app/  
  GetBrightnessForHomeAssistant.py  

/share/exterior_brightness_sensor/ 
  1768841550_raw 196.8.png 
  1768841484_raw 196.5.png
```

## Contributing

Pull requests are welcome. Please ensure:

- Code is formatted consistently  
- README updates accompany functional changes  
- Debug mode remains optional and lightweight  

---

## License

MIT License

---
