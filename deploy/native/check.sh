#!/bin/sh
set -eu
umask 077
# Check separate installations. This script runs only in disposable builds.
case "$1" in
  apt)
    install_one() { apt-get install -y --no-install-recommends /out/"$1"_*.deb; }
    remove_one() { apt-get purge -y "$1"; }
    ;;
  dnf)
    install_one() { dnf -y --setopt=install_weak_deps=False install /out/"$1"-*.rpm; }
    remove_one() { dnf -y remove "$1"; }
    ;;
  *) exit 2 ;;
esac
test ! -e /usr/bin/odrm
test ! -L /usr/bin/veil-media
test ! -d /usr/share/odrm-watch
install_one odrm-watch
test -s /usr/share/odrm-watch/index.html
test -s /usr/share/odrm-watch/playback-worker.js
test -s /usr/share/odrm-watch/mp4-license.txt
test ! -e /usr/bin/odrm
test ! -L /usr/bin/veil-media
install_one odrm-local
veil-media --version
work="$(mktemp -d)"
cd "$work"
# Deterministic multi-record input, including an incomplete trailing chunk.
python3 -c "open('original','xb').write(bytes(range(256))*1301+b'!')"
odrm encode original --key-out owner/item.odrk --store objects
veil-media restore objects/*.odrb --key owner/item.odrk --out restored
cmp original restored
odrm init-signer --out owner/read.key
odrm share --key owner/item.odrk --signing-key owner/read.key --watch http://127.0.0.1:8787 --out owner/demo.link
test "$(stat -c %a owner/demo.link)" = 600
test "$(stat -c %a owner/item.odrk)" = 600
mkdir library
ln original library/demo.mp4
cat > queue.json <<EOF
{"inbox":"$work/inbox","owner":"$work/owner","store":"$work/objects","sources":{"manual":{"root":"$work/library"}}}
EOF
export ODRM_QUEUE_CONFIG="$work/queue.json"
odrm queue enqueue "$work/library/demo.mp4"
odrm queue work
odrm queue index --out "$work/owner/index.json"
grep -q 'demo.mp4' owner/index.json
test "$(stat -c %a owner/index.json)" = 600
remove_one odrm-local
test ! -e /usr/bin/odrm
test ! -L /usr/bin/veil-media
test ! -e /usr/lib/odrm
test -s /usr/share/odrm-watch/index.html
remove_one odrm-watch
test ! -e /usr/share/odrm-watch
test -s owner/item.odrk
test -s owner/read.key
test -s owner/demo.link
cmp original restored
echo "$1 install, encode, restore, share, independent uninstall and owner retention passed"
touch /verified
