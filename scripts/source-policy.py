#!/usr/bin/env python3
from pathlib import Path
import re

root = Path(__file__).resolve().parent.parent
count = 0
for directory in [root / "src", root / "tests"]:
    for source in directory.rglob("*.kizu"):
        text = source.read_text()
        tokens = re.findall(r'"[^"\n]*"|\'(?:\\.|[^\'\\])*\'|//|/\*', text)
        assert "//" not in tokens and "/*" not in tokens, f"comments in {source.relative_to(root)}"
        count += 1
print(f"PASS no source comments in {count} Kizu files")
