#!/bin/sh
set -e  # Stop immediately on any error

IMAGE_NAME="ffmpeg-static-rpi5"
OUTPUT_DIR="./output"

echo "──────────────────────────────────────────────"
echo "  Static FFmpeg Builder for Raspberry Pi 5"
echo "──────────────────────────────────────────────"
echo ""

mkdir -p "$OUTPUT_DIR"

# Detect Buildx
if docker buildx version >/dev/null 2>&1; then
    echo "✓ Docker Buildx detected"
    USE_BUILDX=1
else
    echo "⚠️  Docker Buildx not available — falling back to native build"
    USE_BUILDX=0
fi

echo ""

# Build using Buildx or native docker
if [ "$USE_BUILDX" -eq 1 ]; then
    echo "▶ Building with Buildx for linux/arm64…"
    if ! docker buildx build \
        --platform linux/arm64 \
        -t "$IMAGE_NAME" \
        --output type=docker \
        . ; then
        echo "❌ Docker Buildx build failed"
        exit 1
    fi
else
    echo "▶ Building natively with docker build…"
    if ! docker build -t "$IMAGE_NAME" . ; then
        echo "❌ Docker build failed"
        exit 1
    fi
fi

echo ""
echo "✓ Build completed successfully"
echo ""

# Extract binaries
echo "▶ Extracting ffmpeg and ffprobe…"

CID=$(docker create "$IMAGE_NAME") || {
    echo "❌ Failed to create container from image"
    exit 1
}

docker cp "$CID":/usr/local/bin/ffmpeg "$OUTPUT_DIR/ffmpeg" || {
    echo "❌ Failed to extract ffmpeg"
    docker rm "$CID" >/dev/null
    exit 1
}

docker cp "$CID":/usr/local/bin/ffprobe "$OUTPUT_DIR/ffprobe" || {
    echo "❌ Failed to extract ffprobe"
    docker rm "$CID" >/dev/null
    exit 1
}

docker rm "$CID" >/dev/null

chmod +x "$OUTPUT_DIR/ffmpeg"
chmod +x "$OUTPUT_DIR/ffprobe"

echo ""
echo "──────────────────────────────────────────────"
echo "  Build Finished Successfully"
echo "  Binaries saved to: $OUTPUT_DIR/"
echo "──────────────────────────────────────────────"
echo ""
ls -lh "$OUTPUT_DIR"
echo ""
