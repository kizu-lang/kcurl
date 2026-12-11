#!/bin/sh
set -eu

cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
version=v0.33.1
darwin_arm64_sha=972fec7bf61f1781c2a829763ed54666a561fd07cce7586ed73527b71a4f3864
linux_amd64_sha=93241a89072df432be456d90b9c69e464a4706555123472b0cf1e68003b4bddc
linux_arm64_sha=719df9bc9d14b4ec4a7591690c5f69b132efa1218940df85b8773a790ad305d7
windows_amd64_sha=65e7c2c5b48d63556d39b87b7542b3f6fd8c2c2023d78efbe403b6954e3792ca
live=0
cross=0
case "${1:-}" in
    '') ;;
    --live) live=1 ;;
    --cross-windows) cross=1 ;;
    *) echo 'Usage: scripts/check.sh [--live|--cross-windows]' >&2; exit 2 ;;
esac

system=$(uname -s)
machine=$(uname -m)
if [ "$system" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then machine=arm64; fi
case "$system/$machine" in
    Darwin/arm64) target=darwin-arm64; expected=$darwin_arm64_sha ;;
    Linux/x86_64) target=linux-amd64; expected=$linux_amd64_sha ;;
    Linux/aarch64|Linux/arm64) target=linux-arm64; expected=$linux_arm64_sha ;;
    *) echo "Unsupported build host: $system/$machine" >&2; exit 2 ;;
esac
cache=${KCURL_TOOLCHAIN_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/kcurl-toolchain}
directory=$cache/$version
archive=kizu-$version-$target.tar.gz
mkdir -p "$directory" .artifacts
if [ ! -f "$directory/$archive" ]; then
    curl -fLSs --retry 3 -o "$directory/$archive.part" "https://github.com/kizu-lang/kizu/releases/download/$version/$archive"
    mv "$directory/$archive.part" "$directory/$archive"
fi
actual=$(python3 - "$directory/$archive" <<'PY'
import hashlib, sys
with open(sys.argv[1], "rb") as source:
    digest = hashlib.sha256()
    for block in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(block)
    print(digest.hexdigest())
PY
)
if [ "$actual" != "$expected" ]; then echo "Kizu archive SHA-256 mismatch: $archive" >&2; exit 1; fi
tar -xzf "$directory/$archive" -C "$directory"
kizu=$directory/kizu-$version-$target/bin/kizu
KIZU_LIB_DIR=$directory/kizu-$version-$target/lib/kizu
export KIZU_LIB_DIR
"$kizu" version
"$kizu" lint src tests
python3 scripts/source-policy.py
python3 scripts/test-install.py

if [ "$cross" = 1 ]; then
    "$kizu" build --target native --triple x86_64-w64-windows-gnu --opt -o .artifacts/kcurl.exe .
    "$kizu" build --target native --triple x86_64-w64-windows-gnu --opt -o .artifacts/loopback-server.exe tests/server.kizu
    "$kizu" test --triple x86_64-w64-windows-gnu --opt -o .artifacts/unit-tests.exe .
    x86_64-w64-mingw32-strip .artifacts/kcurl.exe
    llvm-readobj --coff-imports .artifacts/kcurl.exe > .artifacts/linkage-windows.txt
    python3 scripts/linkage.py windows .artifacts/linkage-windows.txt
    echo "Cross-build verified; run unit-tests.exe and scripts/loopback.py on Windows."
    exit 0
fi

"$kizu" test .
"$kizu" build --target native --opt -o .artifacts/kcurl .
strip .artifacts/kcurl
"$kizu" build --target native --opt -o .artifacts/loopback-server tests/server.kizu
if [ "$system" = Darwin ]; then
    otool -L .artifacts/kcurl > .artifacts/linkage.txt
    python3 scripts/linkage.py darwin .artifacts/linkage.txt
else
    ldd .artifacts/kcurl > .artifacts/linkage.txt
    python3 scripts/linkage.py linux .artifacts/linkage.txt
fi
cat .artifacts/linkage.txt
wc -c .artifacts/kcurl
.artifacts/kcurl --version
python3 scripts/loopback.py
if [ "$live" = 1 ]; then
    "${KCURL_LIVE_PYTHON:-python3}" scripts/live.py
fi
