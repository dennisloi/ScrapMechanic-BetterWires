"""Writes build/assets.h: the pictures the DLL draws from. Uses src/customizer.py, so it needs Pillow and Tk."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.dont_write_bytecode = True
import customizer as c


def pack(data):
    """Run-length code: 0-127 = that many + 1 plain bytes, 128-255 = the next byte, n - 126 times."""
    out, plain, i = bytearray(), bytearray(), 0

    def flush():
        for k in range(0, len(plain), 128):
            out.append(len(plain[k:k + 128]) - 1)
            out.extend(plain[k:k + 128])
        plain.clear()

    while i < len(data):
        n = 1
        while n < 129 and i + n < len(data) and data[i + n] == data[i]:
            n += 1
        if n > 2:
            flush()
            out += bytes((n + 126, data[i]))
        else:
            plain += data[i:i + n]
        i += n
    flush()
    return bytes(out)


pictures = {n: c.load(f"Backup/{c.TEX}{n}.tga") for n in ("cw", "ccw", "controlled", "controlled_ccw")}
pictures |= {f"t_cp_{n}": c.load(f"Backup/{c.TEX}t_cp_{n}.png") for n in c.ICONS}
pictures |= {"wire": c.load(c.wire_file("Default")), "wire_alternative": c.load(c.wire_file("Alternative"))}
# The mod's own files, used as they are at 100%. The dot is stored at the size the game shows it in.
pictures |= {f"mod_{Path(r).stem}": c.load(r) for r in (c.TEX + "cw.tga", c.TEX + "ccw.tga", c.TEX + "controlled.tga", c.TEX + "controlled_ccw.tga",
                                                         *(f"{c.TEX}t_cp_{n}.png" for n in c.ICONS))}
pictures |= {f"blind_{n}": c.load(f"Alternative/Colourblind/{c.TEX}{n}.tga") for n in ("controlled", "controlled_ccw")}
pictures["mod_transparent"] = c.load("Alternative/NotConnectedBearing/" + c.UNCONNECTED)
pictures["mod_motorpoint"] = c.load(c.TEX + "motorpoint.png").resize((256, 256), c.Image.LANCZOS)
for i in range(1, 11):
    pictures[f"Default{i}"] = c.load(f"Backup/{c.TEX}j_{i:02}.png").getchannel("A")
    for font in c.NUMBER_FONTS[1:-1]:
        pictures[f"{font}{i}"] = c.number_shape(f"j_{i:02}", font)

lines = ["struct Asset { const char* name; int w, h, planes; const unsigned char* data; unsigned size; };"]
table = []
for k, (name, image) in enumerate(pictures.items()):
    data = pack(b"".join(p.tobytes() for p in image.split()))
    lines.append(f"static const unsigned char A{k}[] = {{{','.join(map(str, data))}}};")
    table.append(f'{{"{name}", {image.width}, {image.height}, {len(image.getbands())}, A{k}, sizeof A{k}}}')
lines.append("static const Asset ASSETS[] = {" + ", ".join(table) + "};")
# The presets, in the order of the fields of Settings.
NUM = ("bearing_size", "bearing_depth", "bearing_bar", "dot_percent", "icon_size", "dot_bar", "wire_bar", "number_size", "number_bar")
rgb = lambda s, k: "0x" + s[k][1:]
lines.append("struct Preset { const char* name; Settings s; };\nstatic const Preset PRESETS[] = {")
for name, s in c.PRESETS.items():
    fields = [*(str(s[k]) for k in NUM), str(c.NUMBER_FONTS.index(s["number_font"])), str(c.WIRE_STYLES.index(s["wire_style"])),
              *(str(s[k]).lower() for k in ("colourblind", "unconnected", "number_colours")), rgb(s, "number_colour"), rgb(s, "outline_colour"),
              "{" + ", ".join(rgb(s, f"number_{i}_colour") for i in range(1, 11)) + "}"]
    lines.append(f'    {{"{name}", {{{", ".join(fields)}}}}},')
lines.append("};")
lines.append("static const int RANGES[][2] = {" + ", ".join(f"{{{a}, {b}}}" for a, b in (c.RANGES[k] for k in NUM)) + "};")
mesh = (HERE.parent / "src" / c.MESH).read_bytes()
lines.append(f"static const unsigned char MESH[] = {{{','.join(map(str, mesh))}}};")
(HERE / "build").mkdir(exist_ok=True)
(HERE / "build/assets.h").write_text("\n".join(lines) + "\n")
print(len(pictures), "pictures")
