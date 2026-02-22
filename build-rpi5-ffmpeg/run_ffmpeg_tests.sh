#!/bin/bash

# ------------------------------------------------------------
# To run:
#   ./run_ffmpeg_tests.sh [BUILD_FOLDER]
#   Example: ./run_ffmpeg_tests.sh build-20260217-232557
# ------------------------------------------------------------

# default value
BUILD_FOLDER="build-20260220-163417"

# set to a valid RTSP URL to enable RTSP test
RTSP_URL="rtsp://127.0.0.1:8554/front_porch"

# override from first positional argument if provided
if [ -n "${1:-}" ]; then
  BUILD_FOLDER="$1"
fi

SCRIPT_PATH="$(readlink -f "$0")"
SCRIPT_DIR="$(dirname "$SCRIPT_PATH")"
SCRIPT_NAME="$(basename "$SCRIPT_PATH")"

IMAGE_NAME="ffmpeg-static-rpi5"
OUTPUT_DIR="$SCRIPT_DIR/output"

BUILD_DIR="$OUTPUT_DIR/$BUILD_FOLDER"

echo "BUILD_DIR = $BUILD_DIR"
cd $BUILD_DIR

TEST_LOG="$BUILD_DIR/test_log.txt"
: > "$TEST_LOG"  # clear previous log
exec > >(tee -a "$TEST_LOG") 2>&1

FFMPEG="./ffmpeg"
FFPROBE="./ffprobe"

echo "──────────────────────────────────────────────"
echo "  FFmpeg Static Build Test Suite (RPi5)"
echo "  Build directory: $BUILD_FOLDER"
echo "──────────────────────────────────────────────"

failures=0

fail() {
    echo "❌ $1"
    failures=$((failures + 1))
}

pass() {
    echo "✅ $1"
}

# ---------------------------------------------------------
# Check binaries exist - must be first test
# ---------------------------------------------------------
[ -f "$FFMPEG" ] || fail "ffmpeg binary not found"
[ -f "$FFPROBE" ] || fail "ffprobe binary not found"
if [ "$failures" -eq 0 ]; then
    pass "Binaries found"
else
    fail "One or more binaries missing"
    exit 1
fi

# ---------------------------------------------------------
# Check static linking
# ---------------------------------------------------------
if ldd "$FFMPEG" 2>&1 | grep -qiE "not a dynamic executable|not a valid dynamic program"; then \
    pass "Static binary confirmed"
else
    echo "ldd output:"
    ldd "$FFMPEG"
    fail "Binary is NOT static"
fi

h264_v4l2m2m_available="true" # assume true until we check codecs list

# ---------------------------------------------------------
# Check hardware acceleration availability
# ---------------------------------------------------------
if "$FFMPEG" -hide_banner -hwaccels | grep -q "v4l2m2m"; then
    pass "V4L2-M2M hardware acceleration detected"
else
    h264_v4l2m2m_available="false"
    "$FFMPEG" -hide_banner -hwaccels
    fail "V4L2-M2M hardware acceleration NOT detected"
fi

# ---------------------------------------------------------
# Check hardware codecs
# ---------------------------------------------------------
if "$FFMPEG" -hide_banner -codecs | grep -q "h264_v4l2m2m"; then
    pass "Hardware H.264 codec (h264_v4l2m2m) available"
else
    h264_v4l2m2m_available="false"
    "$FFMPEG" -hide_banner -codecs
    fail "Hardware H.264 codec (h264_v4l2m2m) NOT available"
fi

# ---------------------------------------------------------
# Test hardware decode (synthetic)
# ---------------------------------------------------------
if [ "$h264_v4l2m2m_available" = "true" ]; then
    "$FFMPEG" -f lavfi -i testsrc=size=640x360:rate=30 \
        -vcodec h264_v4l2m2m -t 2 -f null - >/dev/null 2>&1 \
        && pass "Hardware decode OK" \
        || fail "Hardware decode FAILED"
fi

# ---------------------------------------------------------
# Check decoders
# ---------------------------------------------------------
if "$FFMPEG" -hide_banner -decoders | grep -q "h264"; then
    pass "H.264 decoder available"
else
    "$FFMPEG" -hide_banner -decoders
    fail "H.264 decoder NOT available"
fi

# ---------------------------------------------------------
# Check ffmpeg -pix_fmts | grep yuv420p
# ---------------------------------------------------------
if "$FFMPEG" -hide_banner -pix_fmts | grep -q "yuv420p"; then
    pass "yuv420p pixel format available"
else
    "$FFMPEG" -hide_banner -pix_fmts
    fail "yuv420p pixel format NOT available"
fi

# ---------------------------------------------------------
# Test hardware encode
# ---------------------------------------------------------
if [ "$h264_v4l2m2m_available" = "true" ]; then
    "$FFMPEG" -f lavfi -i testsrc=size=640x360:rate=30 \
        -c:v h264_v4l2m2m -t 2 test_encode.mp4 >/dev/null 2>&1 \
        && pass "Hardware encode OK" \
        || fail "Hardware encode FAILED"
    rm -f test_encode.mp4
fi

# ---------------------------------------------------------
# Check available filters
# ---------------------------------------------------------
missing=0
for f in drawtext crop scale lenscorrection; do
    if ! "$FFMPEG" -hide_banner -filters | awk '{print $2}' | grep -q "$f"; then
        echo "Missing filter: $f"
        missing=$((missing+1))
    fi
done
if [ "$missing" -eq 0 ]; then
    pass "All required filters available"
else
    fail "$missing filter(s) missing"
fi

# ---------------------------------------------------------
# Test drawtext filter
# ---------------------------------------------------------
"$FFMPEG" -f lavfi -i testsrc=size=640x360:rate=30 \
  -vf "drawtext=text='RPi5 Test':fontcolor=white:fontsize=24:x=10:y=10" \
  -t 2 test_drawtext.mp4 2>&1 | grep -F "No font filename"

"$FFMPEG" -f lavfi -i testsrc=size=640x360:rate=30 \
    -vf "drawtext=text='RPi5 Test':fontcolor=white:fontsize=24:x=10:y=10" \
    -t 2 test_drawtext.mp4 >/dev/null 2>&1 \
    && pass "drawtext filter OK" \
    || fail "drawtext filter FAILED"

rm -f test_drawtext.mp4

# ---------------------------------------------------------
# Test SRT output (local listener)
# ---------------------------------------------------------
if [ "$h264_v4l2m2m_available" = "true" ]; then
    echo "Starting SRT listener..."
    "$FFMPEG" -i test_drawtext.mp4 -f mpegts "srt://0.0.0.0:9000?mode=listener" >/dev/null 2>&1 &
    LISTENER_PID=$!
    sleep 1

    echo "Sending SRT stream (with hardware encoder)..."
    "$FFMPEG" -re -f lavfi -i testsrc=size=320x240:rate=10 \
        -c:v h264_v4l2m2m \
        -f mpegts "srt://127.0.0.1:9000?mode=caller" >/dev/null 2>&1 \
        && pass "SRT send/receive OK" \
        || fail "SRT FAILED"

    kill $LISTENER_PID >/dev/null 2>&1
else
    echo "Starting SRT listener..."
    "$FFMPEG" -i test_drawtext.mp4 -f mpegts "srt://0.0.0.0:9000?mode=listener" >/dev/null 2>&1 &
    LISTENER_PID=$!
    sleep 1

    echo "Sending SRT stream (without hardware encoder)..."
    "$FFMPEG" -re -f lavfi -i testsrc=size=320x240:rate=10 \
        -c:v libx264 -preset ultrafast \
        -f mpegts "srt://127.0.0.1:9000?mode=caller" >/dev/null 2>&1 \
        && pass "SRT send/receive OK" \
        || fail "SRT FAILED"
fi

# ---------------------------------------------------------
# Test RTSP input (optional)
# ---------------------------------------------------------
if [ -n "$RTSP_URL" ]; then
    echo "Testing RTSP input from: $RTSP_URL"
    "$FFMPEG" -rtsp_transport tcp -i "$RTSP_URL" -t 5 -f null - >/dev/null 2>&1 \
        && pass "RTSP input OK" \
        || fail "RTSP input FAILED"
else
    pass "Skipping RTSP test (set RTSP_URL to enable)"
fi

# ---------------------------------------------------------
# Test full pipeline (synthetic)
# ---------------------------------------------------------
"$FFMPEG" -hide_banner \
    -f lavfi -i testsrc=size=640x360:rate=30 \
    -vf "crop=320:240:0:0,scale=640:360,lenscorrection=k1=0.1:k2=0.1" \
    \
    -t 2 \
    -f null - >/dev/null 2>&1 \
    && pass "Pipeline crop=320:240:0:0,scale=640:360,lenscorrection=k1=0.1:k2=0.1 OK" \
    || fail "Pipeline crop=320:240:0:0,scale=640:360,lenscorrection=k1=0.1:k2=0.1 FAILED"

# ---------------------------------------------------------
# Done
# ---------------------------------------------------------
if [ "$failures" -eq 0 ]; then
    echo ""
    echo "──────────────────────────────────────────────"
    echo "  ALL TESTS PASSED"
    echo "──────────────────────────────────────────────"
else
    echo ""
    echo "──────────────────────────────────────────────"
    echo "  $failures TEST(S) FAILED"
    echo "──────────────────────────────────────────────"
    exit 1
fi
