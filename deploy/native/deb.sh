#!/bin/sh
set -eu
mkdir -p /out /cli/DEBIAN /site/DEBIAN
cat > /cli/DEBIAN/control <<'EOF'
Package: odrm-local
Version: 6.1.0-1
Section: video
Priority: optional
Architecture: all
Maintainer: VEIL preview builders <packaging@example.invalid>
Depends: python3 (>= 3.10), python3-cryptography (>= 42)
Description: Local VEIL encoder, restore and signed HTTP origin
 Local ODRB v2 owner tools. No automatic services.
EOF
cat > /site/DEBIAN/control <<'EOF'
Package: odrm-watch
Version: 6.1.0-1
Section: video
Priority: optional
Architecture: all
Maintainer: VEIL preview builders <packaging@example.invalid>
Description: Static VEIL Watch page
 Self-hosted browser player with all dependencies vendored.
EOF
dpkg-deb --root-owner-group --build /cli /out/
dpkg-deb --root-owner-group --build /site /out/
