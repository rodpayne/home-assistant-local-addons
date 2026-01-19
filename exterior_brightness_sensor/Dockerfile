# ============================
# Stage 1 — Builder
# ============================
FROM python:3.12-alpine AS builder

# Install build dependencies for numpy wheels
RUN apk add --no-cache \
    build-base \
    musl-dev

WORKDIR /build

# Install Python dependencies into /build/wheels
RUN pip install --upgrade pip && \
    pip wheel --no-cache-dir \
        numpy \
        ffmpeg-python \
        "paho-mqtt<2.0.0" \
        pillow \
        -w /build/wheels

# ============================
# Stage 2 — Final Runtime Image
# ============================
FROM ghcr.io/home-assistant/aarch64-base-python:3.12-alpine3.19

# Install ffmpeg only (no compilers)
RUN apk add --no-cache ffmpeg

# Copy s6 rootfs overlay
COPY rootfs/ /

# Ensure service scripts and check script are executable
RUN chmod -R 755 /etc/services.d \
    && chmod 755 /usr/local/bin/check

WORKDIR /app

# Ensure /share exists and is writable
RUN mkdir -p /share && \
    chmod -R 777 /share

# Copy prebuilt wheels from builder
COPY --from=builder /build/wheels /wheels

# Install wheels without compiling anything
RUN pip install --no-cache-dir /wheels/*

# Copy script
COPY GetBrightnessForHomeAssistant.py .
