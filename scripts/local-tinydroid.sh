#!/usr/bin/env bash
# Bring up TinyDroid as a local adb device on a machine with no /dev/kvm.
# This is a convenience for a laptop or a CI-less box; it is not the CI target.
# Verified on Ubuntu 22.04 (GLIBC 2.35), TinyDroid v0.11.4, TUNE-13 devDebug.
#
#   scripts/local-tinydroid.sh start [port]
#   scripts/local-tinydroid.sh stop
#
# Two things this script exists to encode, both learned the hard way:
#   1. TinyDroid wants GLIBC 2.39; an older host needs a newer libc and loader,
#      so it is started through a 2.41 loader with LD_LIBRARY_PATH set for that
#      one process only (never exported - that breaks every other binary).
#   2. TinyDroid re-executes itself, so /proc/self/exe must be the program:
#      the ELF interpreter is patched to point at the newer loader.
set -euo pipefail

ROOT=${TINYDROID_ROOT:-/tmp/tinydroid}
PORT=${2:-8099}
ADB_PORT=${ADB_PORT:-5555}
VER=v0.11.4
URL="https://github.com/zhinea/tinydroid/releases/download/$VER/tinydroid-v$VER-linux-x86_64.tar.xz"
LIBC_URL="http://archive.ubuntu.com/ubuntu/pool/main/g/glibc/libc6_2.41-6ubuntu1_amd64.deb"

stop() {
  pkill -f "$ROOT/tinydroid.patched" 2>/dev/null || true
  echo "stopped"
}

start() {
  mkdir -p "$ROOT" && cd "$ROOT"
  [ -f td.tar.xz ] || curl -sL -o td.tar.xz "$URL"
  [ -d tinydroid-linux-x86_64 ] || tar -xJf td.tar.xz
  if [ ! -x tinydroid.patched ]; then
    curl -sL -o libc6.deb "$LIBC_URL"
    mkdir -p glibc && dpkg-deb -x libc6.deb glibc
    ln -sf "$PWD/glibc/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2" "$ROOT/ld.so"
    python3 - "$ROOT" <<'PY'
import sys, os
root = sys.argv[1]
src = os.path.join(root, "tinydroid-linux-x86_64", "tinydroid")
dst = os.path.join(root, "tinydroid.patched")
data = bytearray(open(src, "rb").read())
old = b"/lib64/ld-linux-x86-64.so.2"
new = (root + "/ld.so").encode()
i = data.find(old)
assert i > 0, "ELF interpreter not found"
assert len(new) <= len(old), "path too long for PT_INTERP"
data[i:i + len(old)] = new + b"\0" * (len(old) - len(new))
open(dst, "wb").write(data)
os.chmod(dst, 0o755)
print("patched interpreter ->", new.decode())
PY
  fi
  cd tinydroid-linux-x86_64
  setsid nohup env LD_LIBRARY_PATH="$ROOT/glibc/usr/lib/x86_64-linux-gnu" \
    "$ROOT/tinydroid.patched" --serve "$PORT" --net --adb "$ADB_PORT" --no-stats --log 4 \
    > "$ROOT/tinydroid.log" 2>&1 &
  sleep 8
  adb connect "localhost:$ADB_PORT" >/dev/null 2>&1 || true
  sleep 2
  adb devices -l
  echo "screen: http://localhost:$PORT   adb: localhost:$ADB_PORT"
}

case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  *) echo "usage: $0 {start|stop} [port]"; exit 2 ;;
esac
