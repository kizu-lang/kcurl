#!/bin/sh
set -eu

base=https://github.com/kizu-lang/kcurl
version=${KCURL_VERSION:-}
destination=${KCURL_INSTALL_DIR:-$HOME/.local/bin}
system=$(uname -s)
machine=$(uname -m)
if [ "$system" = Darwin ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then machine=arm64; fi
case "$system/$machine" in
    Darwin/arm64|Darwin/aarch64) target=darwin-arm64 ;;
    Linux/x86_64|Linux/amd64) target=linux-amd64 ;;
    Linux/aarch64|Linux/arm64) target=linux-arm64 ;;
    *) echo "kcurl: unsupported platform $system/$machine" >&2; exit 1 ;;
esac
if ! command -v curl >/dev/null 2>&1; then echo 'kcurl: curl is required to download the release' >&2; exit 1; fi
if [ -z "$version" ]; then
    latest=$(curl -fLSs -I -o /dev/null -w '%{url_effective}' "$base/releases/latest")
    version=${latest##*/}
fi
case "$version" in v[0-9]*) ;; [0-9]*) version=v$version ;; *) echo 'kcurl: invalid KCURL_VERSION' >&2; exit 1 ;; esac
case "$version" in *[!a-zA-Z0-9._-]*) echo 'kcurl: invalid KCURL_VERSION' >&2; exit 1 ;; esac
temporary=$(mktemp -d "${TMPDIR:-/tmp}/kcurl-install.XXXXXXXX")
trap 'rm -rf "$temporary"' EXIT HUP INT TERM
archive=kcurl-$version-$target.tar.gz
release=$base/releases/download/$version
curl -fLSs --retry 3 -o "$temporary/$archive" "$release/$archive"
curl -fLSs --retry 3 -o "$temporary/SHA256SUMS.txt" "$release/SHA256SUMS.txt"
expected=$(awk -v file="$archive" '$2 == file || $2 == "*" file { print $1 }' "$temporary/SHA256SUMS.txt")
case "$expected" in ''|*[!a-fA-F0-9]*) echo 'kcurl: missing or invalid release checksum' >&2; exit 1 ;; esac
if [ "${#expected}" -ne 64 ]; then echo 'kcurl: invalid release checksum length' >&2; exit 1; fi
if command -v sha256sum >/dev/null 2>&1; then actual=$(sha256sum "$temporary/$archive" | awk '{print $1}');
elif command -v shasum >/dev/null 2>&1; then actual=$(shasum -a 256 "$temporary/$archive" | awk '{print $1}');
else echo 'kcurl: sha256sum or shasum is required' >&2; exit 1; fi
if [ "$actual" != "$expected" ]; then echo 'kcurl: SHA-256 verification failed' >&2; exit 1; fi
tar -xzf "$temporary/$archive" -C "$temporary" kcurl
mkdir -p "$destination"
install -m 755 "$temporary/kcurl" "$destination/kcurl"
printf 'Installed %s to %s/kcurl\n' "$version" "$destination"
case ":$PATH:" in *":$destination:"*) ;; *) printf 'Add this directory to PATH: %s\n' "$destination" ;; esac
