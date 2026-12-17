#!/usr/bin/env bash
# Build a standalone FFmpeg executable from the enclosed archives.
# Usage: bash native.sh linux|windows|macos INPUTS NEW_BUILD_DIR
set -eo pipefail
# Apple ships Bash 3, in which an empty array trips nounset.
[[ $# == 3 ]] || { echo "Usage: bash native.sh linux|windows|macos INPUTS NEW_BUILD_DIR" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
target=$1
jobs=${JOBS:-4}
export LC_ALL=C SOURCE_DATE_EPOCH=1797379200
case "$target:$(uname -s):$(uname -m)" in
  linux:Linux:x86_64|windows:Linux:x86_64|macos:Darwin:arm64) ;;
  *) echo 'Build on the matching host. Use Linux x86_64 for Windows cross builds.' >&2; exit 2 ;;
esac
python3 "$here/inputs.py" "$2" --extract native --to "$3"
cd "$3"
prefix=$PWD/sysroot
[[ "$prefix" != *[[:space:]]* ]] || { echo "Use a build path without spaces." >&2; exit 2; }
mkdir -p "$prefix"/{lib,include} bin
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig" PKG_CONFIG_PATH=
export CFLAGS="-O2 -ffile-prefix-map=$PWD=/src -fdebug-prefix-map=$PWD=/src"
export CXXFLAGS="$CFLAGS"
tool=''
ext=''
ff=()
xflags=()
mflags=()
if [ "$target" = windows ]; then
    tool=x86_64-w64-mingw32-
    ext=.exe
    ff+=(--enable-cross-compile --cross-prefix="$tool" --arch=x86_64 --target-os=mingw32 --pkg-config=pkg-config --extra-ldflags=-static --extra-ldflags=-Wl,--no-insert-timestamp)
    xflags+=(--host=x86_64-w64-mingw32 --cross-prefix="$tool")
    mflags+=(--cross-file "$here/mingw.ini")
elif [ "$target" = macos ]; then
    export MACOSX_DEPLOYMENT_TARGET=12.0
    export CC=clang CXX=clang++
    ff+=(--disable-videotoolbox --disable-audiotoolbox --disable-securetransport)
fi
echo '01 / zlib'
(
    cd zlib-1.4
    if [ "$target" = windows ]; then
        make -j"$jobs" -f win32/Makefile.gcc PREFIX="$tool" libz.a
        cp zlib.h zconf.h "$prefix/include/"
        cp libz.a "$prefix/lib/"
    else
        ./configure --static --prefix="$prefix"
        make -j"$jobs" libz.a
        make install
    fi
)
echo '02 / x264'
(
    cd x264-*
    ./configure --prefix="$prefix" --enable-static --enable-pic --disable-cli --disable-opencl \
        --disable-avs --disable-swscale --disable-lavf --disable-ffms --disable-gpac --disable-lsmash "${xflags[@]}"
    make -j"$jobs"
    make install
)
echo '03 / dav1d'
meson setup dav-build dav1d-1.5.1 "${mflags[@]}" --buildtype=release --default-library=static \
    --prefix="$prefix" --libdir=lib -Denable_tests=false -Denable_tools=false -Denable_docs=false \
    -Denable_examples=false --wrap-mode=nodownload
meson compile -C dav-build -j "$jobs"
meson install -C dav-build
echo '04 / FFmpeg'
(
    cd ffmpeg-8.1.4
    export CFLAGS="$CFLAGS -I$prefix/include" LDFLAGS="-L$prefix/lib"
    ./configure --disable-autodetect --disable-network --disable-devices --enable-indev=lavfi --disable-doc --disable-debug \
        --disable-ffplay --disable-ffprobe --disable-shared --enable-static --disable-hwaccels \
        --enable-gpl --enable-libx264 --enable-libdav1d --enable-zlib --pkg-config-flags=--static \
        --disable-encoders --enable-encoder=libx264,aac,webvtt,movtext,srt,subrip,ass,rawvideo,png,mjpeg,pcm_f32le,pcm_s16le,wrapped_avframe \
        --disable-protocols --enable-protocol=file,pipe,fd "${ff[@]}"
    make -j"$jobs" "ffmpeg$ext"
    cp "ffmpeg$ext" ../bin/
    cp config.h config_components.h ../bin/
)
echo "Built bin/ffmpeg$ext"
