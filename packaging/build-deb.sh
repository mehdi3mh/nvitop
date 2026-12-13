#!/usr/bin/env bash
# Build dist/workstation-guardian_<version>_all.deb from this checkout.
#
#   packaging/build-deb.sh            # version 1.0.0
#   VERSION=1.1.0 packaging/build-deb.sh
#
# Needs: dpkg-deb, inkscape or rsvg-convert (to render the icon), and nvidia-ml-py installed in
# ./venv or importable by python3 (its pynvml.py is bundled into the package).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${VERSION:-1.0.0}"
PKG=workstation-guardian
MAINTAINER="${MAINTAINER:-$(git -C "$ROOT" config user.name) <$(git -C "$ROOT" config user.email)>}"
HOMEPAGE=https://github.com/mehdi3mh/nvitop

BUILD="$ROOT/build/deb/${PKG}_${VERSION}_all"
OUT="$ROOT/dist/${PKG}_${VERSION}_all.deb"
LIB="$BUILD/usr/lib/$PKG"

rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" "$LIB/assets" "$BUILD/usr/bin" \
    "$BUILD/usr/share/applications" "$BUILD/usr/share/doc/$PKG"

# --- application and bundled libraries -------------------------------------
cp "$ROOT"/guardian_*.py "$LIB/"
cp -r "$ROOT/nvitop" "$LIB/"
cp "$ROOT"/assets/guardian-{64,256}.png "$LIB/assets/"

PYNVML="$(
    { [ -x "$ROOT/venv/bin/python" ] && "$ROOT/venv/bin/python" -c 'import pynvml; print(pynvml.__file__)'; } 2>/dev/null ||
    python3 -c 'import pynvml; print(pynvml.__file__)'
)"
cp "$PYNVML" "$LIB/pynvml.py"
find "$LIB" -name __pycache__ -prune -exec rm -rf {} +

install -m755 "$ROOT/packaging/deb/workstation-guardian" "$BUILD/usr/bin/$PKG"
install -m644 "$ROOT/packaging/deb/workstation-guardian.desktop" "$BUILD/usr/share/applications/"

# --- icons ------------------------------------------------------------------
render() {  # render <size> <output.png>
    if command -v inkscape >/dev/null; then
        inkscape "$ROOT/assets/guardian.svg" -w "$1" -h "$1" -o "$2" >/dev/null 2>&1
    else
        rsvg-convert -w "$1" -h "$1" -o "$2" "$ROOT/assets/guardian.svg"
    fi
}
for size in 16 24 32 48 64 128 256 512; do
    dir="$BUILD/usr/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$dir"
    render "$size" "$dir/$PKG.png"
done
install -Dm644 "$ROOT/assets/guardian.svg" "$BUILD/usr/share/icons/hicolor/scalable/apps/$PKG.svg"

# --- copyright --------------------------------------------------------------
{
    echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
    echo "Upstream-Name: Workstation Guardian"
    echo "Source: $HOMEPAGE"
    echo "Comment: Desktop front end built on nvitop (https://github.com/XuehaiPan/nvitop)."
    echo
    echo "Files: *"
    echo "Copyright: Xuehai Pan and nvitop contributors; Workstation Guardian contributors"
    echo "License: Apache-2.0 AND GPL-3.0-only"
    echo " The nvitop library (nvitop/api) is Apache-2.0; the rest is GPL-3.0-only."
    echo " Full texts: /usr/share/common-licenses/Apache-2.0 and /usr/share/common-licenses/GPL-3."
    echo
    echo "Files: usr/lib/$PKG/pynvml.py"
    echo "Copyright: 2011-2025 NVIDIA Corporation"
    echo "License: BSD-3-Clause"
    sed -n '/Redistribution and use/,/POSSIBILITY OF SUCH DAMAGE/p' "$LIB/pynvml.py" | sed 's/^# \{0,1\}/ /; s/^ *$/ ./'
} > "$BUILD/usr/share/doc/$PKG/copyright"

# --- control files ----------------------------------------------------------
SIZE_KB="$(du -sk --exclude=DEBIAN "$BUILD" | cut -f1)"
cat > "$BUILD/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-tk, python3-psutil (>= 5.6.6)
Recommends: nvidia-utils | nvidia-driver
Installed-Size: $SIZE_KB
Maintainer: $MAINTAINER
Homepage: $HOMEPAGE
Description: desktop monitor for NVIDIA GPUs, Python environments and ROS 2
 Workstation Guardian is a lightweight Tkinter window for a workstation:
 live GPU, CPU, memory and network graphs, GPU processes, every Python
 environment (system, conda, venv, pyenv, ROS) with its installed packages,
 and the ROS 2 nodes and Gazebo simulations that are running.
 It is built on nvitop.
EOF

cat > "$BUILD/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e
python3 -m compileall -q /usr/lib/$PKG >/dev/null 2>&1 || true
EOF
cat > "$BUILD/DEBIAN/prerm" <<EOF
#!/bin/sh
set -e
find /usr/lib/$PKG -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
EOF
chmod 755 "$BUILD/DEBIAN/postinst" "$BUILD/DEBIAN/prerm"

find "$BUILD" -type d -exec chmod 755 {} +
find "$BUILD/usr" -type f ! -path "*/usr/bin/*" -exec chmod 644 {} +

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group -Zxz --build "$BUILD" "$OUT" >/dev/null
echo "$OUT"
