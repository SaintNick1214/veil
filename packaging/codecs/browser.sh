#!/usr/bin/env bash
# Single-thread, offline, standalone FFmpeg command for browser workers.
# Usage: bash browser.sh INPUTS NEW_BUILD_DIR
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
jobs=${JOBS:-4}
export LC_ALL=C SOURCE_DATE_EPOCH=1797379200
python3 "$here/inputs.py" "$1" --extract browser --to "$2"
cd "$2"
prefix=$PWD/sysroot
[[ "$prefix" != *[[:space:]]* ]] || { echo "Use a build path without spaces." >&2; exit 2; }
mkdir -p "$prefix"/{lib,include} bin
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig" PKG_CONFIG_PATH=
export CFLAGS="-O3 -msimd128 -ffile-prefix-map=$PWD=/src"
export CXXFLAGS="$CFLAGS"
export CC=emcc CXX=em++ AR=emar RANLIB=emranlib STRIP=emstrip NM=emnm
echo '01 / x264'
(
    cd x264-*
    ./configure --prefix="$prefix" --enable-static --host=i686-unknown-linux --disable-thread \
        --disable-asm --disable-cli --disable-opencl --disable-avs --disable-swscale \
        --disable-lavf --disable-ffms --disable-gpac --disable-lsmash --bit-depth=8
    make -j"$jobs"
    make install
)
echo '02 / FFmpeg'
(
    cd ffmpeg-5.1.11
    export CFLAGS="$CFLAGS -I$prefix/include" LDFLAGS="-L$prefix/lib"
    ./configure --disable-autodetect --disable-network --disable-avdevice --disable-doc \
        --disable-debug --disable-ffplay --disable-ffprobe --disable-shared --enable-static \
        --disable-hwaccels --disable-pthreads --disable-w32threads --disable-os2threads \
        --enable-cross-compile --target-os=none --arch=wasm32 --disable-x86asm --disable-inline-asm \
        --disable-runtime-cpudetect --cc=emcc --cxx=em++ --ar=emar --ranlib=emranlib --nm=emnm --strip=emstrip \
        --pkg-config=pkg-config --pkg-config-flags=--static --enable-gpl --enable-libx264 \
        --disable-encoders --enable-encoder=libx264,aac,pcm_f32le,wrapped_avframe \
        --disable-muxers --enable-muxer=mp4,mov,pcm_f32le \
        --disable-protocols --enable-protocol=file,pipe \
        --disable-filters --enable-filter=scale,fps,format,aformat,setsar,pad,aresample,anull,null,trim,atrim,transpose,hflip,vflip,rotate \
        --disable-bsfs --enable-bsf=noise,aac_adtstoasc,h264_mp4toannexb,hevc_mp4toannexb,extract_extradata,null
    make -j"$jobs" ffmpeg_g
    cp config.h config_components.h ../bin/
    emcc -O3 -msimd128 -sALLOW_MEMORY_GROWTH=1 -sSTACK_SIZE=5242880 -sINITIAL_MEMORY=67108864 \
        -sMAXIMUM_MEMORY=2147483648 -sMODULARIZE=1 -sEXPORT_NAME=FFmpegCLI \
        -sEXPORTED_RUNTIME_METHODS=callMain,FS,WORKERFS -sENVIRONMENT=worker \
        -sINVOKE_RUN=0 -sEXIT_RUNTIME=0 -sFILESYSTEM=1 -lworkerfs.js \
        fftools/ffmpeg*.o fftools/cmdutils.o fftools/opt_common.o -Wl,--start-group \
        libavfilter/libavfilter.a libavformat/libavformat.a libavcodec/libavcodec.a \
        libpostproc/libpostproc.a libswresample/libswresample.a libswscale/libswscale.a libavutil/libavutil.a \
        "$prefix/lib/libx264.a" -Wl,--end-group -lm -o ../bin/ffmpeg-cli.js
)
echo "Built bin/ffmpeg-cli.js and bin/ffmpeg-cli.wasm"
