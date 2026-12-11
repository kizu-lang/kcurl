#!/usr/bin/env python3
from pathlib import Path
import re
import sys
import tarfile
import zipfile

version, target = sys.argv[1:]
assert re.fullmatch(r"[A-Za-z0-9._-]+", version)
assert target in ["darwin-arm64", "linux-amd64", "linux-arm64", "windows-amd64"]
Path("dist").mkdir(exist_ok=True)
binary = "kcurl.exe" if target == "windows-amd64" else "kcurl"
files = [(Path(".artifacts") / binary, binary), (Path("LICENSE"), "LICENSE"), (Path("README.md"), "README.md")]
name = f"dist/kcurl-{version}-{target}"
if target == "windows-amd64":
    with zipfile.ZipFile(name + ".zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, member in files:
            archive.write(path, member)
else:
    with tarfile.open(name + ".tar.gz", "w:gz") as archive:
        for path, member in files:
            archive.add(path, arcname=member)
print(name)
