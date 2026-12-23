#!/usr/bin/env python3
"""Build Release/ (the folder uploaded to the Steam Workshop) from src/."""
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
OUT = ROOT / "Release"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_files(base):
    return [p for p in sorted((base / "Data").rglob("*")) if p.is_file()]


# Every file we replace needs an original to go back to.
originals = {p.relative_to(SRC / "Backup") for p in data_files(SRC / "Backup")}
mod_files = []
for base in [SRC, *sorted((SRC / "Alternative").iterdir())]:
    for path in data_files(base):
        if path.relative_to(base) not in originals:
            raise SystemExit(f"No original in src/Backup for {path.relative_to(ROOT)}")
        mod_files.append(path)

# The installers use this list to recognise our files, including those from older
# versions, so hashes are only ever added. Commit it after changing a texture.
hash_file = SRC / "mod-hashes.txt"
hashes = set(hash_file.read_text().split()) | {sha256(p) for p in mod_files}
clash = [p.name for p in data_files(SRC / "Backup") if sha256(p) in hashes]
if clash:
    raise SystemExit(f"These originals are identical to mod files: {clash}")
hash_file.write_text("\n".join(sorted(hashes)) + "\n", newline="\n")

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns("steam-description.txt", "__pycache__"))

# The Workshop text lives in steam-description.txt.
info = json.loads((SRC / "description.json").read_text(encoding="utf-8"))
text = (SRC / "steam-description.txt").read_text(encoding="utf-8").strip()
info["description"] = text.replace("\n", "\r\n")
(OUT / "description.json").write_text(
    json.dumps(info, indent=3, separators=(",", " : "), ensure_ascii=False) + "\n", encoding="utf-8")

print(f"Built {OUT} ({sum(p.is_file() for p in OUT.rglob('*'))} files)")
