# Static FFmpeg optimized for RPi-5 (ARM64) - Experimental

## FFmpeg Features

This static version of FFmpeg is optimized for the Doorbell Camera Preprocessor Add-on running on RPi-5 but may be useful in other contexts.

- The following filters are available:

  - crop

  - scale

  - lenscorrection

  - drawtext

- RTSP input

- SRT output

- V4L2‑M2M

- Fully static FFmpeg binary

- Alpine runtime

## Development Information

### Directory Structure

```
/share/build-rpi5-ffmpeg/
├── build-rpi5-ffmpeg.sh            (build script)
├── Dockerfile                  (build Dockerfile)
├── run_ffmpeg_tests.sh      (verification script)
├── README.md
└── output/
    └── build-<date>-<time>
        ├── build-rpi5-ffmpeg.sh.txt      (copied)
        ├── Dockerfile.txt                (copied)
        ├── build.txt         (log from the build)
        ├── ffmpeg   (binary extracted from build)
        └── ffprobe  (binary extracted from build)
```

### How to enter a failed Docker build to rerun a failing command, inspect files, or to collect diagnostics.

```
Step 22/29 : WORKDIR /build/ffmpeg
 ---> Running in 8c6481f53afc
 ---> Removed intermediate container 8c6481f53afc
 ---> a3dedbd037cc
Step 23/29 : RUN PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/lib/aarch64-linux-gnu/pkgconfig"     PKG_CONFIG_DEBUG_SPEW=1     ./configure       --prefix=/usr/local       --pkg-config=/usr/bin/pkg-config       
...
--enable-protocol=srt       --extra-cflags="-I/usr/local/include"       --extra-ldflags="-static -L/usr/local/lib"     2>&1 | tee /build/ffmpeg-configure-output.txt || true
 ---> Running in 1e6708928271
 ```
Note the `---> a3dedbd037cc` for the step before the one that you want to enter. Open a Bash shell referencing this intermediate image ID:

```
# Start a shell from the intermediate image ID
docker run -it --entrypoint /bin/sh 
1e6708928271
```

- That image is a snapshot of the filesystem after the previous step. docker run will create a container from it and drop you into a shell.

Once inside the shell, change to the build dir and re-run the command exactly as in the Dockerfile so you can see live output and run troubleshooting commands:

```
RUN() {
    shift  # drop the literal RUN
    local cmd="$*"
    echo "+ $cmd"
    /bin/sh -c "$cmd"
}

cd /build/ffmpeg
...
exit
```
- Use the optional `RUN` function if pasting in Dockerfile RUN commands. 
- Use `cd` to go to the `WORKDIR` directory if not already there.