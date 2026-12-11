#!/usr/bin/env python3
from pathlib import Path
import re
import sys

platform, path = sys.argv[1:]
text = Path(path).read_text()
if platform == "darwin":
    names = [line.strip().split(" ")[0] for line in text.splitlines()[1:] if line.strip()]
    assert names == ["/usr/lib/libSystem.B.dylib"], names
elif platform == "linux":
    names = re.findall(r"^\s*(\S+)", text, re.M)
    for name in names:
        assert any(token in name for token in ["linux-vdso", "libc.so", "libm.so", "libpthread.so", "libdl.so", "librt.so", "ld-linux"]), name
elif platform == "windows":
    names = re.findall(r"Name: (\S+\.dll)", text, re.I)
    allowed = {"kernel32.dll", "ws2_32.dll", "bcrypt.dll", "advapi32.dll", "crypt32.dll", "ucrtbase.dll", "msvcrt.dll", "ntdll.dll", "api-ms-win-core-synch-l1-2-0.dll"}
    assert names, "no Windows import table found"
    assert all(name.lower() in allowed or name.lower().startswith("api-ms-win-crt-") for name in names), names
else:
    raise ValueError(platform)
print(f"PASS {platform} linkage")
