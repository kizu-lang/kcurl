#!/usr/bin/env python3
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix="kcurl-installer-") as temporary:
        directory = Path(temporary)
        tools = directory / "tools"
        tools.mkdir()
        release = directory / "release"
        release.mkdir()
        payload = b"#!/bin/sh\nprintf 'installed fixture\\n'\n"
        checksums = []
        for target in ["darwin-arm64", "linux-amd64", "linux-arm64"]:
            archive = release / f"kcurl-v0.1.0-{target}.tar.gz"
            with tarfile.open(archive, "w:gz") as package:
                member = tarfile.TarInfo("kcurl")
                member.size = len(payload)
                member.mode = 0o755
                package.addfile(member, io.BytesIO(payload))
            checksums.append(hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name)
        sums = release / "SHA256SUMS.txt"
        sums.write_text("\n".join(checksums) + "\n")
        (tools / "uname").write_text('#!/bin/sh\ncase "$1" in -s) echo "$MOCK_SYSTEM";; -m) echo "$MOCK_ARCH";; esac\n')
        (tools / "sysctl").write_text("#!/bin/sh\necho 1\n")
        (tools / "curl").write_text('''#!/bin/sh
output=
url=
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o) output=$2; shift 2 ;;
    --retry|-w) shift 2 ;;
    http*) url=$1; shift ;;
    *) shift ;;
  esac
done
case "$url" in
  */releases/latest) printf 'https://github.com/kizu-lang/kcurl/releases/tag/v0.1.0' ;;
  *) cp "$MOCK_RELEASE/${url##*/}" "$output" ;;
esac
''')
        for tool in tools.iterdir():
            tool.chmod(0o755)
        environment = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ["PATH"], MOCK_RELEASE=str(release))
        for system, architecture in [("Darwin", "arm64"), ("Linux", "x86_64"), ("Linux", "aarch64")]:
            destination = directory / f"install {system} {architecture}"
            environment.update(MOCK_SYSTEM=system, MOCK_ARCH=architecture, KCURL_INSTALL_DIR=str(destination))
            environment.pop("KCURL_VERSION", None)
            subprocess.run(["sh", str(ROOT / "install.sh")], env=environment, check=True, capture_output=True)
            assert (destination / "kcurl").read_bytes() == payload
            assert os.access(destination / "kcurl", os.X_OK)
        original_sums = sums.read_text()
        sums.write_text(original_sums.replace(original_sums.split()[0], "0" * 64))
        environment.update(MOCK_SYSTEM="Darwin", MOCK_ARCH="arm64", KCURL_VERSION="v0.1.0")
        sentinel = Path(environment["KCURL_INSTALL_DIR"]) / "kcurl"
        sentinel.write_bytes(b"existing binary")
        result = subprocess.run(["sh", str(ROOT / "install.sh")], env=environment, capture_output=True)
        assert result.returncode != 0 and b"SHA-256 verification failed" in result.stderr
        assert sentinel.read_bytes() == b"existing binary"
        print("PASS installer: three platforms, latest resolution, paths with spaces, checksum rejection preserves existing binary")


if __name__ == "__main__":
    main()
