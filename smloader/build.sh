#!/usr/bin/env bash
# Builds build/BetterWires.dll on Linux: needs clang, lld, Python with Pillow and Tk, and the Windows SDK from `xwin splat`.
set -e
cd "$(dirname "$0")"
X="${XWIN:-$HOME/.cache/cargo-xwin/xwin}"
python3 gen_assets.py
clang-cl --target=x86_64-pc-windows-msvc /nologo /c /O2 /MT /std:c++17 /EHsc /W3 -Wno-deprecated-declarations \
  /imsvc "$X/crt/include" /imsvc "$X/sdk/include/ucrt" /imsvc "$X/sdk/include/um" /imsvc "$X/sdk/include/shared" \
  /Ibuild /Fobuild/betterwires.obj betterwires.cpp
lld-link /nologo /dll /out:build/BetterWires.dll build/betterwires.obj \
  "/libpath:$X/crt/lib/x86_64" "/libpath:$X/sdk/lib/um/x86_64" "/libpath:$X/sdk/lib/ucrt/x86_64"
ls -l build/BetterWires.dll
python3 - <<'P'
# the package for the Releases page; always the same bytes for the same DLL
import zipfile
with zipfile.ZipFile("BetterWires-SMLoader.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for source, name in (("build/BetterWires.dll", "SMLoader/mods/BetterWires.dll"), ("LICENSE-SMLoader.txt", "LICENSE-SMLoader.txt")):
        z.writestr(zipfile.ZipInfo(name), open(source, "rb").read(), zipfile.ZIP_DEFLATED)
P
