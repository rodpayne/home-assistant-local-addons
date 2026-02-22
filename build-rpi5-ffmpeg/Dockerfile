# ============================================================
# Static FFmpeg (ARM64) with OpenSSL, FriBidi, HarfBuzz,
# FreeType, SRT, zlib, bzip2, libpng — fully static
# ============================================================

ARG BZIP2_VERSION=1.0.8
ARG FFMPEG_REF=n7.1
ARG FREETYPE_TAG=VER-2-13-0
ARG FRIBIDI_VERSION=v1.0.16
ARG HARFBUZZ_TAG=12.3.2
ARG LIBPNG_VERSION=1.6.43
ARG OPENSSL_VERSION=3.2.1
ARG SRT_TAG=v1.5.4
ARG X264_SNAPSHOT=x264-snapshot-2024-01-01-2245.tar.bz2
ARG ZLIB_VERSION=1.3.2

# ============================================================
# Builder image (Alpine)
# ============================================================
# allow overriding the base image reference (e.g. 3.19@sha256:...)
ARG ALPINE_TAG=3.19

FROM --platform=linux/arm64 alpine:${ALPINE_TAG} AS builder

# Re-declare ARGs inside the stage
ARG BZIP2_VERSION
ARG FFMPEG_REF
ARG FREETYPE_TAG
ARG FRIBIDI_VERSION
ARG HARFBUZZ_TAG
ARG LIBPNG_VERSION
ARG OPENSSL_VERSION
ARG SRT_TAG
ARG X264_SNAPSHOT
ARG ZLIB_VERSION

ENV PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig"

# ============================================================
# Build dependencies
# ============================================================
RUN apk add --no-cache \
    build-base pkgconf pkgconfig git yasm nasm cmake meson ninja \
    autoconf automake libdrm-dev libtool libva-dev mesa-dev wget curl python3 linux-headers perl xz

WORKDIR /build

# ============================================================
# Build and install libx264 (static) into /usr/local
# ============================================================
# Build and install libx264 (static) into /usr/local — archive + autoreconf fallback
#RUN set -eux; \
#    apk add --no-cache build-base git pkgconf yasm nasm wget bzip2 ca-certificates \
#      autoconf automake libtool gettext; \
#    cd /build; \
#    ARCHIVE_URL="https://code.videolan.org/videolan/x264/-/archive/master/x264-master.tar.bz2"; \
#    wget -qO- "${ARCHIVE_URL}" | tar xj -C /build; \
#    cd /build/x264-master; \
#    # If configure is missing, try to generate it
#    if [ ! -x ./configure ]; then \
#      echo "configure missing; running bootstrap/autoreconf"; \
#      if [ -x ./bootstrap ]; then ./bootstrap || true; fi; \
#      autoreconf -fiv || true; \
#    fi; \
#    ./configure --prefix=/usr/local --enable-static --disable-opencl --disable-cli --enable-pic; \
#    make -j"$(nproc)"; make install; \
#    rm -rf /build/x264-master || true; \
#    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig"; \
#    pkg-config --modversion x264 || (echo "x264.pc missing" && exit 1)

# Build and install libx264 (static) into /usr/local — git + bootstrap
RUN set -eux; \
    apk add --no-cache build-base git pkgconf yasm nasm wget bzip2 ca-certificates \
      autoconf automake libtool gettext bash dos2unix; \
    cd /build; \
    ARCHIVE_URL="https://code.videolan.org/videolan/x264/-/archive/master/x264-master.tar.bz2"; \
    wget -O x264-master.tar.bz2 "${ARCHIVE_URL}"; \
    tar -xjf x264-master.tar.bz2 -C /build; \
    cd /build/x264-master; \
    # normalize and ensure executable
    dos2unix ./configure || sed -i 's/\r$//' ./configure || true; \
    chmod +x ./configure; \
    sh ./configure \
        --prefix=/usr/local \
        --enable-static \
        --disable-opencl \
        --disable-cli \
        --enable-pic \
        --disable-asm \
    make -j"$(nproc)"; make install; \
    rm -rf /build/x264-master x264-master.tar.bz2

# ============================================================
# libdrm (static)
# ============================================================
RUN apk add --no-cache \
      libpciaccess-dev expat-dev eudev-dev libx11-dev libxext-dev libxrandr-dev libxfixes-dev

# build and install libpciaccess static (only if your distro doesn't provide libpciaccess.a)
RUN git clone --depth 1 https://gitlab.freedesktop.org/xorg/lib/libpciaccess.git /build/libpciaccess && \
    cd /build/libpciaccess && \
    meson setup build -Ddefault_library=static -Dprefix=/usr/local && \
    meson compile -C build && meson install -C build

# Build and install libdrm statically into /usr/local
RUN set -eux; \
    apk add --no-cache \
      build-base meson ninja pkgconfig git python3 autoconf automake libtool pkgconf \
      expat-dev eudev-dev libx11-dev libxext-dev libxrandr-dev libxfixes-dev libpciaccess-dev; \
    git clone --depth 1 https://gitlab.freedesktop.org/mesa/drm.git /build/libdrm; \
    cd /build/libdrm; \
    rm -rf build; \
    if meson setup build -Ddefault_library=static -Dudev=true -Dprefix=/usr/local; then \
      meson compile -C build; meson install -C build; \
    else \
      echo "Meson failed, dumping meson log"; sed -n '1,240p' build/meson-logs/meson-log.txt || true; \
      echo "Falling back to autotools"; ./autogen.sh || true; ./configure --prefix=/usr/local --enable-static --disable-shared; make -j$(nproc); make install; \
    fi; \
    echo "=== installed libdrm files ==="; ls -l /usr/local/lib/libdrm.* /usr/lib/libdrm.* || true; \
    echo "=== libdrm pkgconfig (static) ==="; PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --static --libs libdrm || true

# ============================================================
# zlib (static)
# ============================================================
RUN wget https://zlib.net/fossils/zlib-${ZLIB_VERSION}.tar.gz && \
    tar xzf zlib-${ZLIB_VERSION}.tar.gz && \
    cd zlib-${ZLIB_VERSION} && \
    ./configure --static --prefix=/usr/local && \
    make -j$(nproc) && make install && \
    cd /build && rm -rf zlib-${ZLIB_VERSION}*

# ============================================================
# bzip2 (static)
# ============================================================
RUN wget https://sourceware.org/pub/bzip2/bzip2-${BZIP2_VERSION}.tar.gz && \
    tar xzf bzip2-${BZIP2_VERSION}.tar.gz && \
    cd bzip2-${BZIP2_VERSION} && \
    make clean && \
    make -j$(nproc) CFLAGS="-fPIC" && \
    make install PREFIX=/usr/local && \
    cd /build && rm -rf bzip2-${BZIP2_VERSION}*

# ============================================================
# libpng (static)
# ============================================================
RUN wget https://download.sourceforge.net/libpng/libpng-${LIBPNG_VERSION}.tar.gz && \
    tar xzf libpng-${LIBPNG_VERSION}.tar.gz && \
    cd libpng-${LIBPNG_VERSION} && \
    ./configure --prefix=/usr/local --enable-static --disable-shared && \
    make -j$(nproc) && make install && \
    cd /build && rm -rf libpng-${LIBPNG_VERSION}*

# ============================================================
# OpenSSL (static)
# ============================================================
RUN wget https://github.com/openssl/openssl/releases/download/openssl-${OPENSSL_VERSION}/openssl-${OPENSSL_VERSION}.tar.gz && \
    tar xzf openssl-${OPENSSL_VERSION}.tar.gz && \
    cd openssl-${OPENSSL_VERSION} && \
    ./Configure linux-aarch64 no-shared no-module no-dso no-async --prefix=/usr/local && \
    make -j$(nproc) && make install_sw && \
    cd /build && rm -rf openssl-${OPENSSL_VERSION}*

# ============================================================
# FriBidi (static)
# ============================================================
RUN git clone --depth 1 https://github.com/fribidi/fribidi.git fribidi && \
    cd fribidi && mkdir build && cd build && \
    meson setup .. -Ddefault_library=static -Dtests=false -Ddocs=false && \
    meson compile -C . && meson install -C . && \
    cd /build && rm -rf fribidi

# ============================================================
# FreeType (static)
# ============================================================
RUN git clone --depth 1 --branch ${FREETYPE_TAG} https://gitlab.freedesktop.org/freetype/freetype.git freetype && \
    cd freetype && ./autogen.sh && \
    ./configure --prefix=/usr/local --enable-static --disable-shared \
      --with-png=yes --with-zlib=yes --with-bzip2=yes && \
    make -j$(nproc) && make install && cd /build && rm -rf freetype

# ============================================================
# HarfBuzz (static)
# ============================================================
RUN git clone --depth 1 --branch "${HARFBUZZ_TAG}" https://github.com/harfbuzz/harfbuzz.git harfbuzz && \
    cd harfbuzz && mkdir build && cd build && \
    meson setup .. \
      -Ddefault_library=static \
      -Dtests=disabled \
      -Ddocs=disabled \
      -Dglib=disabled \
      -Dicu=disabled \
      -Dfreetype=enabled && \
    meson compile -C . && meson install -C . && \
    cd /build && rm -rf harfbuzz

# Fix missing -lm in pkg-config
RUN sed -i 's|Libs.private:|Libs.private: -lm |' /usr/local/lib/pkgconfig/freetype2.pc && \
    sed -i 's|Libs.private:|Libs.private: -lm |' /usr/local/lib/pkgconfig/harfbuzz.pc

# ============================================================
# SRT (static)
# ============================================================
RUN git clone --depth 1 --branch ${SRT_TAG} https://github.com/Haivision/srt.git srt && \
    cd srt && \
    cmake . \
      -DCMAKE_BUILD_TYPE=Release \
      -DENABLE_SHARED=OFF \
      -DENABLE_STATIC=ON \
      -DENABLE_PKGCONFIG=ON \
      -DENABLE_APPS=OFF \
      -DUSE_OPENSSL_PC=OFF \
      -DOPENSSL_ROOT_DIR=/usr/local \
      -DCMAKE_INSTALL_PREFIX=/usr/local \
      -DCMAKE_INSTALL_LIBDIR=lib && \
    make -j"$(nproc)" && make install && \
    cd /build && rm -rf srt

RUN find /usr/local -name 'srt.pc' -maxdepth 5 -print

# Fix missing OpenSSL libs
RUN sed -i 's|Libs.private:|Libs.private: -lssl -lcrypto -lpthread |' \
    /usr/local/lib/pkgconfig/srt.pc

# Fix invalid Requires.private entry
RUN sed -i 's|Requires.private:.*|Requires.private: openssl|' \
    /usr/local/lib/pkgconfig/srt.pc

# Remove invalid musl-incompatible libgcc_s
RUN sed -i 's|-lgcc_s||g' /usr/local/lib/pkgconfig/srt.pc

RUN echo "=== PKG-CONFIG DEBUG ===" && \
    ls -R /usr/local/lib/pkgconfig || true && \
    echo "=== pkg-config --list-all | grep -i srt ===" && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig" pkg-config --list-all | grep -i srt || true && \
    echo "=== pkg-config --modversion srt ===" && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig" pkg-config --modversion srt || echo "NO SRT" && \
    echo "=== pkg-config --static --libs srt ===" && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig" pkg-config --static --libs srt || true

# ============================================================
# FFmpeg source
# ============================================================
RUN git clone --depth 1 --branch ${FFMPEG_REF} https://github.com/FFmpeg/FFmpeg.git ffmpeg

WORKDIR /build/ffmpeg

# Ensure pkg-config can see libdrm and srt
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --modversion libdrm
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --modversion srt

# Show static libs pkg-config will use
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --static --libs libdrm srt

# headers
RUN ls -l /usr/include/libdrm/drm.h /usr/include/libdrm/drm_mode.h || true

# pkg-config visibility
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --exists libdrm && echo "libdrm: OK" || echo "libdrm: MISSING"
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --modversion libdrm || true
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --static --libs libdrm || true

# inspect libdrm.pc if present
RUN sed -n '1,120p' /usr/local/lib/pkgconfig/libdrm.pc 2>/dev/null || true

# Ensure configure can find <drm/drm.h> and show pkg-config visibility
RUN mkdir -p /usr/include/drm && \
    ln -sf /usr/include/libdrm/drm.h /usr/include/drm/drm.h && \
    ln -sf /usr/include/libdrm/drm_mode.h /usr/include/drm/drm_mode.h && \
    echo "=== PKG-CONFIG PATH ===" && echo "/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" && \
    ls -1 /usr/local/lib/pkgconfig /usr/lib/pkgconfig || true && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --list-all | grep -E "libdrm|srt|freetype2|harfbuzz|openssl" || true && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --modversion libdrm || true && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --static --libs libdrm || true

# Ensure x264 is visible to pkg-config
RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" \
    pkg-config --exists x264 || (echo "x264.pc not found; ensure x264 installed" && exit 1)

# ============================================================
# FFmpeg configure (static, with exact feature set)
# ============================================================
# Run from /build/ffmpeg (FFmpeg source checked out at n7.1)
ENV PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig"

WORKDIR /build/ffmpeg

RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" \
    ac_cv_header_stdbit_h=no \
    ac_cv_header_stdckdint_h=no \
    ./configure \
      --prefix=/usr/local \
      --pkg-config=pkg-config \
      --pkg-config-flags="--static" \
      --enable-gpl \
      --enable-version3 \
      --disable-debug \
      --disable-doc \
      --disable-shared \
      --enable-static \
      \
      --disable-autodetect \
      --enable-avfilter \
      --enable-indev=lavfi \
      --enable-filter=testsrc2 \
      --enable-filter=testsrc \
      --enable-filter=color \
      --enable-filter=life \
      --enable-filter=crop \
      --enable-filter=scale \
      --enable-filter=lenscorrection \
      --enable-filter=drawtext \
      --enable-libfreetype \
      --enable-libharfbuzz \
      --enable-openssl \
      --enable-libsrt \
      --enable-v4l2-m2m \
      --enable-ffmpeg \
      --enable-ffprobe \
      --enable-network \
      --enable-protocol=file \
      --enable-protocol=rtsp \
      --enable-protocol=srt \
      --enable-demuxer=rtsp \
      --enable-demuxer=rtp \
      --enable-demuxer=sdp \
      --enable-muxer=mpegts \
      --enable-muxer=null \
      --enable-libdrm \
      --enable-libx264 \
      --enable-encoder=libx264 \
      --enable-swscale \
      --enable-parser=h264 \
      --enable-encoder=h264_v4l2m2m \
      --enable-decoder=h264 \
      --enable-hwaccel=h264_v4l2m2m \
      --enable-decoder=aac --enable-parser=aac \
      --extra-cflags="-I/usr/local/include -I/usr/include -fPIC" \
      --extra-ldflags="-L/usr/local/lib -L/usr/lib -static" \
    || true

# ============================================================
# Build FFmpeg
# ============================================================
RUN make -j$(nproc) && make install || true

RUN echo "=== DUMP libdrm pkg-config ===" && \
    PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/pkgconfig" pkg-config --cflags --libs --static libdrm || true && \
    echo "=== LIST /usr/lib and /usr/local/lib for libdrm ===" && \
    ls -l /usr/lib/libdrm.* /usr/local/lib/libdrm.* || true && \
    echo "=== SHOW first 200 lines of ffbuild/config.log ===" && \
    sed -n '1,200p' ffbuild/config.log || true

# ============================================================
# If ffmpeg binary missing, dump logs and exit with error
# ============================================================
RUN if [ ! -f /usr/local/bin/ffmpeg ]; then \
      echo "=== FFMPEG NOT CREATED ==="; \
      echo "=== ffbuild/config.log (first 40 lines) ==="; \
      sed -n '1,40p' ffbuild/config.log || true; \
      echo "=== ffbuild/config.log (last 40 lines) ==="; \
      tail -n 40 ffbuild/config.log; \
      echo "=== END of TROUBLESHOOTING ==="; \
      exit 1; \
    fi

# ============================================================
# Verify static binary
# ============================================================
RUN if ldd /usr/local/bin/ffmpeg 2>&1 | grep -qiE "not a dynamic executable|not a valid dynamic program"; then \
      strip --strip-all /usr/local/bin/ffmpeg /usr/local/bin/ffprobe || true; \
    else \
      echo "ERROR: ffmpeg is dynamically linked"; ldd /usr/local/bin/ffmpeg; exit 1; \
    fi

# ============================================================
# Collect third‑party licenses
# ============================================================
FROM builder AS licenses

RUN mkdir -p /licenses && \
    cp /build/zlib-1.3.2/LICENSE /licenses/zlib.txt && \
    cp /build/bzip2-1.0.8/LICENSE /licenses/bzip2.txt && \
    cp /build/libpng-1.6.43/LICENSE /licenses/libpng.txt && \
    cp /build/openssl-3.2.1/LICENSE.txt /licenses/openssl.txt && \
    cp /build/srt/LICENSE /licenses/srt.txt && \
    cp /build/fribidi/COPYING /licenses/fribidi.txt && \
    cp /build/freetype/docs/FTL.TXT /licenses/freetype-ftl.txt && \
    cp /build/freetype/docs/GPLv2.TXT /licenses/freetype-gpl.txt && \
    cp /build/harfbuzz/COPYING /licenses/harfbuzz.txt && \
    echo "FFmpeg is licensed under GPLv3 or later" > /licenses/ffmpeg.txt

# ============================================================
# Runtime image (Alpine)
# ============================================================
FROM --platform=linux/arm64 alpine:3.19 AS runtime

COPY --from=builder /usr/local/bin/ffmpeg /ffmpeg
COPY --from=builder /usr/local/bin/ffprobe /ffprobe
COPY --from=licenses /licenses /licenses

ENTRYPOINT ["/ffmpeg"]
