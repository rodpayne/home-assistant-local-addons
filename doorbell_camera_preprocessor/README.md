# Doorbell Camera Preprocessor App

A Home Assistant App that ingests an RTSP camera stream, applies optional lens correction, cropping, and timestamp overlays using `FFmpeg` and republishes the processed stream for Frigate, go2rtc, and other consumers using `MediaMTX`.

Apps (formerly called add-ons) are separate apps managed by Home Assistnt OS.

This app is designed for reliability in real-world camera environments where RTSP feeds may freeze, stall, or drop frames. 
FFmpeg is supervised and automatically restarted when it becomes unresponsive.

## Overview

This app is designed for users who want:

- RTSP camera ingestion, potentially over an unreliable wifi connection
- A resilient, supervised FFmpeg pipeline providing:
  - Cropping and scaling to provide proper aspect ratio
  - Optional lens correction to remove camera fisheye
  - Optional timestamp to replace cropped away camera timestamp 
- Clean separation between camera ingest and downstream consumers  
- Automatic recovery when cameras glitch or drop:
  - frozen frames
  - stalled RTSP streams
  - encoder crashes

Sample before and after images:

![Before and After](https://github.com/rodpayne/home-assistant-local-addons/blob/main/doorbell_camera_preprocessor/docs/camerabeforeandafter.png?raw=true)

Source Repository: https://github.com/rodpayne/home-assistant-local-addons

## Features

- **S6 supervised services**  
  - `ffmpeg` — continuously processes the camera stream to apply the filters 
  - `mediamtx` — proxies the stream from the camera and the processed stream to Home Assistant, Frigate, etc.
  - `watchdog` - periodically checks to ensure that `ffmpeg` is producing output  
- **Automatic restart on failure**  
  - standards-compliant s6-overlay v2 ensures all services are independently supervised  
- **Config generation at startup from App Configuration**  
  - `/etc/cont-init.d/00-generate-config` writes MediaMTX config dynamically 
  - `/etc/services.d/ffmpeg/run` builds FFmpeg filter chain dynamically
- **Automatic adjustment of bitrate to reduce load as CPU temperature increases**
  - (CPU temperature is used as a proxy for the system processing load.)

## Configuration

All configuration is done through the Add‑on UI. The following fields are available:

### **Camera Settings**

| Option          | Description                               |
|-----------------|-------------------------------------------|
| `camera_url`    | RTSP URL of the camera’s main stream      |
| `original_path` | Name of the pass‑through stream           |
| `adjusted_path` | Name of the processed stream              |
| `rtsp_port`     | Port MediaMTX listens on (for output) - provided to ovoid a conflict with Frigate or other camera app    |

---

### **FFmpeg Options**

| Option                    | Description                          |
|---------------------------|--------------------------------------|
| `use_vendored_ffmpeg_if_available` | Toggle use of vendored FFmpeg on/off |
| `ffmpeg_has_hardware_access` | Toggle to indicate that V4L2‑M2M hardware accelleration is available in FFmpeg and should be used. This remains a TODO future development because, in my case, this app is on the same hardware as Frigate. |
| `ffmpeg_has_reconnect_features` | Toggle to indicate that the installed FFmpeg binary supports reconnect and it should be used. |
| `ffmpeg_adjust_bitrate_based_on_temp` | Toggle dynamically adjusted bitrate on/off |
| `ffmpeg_maximum_bitrate` | Set the starting maximum bitrate target |
| `expected_actual_fps` | Set the expected FPS that will be processed, in order to set parameters like GOP (Group of Pictures) size (keyframe interval) |

Reconnect features:
```
    -reconnect 1
    -reconnect_streamed 1
    -reconnect_delay_max 5
    -reorder_queue_size 0
    -max_delay 500000
```

For Raspberry Pi 4 / Pi 5 (V4L2‑M2M), `config.yaml` must be updated to allow GPU access:

```
devices:
  - /dev/video10
  - /dev/video11
  - /dev/video12

privileged:
    - SYS_ADMIN

apparmor: disable
```

---

### **Lens Correction (Optional)**

| Option                   | Description                        |
|--------------------------|------------------------------------|
| `enable_lens_correction` | Toggle lens correction on/off      |
| `lens_cx`                | Focal point X (0.0–1.0)      |
| `lens_cy`                | Focal point Y (0.0–1.0)      |
| `lens_k1`                | Distortion primary coefficient     |
| `lens_k2`                | Distortion higher-order correction |

---

### **Cropping**

| Option         | Description                                              |
|----------------|----------------------------------------------------------|
| `crop_width`   | Width of the crop region                                 |
| `crop_height`  | Height of the crop region                                |
| `crop_x`       | X offset                                                 |
| `crop_y_expr`  | Y offset (supports FFmpeg expressions like `ih-1440`)    |

---

### **Timestamp (Optional)**

| Option                    | Description                          |
|---------------------------|--------------------------------------|
| `enable_timestamp` | Toggle timestamp to replace cropped one on/off        |

---

## Manual Local Installation

1. Copy the source `doorbell_camera_preprocessor` folder to the Home Assistant `/local_apps` folder through Samba or SSH.
2. Supervisor may need to then be restarted to see the app. (`ha supervisor restart` and `ha addons reload |grep -E 'slug|version'` commands)
3. Install the app in **Settings> Apps> Install app> App store> Local apps**.
4. Configure your camera URL and processing options in the App Configuration tab. 
5. Start the app in the App Info tab.
6. Point Frigate or go2rtc to the MediaMTX output RTSP stream.  

## Troubleshooting

Check the App Log for errors and restarts.

### FFmpeg restarts repeatedly
- Camera may be dropping packets  
- Try switching to TCP transport  
- Check your camera URL  

### MediaMTX not serving stream
- Ensure FFmpeg is successfully pushing to it  
- Check logs for `publish` events  

### MediaMTX messages ###
- `2026/02/26 14:50:55 WAR [RTSP] [session 270f9d7a] reader is too slow, discarding 206 frames`
  - Probably indicates that FFmpeg is receiving frames faster that it can handle.
  - Doesn't seem to hurt anything, but I set my camera to 10 or 12 Hz and the message goes away.
  - Sometimes it happens repeatedly and then goes away after an App Restart. (This might be something that the watchdog service could monitor.)

### Restarts ###
- `[ffmpeg log] [ffmpeg run] Encoder exited with code 135 — restarting in 1 second(s)...`
  - This typically happens after a Bus Error (core dumped) message is recorded.
  - `[ffmpeg log] ./run: line 237: 180412 Bus error (core dumped) $FFMPEG_PATH`
  - If you figure out what causes this, please let me know.

## Development Notes

This app was developed on a Reolink Video Doorbell (D340W).
Other cameras may need to have different lens correction parameters or FFmpeg configuration options set.
Some accelleration parameters are also optimized for RPi-5. 

<details>
  <summary>Click for More Details</summary>

This app follows Home Assistant’s official app conventions:

- s6-overlay v2 
- `cont-init.d` for config generation  
- `services.d` for supervised processes   
- No hidden magic or undocumented behavior  

Contributors should ensure:

- All scripts use LF line endings  
- All scripts begin with a valid shebang  
- All scripts are executable  

### Source Tree (what you maintain in GitHub)
```
doorbell_camera_preprocessor/
├── config.yaml                     # app configuration
├── Dockerfile                      # app Dockerfile
├── icon.png
├── README.md
├── opt/
│   └── ffmpeg/
│       ├── ffmpeg                  # optional vendored version
│       └── ffprobe                 # optional vendored version
└── rootfs/                         # Files copied directly into the container root
    └── etc/
        ├── cont-init.d/
        │   └── 00-generate-config  # generate MediaMTX config
        └── services.d/
            ├── ffmpeg/
            │   └── run             # start FFmpeg filtering
            ├── mediamtx/
            │   └── run             # start MediaMTX
            └── watchdog
                └── run             # monitor FFmpeg progress
```
### Architecture / How It Works

### 1. Initialization (cont-init.d/00-generate-config)

At startup, the app:

- Reads `/data/options.json` for app configuration settings
- Validates required fields
- Generates `/etc/mediamtx.yml`
- Prints version information for debugging

### 2. Services (s6-overlay v2)
Three supervised services start:

- `/etc/services.d/ffmpeg/run`
- `/etc/services.d/mediamtx/run`
- `/etc/services.d/watchdog/run`

### 3. FFmpeg Filterchain and Pipeline (services.d/ffmpeg)
FFmpeg ingests the `<original_path>` stream from MediaMTX and publishes an SRT stream to MediaMTX which then publishes a stable RTSP stream to `<adjusted_path>` for external consumption.

FFmpeg is wrapped in a supervision loop:

- The log file /run/ffmpeg.log is truncated at each restart.
- The script first waits for:
  - the MediaMTX API to become ready
  - the MediaMTX camera stream to become reachable
- FFmpeg is launched with the configured filter chain.
- If FFmpeg exits for any reason, it is restarted automatically, either in the script for "soft" restarts, or in the s6 supervision for "hard" resets.

Example filterchain:

```
lenscorrection=cx=0.5:cy=0.5:k1=-0.36:k2=0.058,format=yuv420p,crop=2560:1440:0:ih-1440,scale=1920:-1,drawtext=fontfile=/usr/local/share/fonts/RobotoMono\[wght\].ttf:textfile=/run/timestamp.txt:reload=1:fontcolor=white:fontsize=36:box=1:boxcolor=0x00000044:boxborderw=8:x=w-tw-40:y=h-th-30
```

Example pipeline:

```
ffmpeg -hide_banner -rtsp_transport tcp \
 -i "$CAMERA_URL" \
  -an \
  -threads 2 \
  -vf "$FILTERS" \
  -vcodec libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p \
  -crf 18 \
  -b:v 3500k -maxrate 3500k -bufsize 7000k \
  -profile:v high -level 4.2 \
  -g 30 -keyint_min 30 -sc_threshold 0 \
  -muxdelay 0 \
  -f mpegts "srt://127.0.0.1:8890?mode=caller&streamid=publish:$ADJ"
```

### 4. MediaMTX service (services.d/mediamtx)

MediaMTX is launched using the generated configuration.  
It exposes two paths:

- The original camera feed
- The processed FFmpeg output

MediaMTX is stable and does not require supervision loops.
MediaMTX serves the processed stream at:

```
rtsp://<addon-ip>:<rtsp_port>/<adjusted_path>
```
And the original stream at:

```
rtsp://<addon-ip>:<rtsp_port>/<original_path>
```

THese streams can be directed into:

- Home Assistant  
- Frigate  
- go2rtc  
- VLC  
- Practically any RTSP consumer  

### 5. FFmpeg watchdog (services.d/watchdog)

The watchdog monitors the /run/ffmpeg.log for frame progress.

If the frame number stops advancing for several checks:

- FFmpeg is assumed frozen
- The watchdog kills the encoder
- The supervision loop restarts it cleanly

This protects against camera firmware bugs and RTSP stalls that do not trigger FFmpeg timeouts. (A common problem is for FFmpeg to get stuck processing the same frame over and over. It does not crash, but also does not make a processed stream available.)

### Notes for Contributors

- The app intentionally avoids s6-rc complexity.
- The legacy services.d model is used for clarity and reliability.
- FFmpeg supervision is handled by a loop within the `ffmpeg` service (for quick, "soft" restarts) and by the s6 service directory (for "hard" restarts).
- Many commentaries recommend doing a simple `exec` of FFmpeg at the end of the run script and then depending entirely on the s6 supervision for restarts, but, by sad experience, this has been found to have its own problems.
- The watchdog is essential for real-world camera stability.

</details>

---

## Vendored FFmpeg Support

This app supports optional, user-provided FFmpeg binaries to provide full FFmpeg capabilities. If present, they are installed into the image during build; if absent, the app simply skips them and uses the Home Assistant Alpine image version of FFmpeg.

<details>
  <summary>Click for More Details</summary>

The app may require a vendored FFmpeg built with these essentials:

- GPL
- OpenSSL
- RTSP protocols
- H.264/H.265 codecs
- `crop` and `scale` filters
- `lenscorrection` filter if lens correction is enabled
- `drawtext` filter and font support if time stamp is enabled
- RTSP demux/mux
- TCP/UDP/HTTP/HTTPS protocols
- RTSP timeout flags
- SRT output
- stable reconnect behavior

### Example extraction from go2rtc or some other image
```
docker run --rm --platform=linux/arm64 \
  -v /mnt/data/supervisor/share:/out \
  alexxit/go2rtc:1.8.0 \
  sh -c "cp /usr/bin/ffmpeg /usr/bin/ffprobe /out/"
```
The challenge is in finding a **static** version that has the needed features. The go2rtc version is not static, so it does not work.  A possibility would be https://johnvansickle.com/ffmpeg/, but I have not tried it yet.

If you want an adventure, you may want to try building your own static FFmpeg.
My work-in-progress attempt is here: [build-rpi5-ffmpeg](https://github.com/rodpayne/home-assistant-local-addons/blob/main/build-rpi5-ffmpeg/README.md)

### Directory Layout

Place the custom FFmpeg binaries in:

```
/doorbell_camera_preprocessor/
└── opt/
    └── ffmpeg/
        ├── ffmpeg   (optional vendored version)
        └── ffprobe  (optional vendored version)
```

These files are copied into the image at build time.

### Conditional Installation Logic

The Dockerfile checks whether vendored binaries exist and installs them only if present:

```
COPY opt/ffmpeg/ /opt/ffmpeg/

RUN if [ -f /opt/ffmpeg/ffmpeg ]; then \
        echo "Vendored ffmpeg found"; \
        install -m 755 /opt/ffmpeg/ffmpeg /usr/local/bin/ffmpeg; \
        install -m 755 /opt/ffmpeg/ffprobe /usr/local/bin/ffprobe; \
    else \
        echo "No vendored ffmpeg found; skipping"; \
    fi \
    && (ffmpeg -version || true)
```

### Why This Pattern Is Used

- Docker build steps cannot access files from the repository unless they are explicitly copied into the image.
- Vendored binaries are architecture-specific and optional, so they are kept separate from rootfs/.
- Keeping `opt/ffmpeg` outside `rootfs/` avoids polluting the s6 overlay and keeps contributor expectations clear.
- The Dockerfile remains the single source of truth for how binaries are installed and validated.

This structure ensures a clean separation between the app’s service layout (`rootfs/`) and optional binary payloads (`opt/ffmpeg/`).
</details>

---

## Contributing

Submit enhancement suggestions as "issues" on GitHub.

Pull requests are welcome. Please ensure:

- Code is formatted consistently  
- README updates accompany functional changes  
- Debug mode remains optional and lightweight  

---

## License

MIT License.  
Contributions welcome.

---
