#!/bin/sh
# Disposable Grid test against an isolated provider image, with no account.
set -eu
umask 077
work="$(mktemp -d)"
image="odrm-providers-qa-$(basename "$work" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9')"
cleanup() {
  docker image rm "$image" >/dev/null 2>&1 || true
  rm -f "$work/input.mp4" "$work/grid.mp4" "$work/key.odrg" "$work/out.mp4"
  rmdir "$work"
}
trap cleanup EXIT
docker build --target providers --tag "$image" .
ffmpeg -nostdin -loglevel error -f lavfi -i 'testsrc2=s=320x180:r=24:d=2' -c:v libx264 -movflags +faststart "$work/input.mp4"
provider() {
  docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,nosuid,nodev,noexec --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$work,dst=/qa" "$image" "$@"
}
provider grid /qa/input.mp4 --out /qa/grid.mp4 --proof /qa/key.odrg
provider check /qa/grid.mp4 --proof /qa/key.odrg --out /qa/out.mp4
cmp "$work/input.mp4" "$work/out.mp4"
docker run --rm --network none --read-only --entrypoint python "$image" -B -m odrm s3 --help >/dev/null
echo "Provider image verified with no network, byte-exact Grid restore and S3 CLI."
