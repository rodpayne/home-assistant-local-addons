# Doorbell Camera Preprocessor Add-on  
A Home Assistant add-on that preprocesses RTSP doorbell camera streams using FFmpeg and MediaMTX, providing a stable, low-latency, HA-friendly output for Frigate, go2rtc, and other consumers.

This add-on is designed for users who want:
- A resilient, supervised FFmpeg pipeline
  - Cropping to provide proper aspect ratio
  - Optional lens correction to remove camera fisheye
  - Optional timestamp to replace cropped away camera timestamp 
- Clean separation between camera ingest and downstream consumers  
- Automatic restarts when cameras glitch or drop   

Sample before and after images:

![Camera Before and After](docs/camerabeforeandafter.png)

---

## Features

- **Dual supervised services**  
  - `ffmpeg` — continuously processes the camera stream with reconnect logic  
  - `mediamtx` — serves the processed stream to Home Assistant, Frigate, or go2rtc  
- **Automatic restart on failure**  
  - standards-compliant s6-overlay v3 ensures both services are independently supervised  
- **Config generation at startup from add-on Configuration**  
  - `/etc/cont-init.d/00-generate-config` writes MediaMTX config dynamically 
  - `/etc/services.d/ffmpeg/run` builds FFmpeg filter chain dynamically
- **Supports multiple architectures**  
  - ARM64 (Pi 4/5), AMD64, and others depending on your base image  

---

## Configuration

All configuration is done through the add‑on UI.  
The following fields are available:

---

### **Camera Settings**

| Option          | Description                               |
|-----------------|-------------------------------------------|
| `camera_url`    | RTSP URL of the camera’s main stream      |
| `original_path` | Name of the pass‑through stream           |
| `adjusted_path` | Name of the processed stream              |
| `rtsp_port`     | Port MediaMTX listens on (for output) - provided to ovoid a conflict with Frigate or other camera add-on    |

---

### **Lens Correction (Optional)**

| Option                    | Description                          |
|---------------------------|--------------------------------------|
| `enable_lens_correction` | Toggle lens correction on/off        |
| `lens_cx`                | Lens center X (0.0–1.0)              |
| `lens_cy`                | Lens center Y (0.0–1.0)              |
| `lens_k1`                | Distortion coefficient                |
| `lens_k2`                | Distortion coefficient                |

---

### **Cropping**

| Option         | Description                                              |
|----------------|----------------------------------------------------------|
| `crop_width`   | Width of the crop region                                 |
| `crop_height`  | Height of the crop region                                |
| `crop_x`       | X offset                                                 |
| `crop_y_expr`  | Y offset (supports ffmpeg expressions like `ih-1440`)    |

---

### **Timestamp (Optional)**

| Option                    | Description                          |
|---------------------------|--------------------------------------|
| `enable_timestamp` | Toggle timestamp to replace cropped one on/off        |

---

## How It Works

### 1. Startup (cont-init)
`/etc/cont-init.d/00-generate-config` runs first.  
It generates:

```
/etc/mediamtx.yml
```

based on your add-on configuration settings.

### 2. Services (s6-overlay v3)
Two supervised services start:

- `/etc/services.d/ffmpeg/run`
- `/etc/services.d/mediamtx/run`

### 3. FFmpeg Filterchain and Pipeline
FFmpeg ingests your camera stream and publishes an SRT stream to MediaMTX which then publishes a stable RTSP stream for external consumption.

Example filterchain:

```
lenscorrection=cx=0.5:cy=0.5:k1=-0.32:k2=0.0,crop=2560:1440:0:ih-1440,scale=1920:-1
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

### 4. MediaMTX Output
MediaMTX serves the processed stream at:

```
rtsp://<addon-ip>:<rtsp_port>/<adjusted_path>
```

You can feed this into:

- Home Assistant  
- Frigate  
- go2rtc  
- VLC  
- Any RTSP consumer  

---

## Installation

1. Add the source to Home Assistant `/addons/local_doorbell_camera_preprocessor/` 
(Supervisor may need to then be restarted to see the add-on) 
2. Install the add-on in Settings> Add-on> Add-on store
3. Configure your camera URL and processing options in the add-on Configuration tab 
4. Start the add-on on the add-on Info tab
5. Point Frigate or go2rtc at the MediaMTX output stream  

---

## Troubleshooting

Check the add-on Log for errors and restarts.

### FFmpeg restarts repeatedly
- Camera may be dropping packets  
- Try switching to TCP transport  
- Check your camera URL  

### MediaMTX not serving stream
- Ensure FFmpeg is successfully pushing to it  
- Check logs for `publish` events  

---

## Development Notes

This add-on was developed on a Reolink Video Doorbell (D340W).
Other cameras may need to have different configuration parameters set. 

This add-on follows Home Assistant’s official add-on conventions:

- s6-overlay v3  
- `cont-init.d` for config generation  
- `services.d` for supervised processes   
- No hidden magic or undocumented behavior  

Contributors should ensure:

- All scripts use LF line endings  
- All scripts begin with a valid shebang  
- All scripts are executable  

## Directory Structure

```
/addons/local_doorbell_camera_preprocessor/
├── config.yaml                      - add-on configuration
├── opt/
│   └── ffmpeg/
│       ├── ffmpeg                   - optional vendored version
│       └── ffprobe                  - optional vendored version
├── rootfs/                          - structure to copy to root for s6
│   └── etc/
│       ├── cont-init.d/
│       │   └── 00-generate-config   - generate MediaMTX config, verify FFmpeg
│       └── services.d/
│           ├── ffmpeg/
│           │   └── run              - configure filter string and start FFmpeg
│           └── mediamtx/
│               └── run              - start MediaMTX
├── Dockerfile                       - add-on Dockerfile
└── README.md
```

---

## Vendored FFmpeg Support

This add-on supports optional, user-provided FFmpeg binaries to provide full FFmpeg capabilities. If present, they are installed into the image during build; if absent, the add-on simply skips them and uses the Home Assistant Alpine image version of FFmpeg (which apparently does not include `drawtext`).

The add-on may require a vendored FFmpeg built with these essentials:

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

### Directory Layout

Place the custom FFmpeg binaries in:

```
/addons/local_doorbell_camera_preprocessor/
└── opt/
    └── ffmpeg/
        ├── ffmpeg   (optional vendored version)
        └── ffprobe  (optional vendored version)
```

These files are copied into the image at build time:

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

This structure ensures a clean separation between the add-on’s service layout (`rootfs/`) and optional binary payloads (`opt/ffmpeg/`).

---

## License

MIT License.  
Contributions welcome.