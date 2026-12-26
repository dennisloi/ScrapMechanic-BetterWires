"""Compares the DLL's textures with the customizer's, for every preset and some extremes. Needs clang++."""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.dont_write_bytecode = True
import customizer as c
from PIL import Image

NUM = ("bearing_size", "bearing_depth", "bearing_bar", "dot_percent", "icon_size", "dot_bar", "wire_bar", "number_size", "number_bar")
exe = HERE.parent / "build/dump"
subprocess.run(["clang++", "-O2", "-std=c++17", f"-I{HERE.parent}/build", str(HERE / "dump.cpp"), "-o", str(exe)], check=True)
rels = [p.relative_to(c.HERE).as_posix() for p in sorted((c.HERE / c.TEX).iterdir())] + [c.UNCONNECTED]
cases = dict(c.PRESETS)
cases |= {f"font {f}": {**c.DEFAULTS, "number_font": f, "number_size": 140, "number_colour": "#ff8000"} for f in c.NUMBER_FONTS}
cases |= {f"wire {w}": {**c.DEFAULTS, "wire_style": w, "wire_bar": 170} for w in c.WIRE_STYLES}
cases["smallest"] = {**c.DEFAULTS, **{k: r[0] for k, r in c.RANGES.items()}}
cases["largest"] = {**c.DEFAULTS, **{k: r[1] for k, r in c.RANGES.items()}, "unconnected": True}
worst = 0
for name, s in cases.items():
    with tempfile.TemporaryDirectory() as tmp:
        rgb = lambda k: int(s[k][1:], 16)
        text = " ".join(str(x) for x in [*(s[k] for k in NUM), c.NUMBER_FONTS.index(s["number_font"]), c.WIRE_STYLES.index(s["wire_style"]),
                        *(int(s[k]) for k in ("colourblind", "unconnected", "number_colours")), rgb("number_colour"), rgb("outline_colour"),
                        *(rgb(f"number_{i}_colour") for i in range(1, 11)), *(r.removeprefix("Data/") for r in rels)])
        ms = subprocess.run([str(exe), tmp], input=text, capture_output=True, text=True, check=True).stdout
        bad = []
        for rel in rels:
            want = c.mod_file(rel, s)
            raw = (Path(tmp) / (Path(rel).name + ".raw")).read_bytes()
            w, h = int.from_bytes(raw[:4], "little"), int.from_bytes(raw[4:8], "little")
            if want is None:
                assert w == 0, rel
                continue
            want = c.load(want) if isinstance(want, str) else want
            got = Image.frombytes("RGBA", (w, h), raw[8:])
            if want.size != got.size:
                want = want.resize(got.size, Image.LANCZOS)
            flat = [Image.alpha_composite(Image.new("RGBA", got.size, (90, 140, 200, 255)), i).convert("RGB").tobytes() for i in (want, got)]
            diff = sum(abs(a - b) for a, b in zip(*flat)) / len(flat[0])
            worst = max(worst, diff)
            if diff > 1.5:
                bad.append(f"{Path(rel).name} {diff:.1f}")
        print("FAIL" if bad else "ok  ", f"{name:18} {ms:>4} ms", *bad)
print(f"largest average difference: {worst:.2f} of 255")
