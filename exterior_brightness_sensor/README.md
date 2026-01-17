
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
- Multi‑stage Dockerfile for small image size
- Supports cropping to isolate a region of interest

---

## 🧰 Installation

1. Add your repository to **Settings → Add‑ons → Add‑on Store → Repositories**  
2. Install **Exterior Brightness Sensor**  
3. Configure MQTT + camera settings  
4. Start the add‑on  
5. (Optional) Enable debug mode to inspect captured frames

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
5. Convert to grayscale  
6. Compute brightness as the mean pixel value  
7. Publish brightness to MQTT  
8. Sleep, with periodic heartbeat writes to `/run/exterior_brightness_heartbeat`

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

## 🎥 ffmpeg‑Based Frame Extraction

Instead of `cv2.VideoCapture()`, the add‑on uses:

```python
ffmpeg.input(url, ss=0).output(
    "pipe:", vframes=1, format="rawvideo", pix_fmt="rgb24"
)
```

This is:

- Faster  
- More reliable  
- Fully supported on Alpine  
- Free of OpenCV’s heavy dependencies  

---

## Debug Mode \(Frame Saving\)

When enabled, the add-on saves:

- The raw RGB frame  
- The cropped grayscale frame  

into:

`/share/exterior_brightness_sensor/`

Frames are saved as `.npy` files for lossless inspection.

This is invaluable for tuning crop regions and verifying brightness calculations.

---

## Directory Layout
```
/app/  
  GetBrightnessForHomeAssistant.py  

/share/exterior_brightness_sensor/  
  1705290000_raw.npy  
  1705290000_grey.npy  
```
---

## Contributing

Pull requests are welcome. Please ensure:

- Code is formatted consistently  
- README updates accompany functional changes  
- Debug mode remains optional and lightweight  

---

## License

MIT License

---
