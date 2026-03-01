# home-assistant-local-addons
Repository for Home Assistant Local Add-ons that I am developing and using.

---

# Doorbell Camera Preprocessor 
A Home Assistant add-on that preprocesses RTSP doorbell camera streams using FFmpeg and MediaMTX, providing a stable, low-latency, HA-friendly output for Frigate, go2rtc, and other consumers.

![Camera Before and After](doorbell_camera_preprocessor/docs/camerabeforeandafter.png)

[Details](doorbell_camera_preprocessor/README.md)

---

# Exterior Brightness Sensor

A lightweight Home Assistant add‑on that measures outdoor brightness by sampling a single frame per interval from an RTSP camera stream, analyzing it with `ffmpeg` + `numpy`, and publishing the brightness percentage to MQTT.

[Details](exterior_brightness_sensor/README.md)

---

# Static FFmpeg optimized for RPi-5 (ARM64) - Experimental

This static version of FFmpeg is optimized for the Doorbell Camera Preprocessor Add-on running on RPi-5 but may be useful in other contexts.

[Details](build-rpi5-ffmpeg/README.md)
