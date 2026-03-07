# home-assistant-local-addons
Repository for Home Assistant Local Apps that I am developing and using.

Apps (formerly called add-ons) are separate apps managed by Home Assistnt OS.

---

# Doorbell Camera Preprocessor 
A Home Assistant App that preprocesses RTSP doorbell camera streams using FFmpeg and MediaMTX, providing a stable, low-latency, HA-friendly output for Frigate, go2rtc, and other consumers.

![Camera Before and After](doorbell_camera_preprocessor/docs/camerabeforeandafter.png)

[Details](doorbell_camera_preprocessor/README.md)

---

# Exterior Brightness Sensor

A lightweight Home Assistant App that measures outdoor brightness by sampling a single frame per interval from an RTSP camera stream, analyzing it with `ffmpeg` + `numpy`, and publishing the brightness percentage to MQTT.

[Details](exterior_brightness_sensor/README.md)

---

# Static FFmpeg optimized for RPi-5 (ARM64) - Experimental

This static version of FFmpeg is optimized for the Doorbell Camera Preprocessor App running on RPi-5 but may be useful in other contexts.

[Details](build-rpi5-ffmpeg/README.md)
