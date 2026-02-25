# ---- Must be declared before any FROM ----
ARG BUILD_FROM=ghcr.io/home-assistant/aarch64-base:3.19

# ---- Stage 1: Vendor ffmpeg binaries ----
FROM alpine:3.19 AS vendor
COPY opt/ffmpeg/ /opt/ffmpeg/

# Force Alpine HA base image (Supervisor will use this)
FROM ${BUILD_FROM}

ARG BUILD_VERSION
ENV ADDON_VERSION=${BUILD_VERSION}

# Build-time args for conditional vendor usage
ARG USE_VENDOR="true"
ENV USE_VENDOR=${USE_VENDOR}

# Alpine shell is fine; bash is optional
SHELL ["/bin/sh", "-o", "pipefail", "-c"]

# ---- Build-time args ----
ARG MTX_FETCH="direct"             # "direct" (default) or "auto"
ARG MTX_VERSION="v1.15.6"          # MediaMTX release tag (override at build)
ARG GITHUB_TOKEN=""                # optional: for authenticated API calls
ARG API_PORT="9997"                # mediamtx API port for healthcheck

# --- Make available at runtime ---
ENV API_PORT="${API_PORT}"

# Install prerequisites
RUN apk update && apk add --no-cache \
    ffmpeg \
    ca-certificates \
    coreutils \
    ttf-dejavu \
    jq \
    curl \
    wget

# ────────────────────────────────────────────────────────────────────────────── 
# Optionally install static ffmpeg-full for aarch64 (Raspberry Pi 4/5)
# ────────────────────────────────────────────────────────────────────────────── 

# Copy vendored ffmpeg from vendor stage (if present)
COPY --from=vendor /opt/ffmpeg/ /opt/ffmpeg/

# Conditionally install vendored ffmpeg and/or ffprobe if requested and present
RUN if [ "$USE_VENDOR" = "true" ] && [ -f /opt/ffmpeg/ffmpeg ]; then \
      echo "Vendored ffmpeg found"; \
      install -m 755 /opt/ffmpeg/ffmpeg /usr/local/bin/ffmpeg; \
    else \
      echo "No vendored ffmpeg found; using HA base ffmpeg"; \
    fi; \
    if [ "$USE_VENDOR" = "true" ] && [ -f /opt/ffmpeg/ffprobe ]; then \
      echo "Vendored ffprobe found"; \
      install -m 755 /opt/ffmpeg/ffprobe /usr/local/bin/ffprobe; \
    else \
      echo "No vendored ffprobe found; using HA base ffprobe"; \
    fi; \
    echo "ffmpeg version:"; (ffmpeg -version || true); \
    echo "ffprobe version:"; (ffprobe -version || true)

# Download and install a monospaced font for ffmpeg drawtext
RUN mkdir -p /usr/local/share/fonts && \
    wget -O "/usr/local/share/fonts/RobotoMono[wght].ttf" \
        "https://github.com/google/fonts/raw/main/ofl/robotomono/RobotoMono%5Bwght%5D.ttf"

# Overlay rootfs (s6 services, scripts, configs)
COPY rootfs/ /

# Ensure scripts are executable
RUN chmod +x /etc/services.d/mediamtx/run \
    && chmod +x /etc/services.d/ffmpeg/run \
    && chmod +x /etc/services.d/ffmpeg/finish \
    && chmod +x /etc/services.d/watchdog/run \
    && chmod +x /etc/cont-init.d/00-generate-config

# ---- Download MediaMTX (switchable: direct vs auto) ----
RUN set -eux; \
  if [ "${MTX_FETCH}" = "direct" ]; then \
    ASSET_URL="https://github.com/bluenviron/mediamtx/releases/download/${MTX_VERSION}/mediamtx_${MTX_VERSION}_linux_arm64.tar.gz"; \
  else \
    API_URL="https://api.github.com/repos/bluenviron/mediamtx/releases/tags/${MTX_VERSION}"; \
    if [ -n "${GITHUB_TOKEN}" ]; then \
      ASSET_URL="$(wget -qO- --header="Authorization: Bearer ${GITHUB_TOKEN}" "${API_URL}" \
        | grep -E 'browser_download_url.*linux_arm64.*\\.tar\\.gz' \
        | cut -d '\"' -f 4 | head -n1)"; \
    else \
      ASSET_URL="$(wget -qO- "${API_URL}" \
        | grep -E 'browser_download_url.*linux_arm64.*\\.tar\\.gz' \
        | cut -d '\"' -f 4 | head -n1)"; \
    fi; \
  fi; \
  test -n "${ASSET_URL}"; \
  echo "Downloading MediaMTX: ${ASSET_URL}"; \
  wget -q -O /tmp/mediamtx.tar.gz "${ASSET_URL}"; \
  tar -xzf /tmp/mediamtx.tar.gz -C /usr/local/bin mediamtx; \
  rm /tmp/mediamtx.tar.gz; \
  /usr/local/bin/mediamtx --version || true

# Labels for Home Assistant
LABEL \
  io.hass.name="Doorbell Camera Preprocessor" \
  io.hass.description="Preprocesses doorbell camera streams with ffmpeg-full and MediaMTX." \
  io.hass.version="1.0.0" \
  io.hass.type="addon" \
  io.hass.arch="aarch64" \
  maintainer="Rod"

# Final entrypoint (s6-overlay handles service startup)
ENTRYPOINT ["/init"]

# Clean up any build artifacts
RUN rm -rf /tmp/* /var/tmp/*

# ---- Optional Healthcheck hitting MediaMTX Control API ----
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=5 \
  CMD curl -fsS http://127.0.0.1:${API_PORT}/v3/paths/list >/dev/null || exit 1
