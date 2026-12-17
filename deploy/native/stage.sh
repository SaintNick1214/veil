#!/bin/sh
set -eu
umask 022
# /src contains only the CLI package. /watch is viewer/build.py output.
install -d /cli/usr/bin /cli/usr/lib/odrm/odrm /site/usr/share/odrm-watch
install -m 0644 /src/odrm/*.py /cli/usr/lib/odrm/odrm/
install -m 0644 /src/LICENSE /src/COVERED.txt /src/THIRD_PARTY.md /src/COMMERCIAL.md /cli/usr/lib/odrm/
install -m 0644 /watch/* /site/usr/share/odrm-watch/
cat >/cli/usr/bin/odrm <<'ENTRYPOINT'
#!/usr/bin/python3 -I
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/odrm")
from odrm.__main__ import main
raise SystemExit(main())
ENTRYPOINT
chmod 0755 /cli/usr/bin/odrm
ln -s odrm /cli/usr/bin/veil-media
