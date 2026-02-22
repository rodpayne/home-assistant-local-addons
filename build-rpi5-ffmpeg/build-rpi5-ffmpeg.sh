#!/usr/bin/env bash

# ------------------------------------------------------------
# To run:
#   cd /share/build-rpi5-ffmpeg
#   ./build-rpi5-ffmpeg.sh
# ------------------------------------------------------------

set -euo pipefail  # safe mode

SCRIPT_PATH="$(readlink -f "$0")"
SCRIPT_DIR="$(dirname "$SCRIPT_PATH")"
SCRIPT_NAME="$(basename "$SCRIPT_PATH")"

IMAGE_NAME="ffmpeg-static-rpi5"
OUTPUT_DIR="./output"

echo "──────────────────────────────────────────────"
echo "  Static FFmpeg Builder for Raspberry Pi 5"
echo "──────────────────────────────────────────────"
echo ""

mkdir -p "$OUTPUT_DIR"

# Create timestamped build directory
BUILD_FOLDER="build-$(date +%Y%m%d-%H%M%S)"
BUILD_DIR="$OUTPUT_DIR/$BUILD_FOLDER"
mkdir -p "$BUILD_DIR"
BUILD_LOG="$BUILD_DIR/build.txt"
touch "$BUILD_LOG"
echo "▶ Logs will be saved to: $BUILD_DIR"

# Save a copy of the build script and Dockerfile for reference
cp "$SCRIPT_DIR/Dockerfile" "$BUILD_DIR/Dockerfile.txt"
cp "$SCRIPT_PATH" "$BUILD_DIR/$SCRIPT_NAME.txt"

# ------------------------------------------------------------
# NEW: Resolve Debian digest before building
# ------------------------------------------------------------
BASE_TAG="3.19"

echo "▶ Pulling Alpine base image ($BASE_TAG)…"
docker pull "alpine:$BASE_TAG" >/dev/null

DIGEST=$(docker inspect \
    --format='{{index .RepoDigests 0}}' \
    "alpine:$BASE_TAG" \
    | sed 's/^alpine@//')

if [[ -z "$DIGEST" ]]; then
    echo "❌ Failed to resolve digest for alpine:$BASE_TAG"
    exit 1
fi

echo "✓ Base image digest resolved:"
echo "    $DIGEST"

# Build arg format must be: tag@sha256:...
ALPINE_TAG_ARG="${BASE_TAG}@${DIGEST}"

echo "▶ Using base image reference:"
echo "    alpine:${ALPINE_TAG_ARG}"

# ------------------------------------------------------------
# NEW: Write digest info into build log
# ------------------------------------------------------------
{
    echo "──────────────────────────────────────────────"
    echo "Base image reference: alpine:${ALPINE_TAG_ARG}"
    echo "Resolved at: $(date -u)"
    echo "──────────────────────────────────────────────"
    echo ""
} >> "$BUILD_LOG"

# ------------------------------------------------------------
# Detect Buildx
# ------------------------------------------------------------
if docker buildx version >/dev/null 2>&1; then
    echo "✓ Docker Buildx detected"
    USE_BUILDX=1
else
    echo "⚠️  Docker Buildx not available — falling back to native build"
    USE_BUILDX=0
fi

# Wrapper to run a build command and capture logs
run_build() {
    echo "▶ Starting Docker build…"
    if ! "$@" 2>&1 | tee -a "$BUILD_LOG" ; then
        echo "❌ Build failed — full log saved to $BUILD_LOG"
        exit 1
    fi
}

# ------------------------------------------------------------
# Build using Buildx or native docker
# ------------------------------------------------------------
if [ "$USE_BUILDX" -eq 1 ]; then
    echo "▶ Building with Buildx for linux/arm64…"
    run_build docker buildx build \
        --no-cache \
        --platform linux/arm64 \
        --target builder \
        -t "$IMAGE_NAME" \
        --build-arg "ALPINE_TAG=$ALPINE_TAG_ARG" \
        --output type=docker \
        .
else
    echo "▶ Building natively with docker build…"
    run_build docker build \
        --no-cache \
        --target builder \
        -t "$IMAGE_NAME" \
        --build-arg "ALPINE_TAG=$ALPINE_TAG_ARG" \
        .
fi

echo ""
echo "✅ Build completed successfully"
echo "📄 Full build log: $BUILD_LOG"

# ------------------------------------------------------------
# Extract binaries
# ------------------------------------------------------------
echo "▶ Extracting ffmpeg and ffprobe…"

CID=""
cleanup() {
    docker rm -f "$CID" >/dev/null 2>&1 || true
}
trap cleanup EXIT

CID=$(docker create "$IMAGE_NAME") || {
    echo "❌ Failed to create container from image"
    exit 1
}

docker cp "$CID":/build/ffmpeg/ffmpeg "$BUILD_DIR/ffmpeg"
docker cp "$CID":/build/ffmpeg/ffprobe "$BUILD_DIR/ffprobe"

docker rm "$CID" >/dev/null

chmod +x "$BUILD_DIR/ffmpeg" "$BUILD_DIR/ffprobe"

{
    echo ""
    echo "──────────────────────────────────────────────"
    echo "  Build Finished Successfully"
    echo "  Binaries saved to: $BUILD_DIR/"
    echo "  Completed at: $(date -u)"
    echo "──────────────────────────────────────────────"
    echo ""
} >> "$BUILD_LOG"

cp "$SCRIPT_DIR/run_ffmpeg_tests.sh" "$BUILD_DIR/run_ffmpeg_tests.sh.txt"
./run_ffmpeg_tests.sh "$BUILD_FOLDER"

ls -lh "$BUILD_DIR"

