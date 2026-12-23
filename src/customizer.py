#!/usr/bin/env python3
"""Better Wires customizer: choose options, adjust sizes, preview and install.

Needs Python 3.9+ with Tk, and Pillow (python -m pip install pillow).
"""
import colorsys
import hashlib
import io
import json
import math
import os
import re
import shutil
import struct
import sys
import tempfile
import tkinter as tk
import traceback
from functools import lru_cache
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont, ImageTk
except ImportError:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("Better Wires", "Pillow is missing. Install it with:\n\npython -m pip install pillow")
    sys.exit(1)

HERE = Path(__file__).resolve().parent
TEX = "Data/Textures/ConnectTool/"
MESH = "Data/Mesh/bearing_connect.mesh"
UNCONNECTED = "Data/Textures/transparent.tga"
ICONS = ("driverseat", "battery", "gas", "water", "chemical", "ammo")

# Colours for 1 to 10 when each number has its own.
NUMBER_COLOURS = ("#ffffff", "#4da6ff", "#5ae65a", "#ffe03d", "#ff9426", "#c98aff", "#2ee6d6", "#ff9ad5", "#ff5252",
                  "#cfa878")

# Sliders are percentages: sizes of the original game's, black bars of the normal Better Wires look.
# Better Wires has smaller dots than the game, so its normal look is 67%.
DEFAULTS = {
    "bearing_size": 100, "bearing_depth": 100, "bearing_bar": 100,
    "dot_percent": 67, "icon_size": 100, "dot_bar": 100,
    "wire_bar": 100, "number_size": 100, "number_bar": 100,
    "number_font": "Default", "number_colour": "#ffffff", "outline_colour": "#000000", "number_colours": False,
    **{f"number_{i}_colour": colour for i, colour in enumerate(NUMBER_COLOURS, 1)},  # used when number_colours is on
    "wire_style": "Default", "colourblind": False, "unconnected": False,
}
RANGES = {
    "bearing_size": (40, 150), "bearing_depth": (40, 200), "bearing_bar": (0, 250),
    "dot_percent": (25, 105), "icon_size": (40, 105), "dot_bar": (0, 300),
    "wire_bar": (0, 400), "number_size": (40, 200), "number_bar": (0, 250),
}


def chevron(x, length, thickness, half=11):
    """A ">" shape whose tip is at x + length."""
    return [(x, 16 - half), (x + thickness, 16 - half), (x + length, 16), (x + thickness, 16 + half),
            (x, 16 + half), (x + length - thickness, 16)]


def triangle(x, length, half=11):
    return [(x, 16 - half), (x + length, 16), (x, 16 + half)]


# Wire arrows, as shapes on the 256x32 wire texture, which repeats along the wire.
# They point right, like the game's own arrow.
ARROWS = {
    "Triangle": [triangle(108, 40)],
    "Many triangles": [triangle(x + 20, 26) for x in range(0, 256, 64)],
    "Chevron": [chevron(110, 34, 13)],
    "Double chevron": [chevron(100, 30, 11), chevron(124, 30, 11)],
    "Many chevrons": [chevron(x + 18, 26, 10) for x in range(0, 256, 64)],
    "Long arrow": [[(60, 13), (150, 13), (150, 5), (192, 16), (150, 27), (150, 19), (60, 19)]],
    "Fishbone": [chevron(x + 6, 20, 6) for x in range(0, 256, 32)],
    "None": [],
}
WIRE_STYLES = ("Default", "Alternative", *ARROWS)

# "Default" is the game's current font, "Classic" its older one, "Pixel" is drawn from PIXELS.
# The others are files in the Fonts folder.
NUMBER_FONTS = ("Default", "Classic", "Condensed", "Wide", "Serif", "Soft", "Pixel")
CHOICES = {"wire_style": WIRE_STYLES, "number_font": NUMBER_FONTS}
# Rows of three pixels for the digits 0 to 9, one octal digit per row.
PIXELS = ("75557", "26227", "71747", "71717", "55711", "74717", "74757", "71111", "75757", "75717")

# Each preset lists only what differs from the normal look.
PRESETS = {name: {**DEFAULTS, **changes} for name, changes in {
    "Better Wires": {},
    "Small": {"bearing_size": 66, "dot_percent": 39, "icon_size": 75, "number_size": 75, "number_bar": 70},
    "Thin lines": {"bearing_bar": 50, "dot_bar": 50, "number_bar": 60, "wire_bar": 50, "wire_style": "Chevron"},
    "Bold": {"bearing_bar": 170, "dot_bar": 200, "number_size": 115, "number_bar": 150, "wire_bar": 200, "wire_style": "Triangle",
             "unconnected": True},
    "Dense logic": {"dot_percent": 47, "icon_size": 80, "number_size": 85, "wire_style": "Many chevrons"},
    "High contrast": {"bearing_bar": 150, "dot_percent": 74, "dot_bar": 180, "number_size": 130, "number_bar": 150, "wire_bar": 200,
                      "wire_style": "Many triangles", "unconnected": True, "colourblind": True},
    "Colourblind": {"colourblind": True},
    "Colourful numbers": {"number_size": 115, "number_colours": True},
    "No black bars": {"bearing_bar": 0, "dot_bar": 0, "wire_bar": 0, "wire_style": "Chevron"},
}.items()}


def valid_settings(data):
    """Complete settings from a saved file, ignoring anything unexpected."""
    out = dict(DEFAULTS)
    if isinstance(data, dict):
        if type(data.get("dot_size")) is int:
            # Up to version 1.1.1, 100% was the Better Wires dot.
            data = {"dot_percent": round(data["dot_size"] * 79 / 118), **data}
        for key, default in DEFAULTS.items():
            value = data.get(key)
            if type(value) is not type(default) or value not in CHOICES.get(key, (value,)):
                continue
            if key.endswith("_colour") and not re.fullmatch("#[0-9a-f]{6}", value):
                continue
            if key in RANGES:
                low, high = RANGES[key]
                value = max(low, min(high, value))
            out[key] = value
    return out


# ---------------------------------------------------------------- mesh

class Mesh:
    """The game's mesh file: 32-byte vertices (position, normal, uv), then 16-bit indices."""

    START = 111

    def __init__(self, data):
        self.data = data
        self.vertices = []
        pos = self.START
        while True:
            vertex = struct.unpack_from("<8f", data, pos)
            if abs(sum(n * n for n in vertex[3:6]) - 1) > 0.01:
                break
            self.vertices.append(vertex)
            pos += 32
        pos = data.index(b"\n", pos + 6) + 2  # skip the material name
        count = struct.unpack_from("<I", data, pos)[0]
        self.indices = struct.unpack_from(f"<{count}H", data, pos + 5)  # one flag byte after the count
        self.bounds = pos + 5 + count * 2 + 14

    def scaled(self, size, depth):
        """Scale around the centre of the marker, which sits off the origin along z."""
        zs = [v[2] for v in self.vertices]
        middle = (min(zs) + max(zs)) / 2
        out = bytearray(self.data)
        points = []
        for i, (x, y, z, *_rest) in enumerate(self.vertices):
            point = (x * size, y * size, middle + (z - middle) * size * depth)
            points.append(point)
            struct.pack_into("<3f", out, self.START + 32 * i, *point)
        axes = list(zip(*points))
        radius = max(math.dist(p, (0, 0, 0)) for p in points)
        struct.pack_into("<7f", out, self.bounds, *map(min, axes), *map(max, axes), radius)
        return bytes(out)


# ---------------------------------------------------------------- textures

@lru_cache(maxsize=None)
def load(path):
    return Image.open(HERE / path).convert("RGBA")


def disc(size, radius):
    """Smooth filled circle as a mask."""
    big = Image.new("L", (size * 4, size * 4), 0)
    if radius > 0:
        c = size * 2
        ImageDraw.Draw(big).ellipse((c - radius * 4, c - radius * 4, c + radius * 4 - 1, c + radius * 4 - 1), fill=255)
    return big.resize((size, size), Image.BOX)


def grow(mask, radius):
    """Thicken a mask by a number of pixels, with soft edges."""
    if radius <= 0:
        return mask.copy()
    out = mask.copy()
    reach = int(radius + 1.5)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            weight = min(1, radius + 0.5 - math.hypot(dx, dy))
            if weight > 0:
                shifted = Image.new("L", mask.size, 0)
                shifted.paste(mask, (dx, dy))
                out = ImageChops.lighter(out, shifted.point(lambda v, w=weight: int(v * w)))
    return out


def solid(colour, mask):
    image = Image.new("RGBA", mask.size, colour)
    image.putalpha(mask)
    # Keep hidden pixels black so no light fringe appears when the game shrinks the texture.
    return Image.composite(image, Image.new("RGBA", mask.size, (0, 0, 0, 0)), mask.point(lambda v: 255 if v else 0))


def scale_about_centre(image, factor):
    if factor == 1:
        return image
    side = max(1, round(image.width * factor))
    out = Image.new("RGBA", image.size, (0, 0, 0, 0))
    offset = (image.width - side) // 2
    out.paste(image.resize((side, side), Image.LANCZOS), (offset, offset))
    return out


@lru_cache(maxsize=256)
def bearing_texture(name, bar, depth, colourblind):
    size = 128
    inner = 61 - 7.3 * bar  # the mesh shows the texture up to a radius of 61 pixels
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    if name != "transparent":
        art = load(f"Backup/{TEX}{name}.tga")
        if name in ("cw", "ccw"):
            alpha = art.getchannel("A")  # the game's arrows are half transparent
            counts = alpha.histogram()
            body = max(range(64, 256), key=counts.__getitem__)  # opacity of the arrows' flat area
            art = solid((0, 0, 0), alpha.point(lambda v: min(255, v * 255 // body)))
            outline, width = (235, 235, 235), 2.5
        else:
            if colourblind:
                red, green, _blue, alpha = art.split()
                reddish = ImageChops.subtract(red, green).point(lambda v: 255 if v else 0)
                art = Image.composite(Image.new("RGB", art.size, (255, 158, 0)),
                                      Image.new("RGB", art.size, (0, 107, 217)), reddish)
                art.putalpha(alpha)
            outline, width = (0, 0, 0), 1.5
        art = scale_about_centre(art, min(1, inner / 54))  # make room for a thick ring
        out = Image.alpha_composite(solid(outline, grow(art.getchannel("A"), width)), art)

    if bar > 0:
        ring = ImageChops.subtract(disc(size, 63.5), disc(size, inner))
        out = Image.alpha_composite(out, solid((0, 0, 0), ring))
        # The side of the marker is drawn from the 20x16 pixels in the top-left corner:
        # the columns at each end become the two black bars.
        width = min(10, 4 * bar / depth)
        for x in range(20):
            cover = max(0, min(1, width - min(x, 19 - x)))
            for y in range(16):
                out.putpixel((x, y), (0, 0, 0, round(255 * cover)))
    return out


@lru_cache(maxsize=256)
def dot_texture(size, bar):
    outer = 118 * size  # the radius of the original dot
    if bar == 0:
        return solid((255, 255, 255), disc(256, outer))
    out = solid((0, 0, 0), disc(256, outer))
    return Image.alpha_composite(out, solid((255, 255, 255), disc(256, outer - 6.6 * bar)))


@lru_cache(maxsize=256)
def icon_texture(name, size, bar):
    outer = 120 * size
    art = scale_about_centre(load(f"Backup/{TEX}{name}.png"), outer / 119)
    # Clip the art just inside the edge so nothing pale shows around the ring.
    art.putalpha(ImageChops.multiply(art.getchannel("A"), disc(256, outer - 0.5)))
    if bar > 0:
        ring = ImageChops.subtract(disc(256, outer), disc(256, outer - 7 * bar))
        art = Image.alpha_composite(art, solid((0, 0, 0), ring))
    return art


@lru_cache(maxsize=None)
def number_shape(name, font):
    """The number as a large mask, cropped, with the height it has at 100% size."""
    text = str(int(name[2:]))
    if font == "Classic":
        left = (int(text) - 1) * 128
        mask = load("Fonts/classic.png").convert("L").crop((left, 0, left + 128, 128))
    elif font == "Pixel":
        mask = Image.new("L", (4 * len(text) - 1, 5), 0)
        for i, digit in enumerate(text):
            for y, row in enumerate(PIXELS[int(digit)]):
                for x in range(3):
                    if int(row) & (4 >> x):
                        mask.putpixel((i * 4 + x, y), 255)
        mask = mask.resize((mask.width * 40, 200), Image.NEAREST)
    else:
        # Opened from memory, because Pillow cannot open every Windows path.
        face = ImageFont.truetype(io.BytesIO((HERE / f"Fonts/{font}.ttf").read_bytes()), 280)
        mask = Image.new("L", (640, 400), 0)
        ImageDraw.Draw(mask).text((320, 200), text, font=face, anchor="mm", fill=255)
    return mask.crop(mask.getbbox())


@lru_cache(maxsize=256)
def number_texture(name, size, font, bar, colour, outline):
    width = 3 * bar
    room = 126 - 2 * width  # the outline has to fit in the 128-pixel texture too
    if font == "Default":
        alpha = load(f"Backup/{TEX}{name}.png").getchannel("A")
        shape = alpha.crop(alpha.getbbox())
    else:
        alpha, shape = None, number_shape(name, font)
    if alpha is None or size != 1:
        factor = min(42 * size / shape.height, room / shape.width)  # the game's numbers are 42 pixels tall
        # Exact position and size, so that numbers grow smoothly from the centre.
        side = 128 / factor
        left, top = (shape.width - side) / 2, (shape.height - side) / 2
        pad = math.ceil(max(0, -left, -top)) + 1
        canvas = Image.new("L", (shape.width + 2 * pad, shape.height + 2 * pad), 0)
        canvas.paste(shape, (pad, pad))
        alpha = canvas.resize((128, 128), Image.LANCZOS, (left + pad, top + pad, left + pad + side, top + pad + side))
    return Image.alpha_composite(solid(outline, grow(alpha, width)), solid(colour, alpha))


@lru_cache(maxsize=None)
def arrow_texture(style):
    """The normal wire with other arrows drawn on it."""
    normal = load(TEX + "connection.tga")
    width, height = normal.size
    shapes = Image.new("L", (width * 4, height * 4), 0)
    draw = ImageDraw.Draw(shapes)
    for shape in ARROWS[style]:
        draw.polygon([(x * 4, y * 4) for x, y in shape], fill=255)
    shapes = shapes.resize((width, height), Image.BOX)
    out = Image.new("RGBA", normal.size, normal.getpixel((0, height // 2)))
    out.paste((0, 0, 0, out.getpixel((0, 0))[3]), (0, 0), shapes)
    edge = normal.crop((0, 0, width, 2))
    out.paste(edge, (0, 0))
    out.paste(edge, (0, height - 2))
    return out


@lru_cache(maxsize=256)
def wire_texture(style, bar):
    if style in ARROWS:
        source = arrow_texture(style)
    else:
        source = load(wire_file(style))
    if bar == 1:
        return source
    out = source.copy()
    width, height = out.size
    edge = source.crop((0, 0, 1, 1)).resize((width, 1))
    rows = 2 * bar
    for i in range(max(2, math.ceil(rows))):
        cover = max(0, min(1, rows - i))
        for y, inside in ((i, max(i, 2)), (height - 1 - i, min(height - 1 - i, height - 3))):
            line = source.crop((0, inside, width, inside + 1))
            out.paste(Image.blend(line, edge, cover), (0, y))
    return out


# ---------------------------------------------------------------- the mod's files

def wire_file(style):
    return ("Alternative/Alternative Wires/" if style == "Alternative" else "") + TEX + "connection.tga"


def mod_file(rel, s):
    """Return a path (unchanged mod file), an image, bytes, or None for the game's original."""
    pct = {k: v / 100 for k, v in s.items() if type(v) in (int, float)}
    name = Path(rel).stem

    if rel == MESH:
        if pct["bearing_size"] == pct["bearing_depth"] == 1:
            return rel
        return Mesh((HERE / rel).read_bytes()).scaled(pct["bearing_size"], pct["bearing_depth"])

    if rel == UNCONNECTED or name in ("cw", "ccw", "controlled", "controlled_ccw"):
        if rel == UNCONNECTED and not s["unconnected"]:
            return None
        if pct["bearing_bar"] == pct["bearing_depth"] == 1:
            if rel == UNCONNECTED:
                return "Alternative/NotConnectedBearing/" + rel
            if s["colourblind"] and name.startswith("controlled"):
                return "Alternative/Colourblind/" + rel
            return rel
        return bearing_texture(name, pct["bearing_bar"], pct["bearing_depth"], s["colourblind"])

    if name == "connection":
        style = s["wire_style"]
        if pct["wire_bar"] == 1 and style not in ARROWS:
            return wire_file(style)
        return wire_texture(style, pct["wire_bar"])
    if name == "motorpoint":
        if s["dot_percent"] == DEFAULTS["dot_percent"] and pct["dot_bar"] == 1:
            return rel
        return dot_texture(pct["dot_percent"], pct["dot_bar"])
    if name.startswith("t_cp_"):
        return rel if pct["icon_size"] == pct["dot_bar"] == 1 else icon_texture(name, pct["icon_size"], pct["dot_bar"])
    if name.startswith("j_"):
        colour = s[f"number_{int(name[2:])}_colour" if s["number_colours"] else "number_colour"]
        look = (pct["number_size"], s["number_font"], pct["number_bar"], colour, s["outline_colour"])
        return rel if look == (1, "Default", 1, "#ffffff", "#000000") else number_texture(name, *look)
    raise ValueError(f"No rule for {rel}")


def to_bytes(rel, content):
    if isinstance(content, str):
        return (HERE / content).read_bytes()
    if isinstance(content, bytes):
        return content
    buffer = io.BytesIO()
    if rel.endswith(".tga"):
        content.save(buffer, "TGA", compression="tga_rle", orientation=-1)
    else:
        content.save(buffer, "PNG")
    return buffer.getvalue()


def build(s):
    """Every game file the mod controls, as bytes (None = the game's original)."""
    rels = [p.relative_to(HERE).as_posix() for p in sorted((HERE / "Data").rglob("*")) if p.is_file()]
    files = {}
    for rel in [*rels, UNCONNECTED]:
        content = mod_file(rel, s)
        files[rel] = None if content is None else to_bytes(rel, content)
    return files


# ---------------------------------------------------------------- install and restore

def is_game(path):
    return (Path(path) / TEX).is_dir()


def find_game():
    # The Workshop folder sits in the same Steam library as the game.
    candidates = [HERE.parents[2] / "common/Scrap Mechanic"] if len(HERE.parents) > 2 else []
    home = Path.home()
    roots = [home / ".steam/steam", home / ".local/share/Steam",
             home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
             home / "snap/steam/common/.local/share/Steam"]
    if sys.platform == "win32":
        import winreg
        roots = [Path("C:/Program Files (x86)/Steam")]
        for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    roots.insert(0, Path(winreg.QueryValueEx(handle, value)[0]))
            except OSError:
                pass
    for steam in roots:
        candidates.append(steam / "steamapps/common/Scrap Mechanic")
        try:
            text = (steam / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for library in re.findall(r'^\s*"path"\s+"(.*)"', text, re.M):
            candidates.append(Path(library.replace("\\\\", "\\")) / "steamapps/common/Scrap Mechanic")
    return next((c for c in candidates if is_game(c)), None)


class Installer:
    """Same rules as install.sh and install.ps1."""

    def __init__(self, game):
        self.game = Path(game)
        if not is_game(self.game):
            raise ValueError(f"This is not a Scrap Mechanic folder:\n{game}")
        self.backup = self.game / "BetterWires_Backup"
        self.custom = self.backup / "custom-hashes.txt"
        self.settings = self.backup / "customizer.json"
        self.ours = set((HERE / "mod-hashes.txt").read_text().split())
        if self.custom.exists():
            self.ours |= set(self.custom.read_text().split())

    def is_ours(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest() in self.ours

    def clear_cache(self, rel):
        # The game keeps converted copies named <name>_<16 hex digits>.<ext>
        for folder in ("Cache/Textures", "Cache/Mesh"):
            for path in (self.game / folder).glob(f"{Path(rel).stem}_{'?' * 16}.*"):
                path.unlink()

    def put(self, source, rel):
        target = self.game / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            target.write_bytes(source)
        else:
            shutil.copyfile(source, target)
        self.clear_cache(rel)

    def restore_file(self, rel):
        """Put the original back, unless the game or the player already replaced our file."""
        target = self.game / rel
        if target.exists() and not self.is_ours(target):
            return False
        saved = self.backup / rel
        self.put(saved if saved.exists() else HERE / "Backup" / rel, rel)
        return True

    def install(self, s):
        files = build(s)
        # Record our custom files first, so they are never mistaken for originals.
        shipped = {hashlib.sha256(p.read_bytes()).hexdigest() for p in (HERE / "Backup").rglob("*") if p.is_file()}
        new = {hashlib.sha256(data).hexdigest() for data in files.values() if data} - self.ours - shipped
        for rel in files:
            target = self.game / rel
            if target.exists() and not self.is_ours(target):
                saved = self.backup / rel
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(target, saved)
        self.backup.mkdir(exist_ok=True)
        if new:
            with self.custom.open("a", encoding="ascii", newline="\n") as handle:
                handle.writelines(f"{h}\n" for h in sorted(new))
            self.ours |= new
        for rel, data in files.items():
            if data is None:
                self.restore_file(rel)
            else:
                self.put(data, rel)
        self.settings.write_text(json.dumps(s, indent=2), encoding="utf-8")
        return sum(data is not None for data in files.values())

    def restore(self):
        base = HERE / "Backup"
        return sum(self.restore_file(p.relative_to(base).as_posix())
                   for p in sorted((base / "Data").rglob("*")) if p.is_file())

    def saved_settings(self):
        """The settings used last time, or None."""
        saved = read_json(self.settings)
        return valid_settings(saved) if saved else None


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def presets_file():
    """The player's own presets, kept outside the mod folder so updates don't delete them."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "BetterWires" / "presets.json"


# ---------------------------------------------------------------- preview

BACKGROUNDS = {"Dark": (38, 39, 43), "Grey": (128, 128, 122), "Light": (214, 205, 190)}

# Colours, sizes and angles below were measured in the game with marker textures.
PINK, BLUE, PURPLE = (238, 42, 123), (17, 93, 209), (122, 49, 194)
GREEN, ORANGE, SKY = (128, 255, 0), (255, 128, 0), (0, 127, 255)
WIRE_WIDTH = 0.125  # compared with the square a dot is drawn on
WIRE_REPEAT = 4.3   # wire widths per copy of the wire texture

# What is in the scene: colour, texture, number.
OBJECTS = {
    **{f"switch {i}": (PINK, "motorpoint", None) for i in (3, 4)},
    "switch 1": (PINK, "motorpoint", "j_01"),
    "switch 2": (PINK, "motorpoint", "j_02"),
    **{name: (BLUE, "motorpoint", None) for name in (
        "top back 1", "top back 2", "top back 3", "top front 1", "top front 2",
        "middle back 1", "middle back 2", "middle back 3", "middle front 1", "middle front 2", "bottom 1", "bottom 2")},
    "controller": (PURPLE, "motorpoint", None),
    "seat": (GREEN, "t_cp_driverseat", None),
    "near engine": (ORANGE, "t_cp_gas", None),
    "far engine": (ORANGE, "t_cp_gas", None),
    "seat bearing": (GREEN, "cw", None),
    "loose bearing": (SKY, "transparent", None),
    "engine bearing": (ORANGE, "cw", None),
    "controller bearing": (PURPLE, "controlled", "j_01"),
}
# Everything from back to front. A pair is a wire from the first object to the second.
SCENE = (
    "loose bearing",
    ("far engine", "engine bearing"), "engine bearing",
    ("controller", "controller bearing"), "controller bearing",
    ("seat", "seat bearing"), "seat bearing",
    "top back 1",
    ("top back 2", "middle back 1"), ("top back 2", "middle back 2"), ("top back 3", "middle back 2"),
    ("top back 3", "middle back 3"), ("top back 3", "middle front 2"), ("middle back 3", "near engine"),
    "far engine", "controller", "top back 3", "middle back 3", "middle back 2", "top back 2", "middle back 1",
    ("switch 4", "bottom 2"), ("top front 2", "middle front 1"), ("middle front 2", "bottom 1"), "bottom 2", "bottom 1",
    ("switch 1", "top front 1"), ("switch 2", "top front 2"), ("seat", "switch 1"), ("seat", "switch 2"),
    "top front 2", "middle front 2", "top front 1", "middle front 1",
    "switch 4", "switch 2", "switch 3", "switch 1", "near engine", "seat",
)
# Positions in each screenshot. Dots: centre, right edge vector, down edge vector.
# Bearings also have the offset of the back rim. "repeat" replaces WIRE_REPEAT for wires
# that point away from the camera, by the object they lead to.
SCENES = {
    "Side view": {
        "image": "scene_side.jpg",
        "repeat": {"engine bearing": 3.5, "controller bearing": 3.7, "near engine": 3.3},
        "dots": {
            "switch 1": ((529.5, 233.0), (87.3, 0.9), (2.2, 87.8)),
            "switch 2": ((627.2, 240.2), (81.7, 0.5), (1.1, 82.4)),
            "switch 3": ((533.4, 349.6), (86.0, -0.4), (2.0, 85.6)),
            "switch 4": ((629.4, 350.0), (80.2, -0.1), (1.1, 80.5)),
            "top back 1": ((714.9, 247.4), (76.6, 0), (0, 77.0)),
            "top back 2": ((789.4, 248.7), (72.5, 0), (0, 73)),
            "top back 3": ((858.0, 249.8), (69, 0), (0, 69.5)),
            "top front 1": ((779.6, 238.8), (82.5, -0.2), (-0.4, 83.2)),
            "top front 2": ((858.8, 245.1), (78.0, -0.6), (-1.2, 78.8)),
            "middle back 1": ((789.4, 348.2), (72.5, 0), (0, 73)),
            "middle back 2": ((858.0, 349.5), (69, 0), (0, 69.5)),
            "middle back 3": ((922.0, 351.0), (66.0, 0.2), (-1.2, 66.0)),
            "middle front 1": ((779.7, 349.9), (81.0, 0.2), (-0.3, 81.5)),
            "middle front 2": ((858.1, 350.2), (76.8, 0.4), (-1.2, 76.8)),
            "bottom 1": ((715.3, 450.4), (76.0, -0.1), (0.2, 76.0)),
            "bottom 2": ((791.7, 445.7), (70.7, 0.4), (-0.5, 70.7)),
            "controller": ((957.6, 83.8), (67.0, -2.0), (-1.8, 68.8)),
            "seat": ((236.4, 660.3), (132.4, -13.0), (8.0, 123.5)),
            "near engine": ((928.3, 742.8), (84.4, 5.4), (-2.2, 85.1)),
            "far engine": ((1164.1, 601.8), (56.3, 4.3), (-2.9, 54.0)),
        },
        "bearings": {
            "seat bearing": ((609.6, 551.8), (88.7, -13.4), (1.8, 103.3), (-12.5, -3.6)),
            "loose bearing": ((894.4, 515.8), (59.6, -9.0), (-1.6, 85.2), (-13.3, -2.9)),
            "engine bearing": ((952.4, 430.0), (55.0, -4.8), (-2.3, 83.3), (-12.8, -1.5)),
            "controller bearing": ((1009.3, 269.3), (50.6, 2.5), (-2.3, 83.6), (-13.9, 0.6)),
        },
    },
    "Front view": {
        "image": "scene_front.jpg",
        "repeat": {"engine bearing": 4.0, "controller bearing": 3.8, "near engine": 3.7,
                   "seat bearing": 4.5, "switch 1": 3.9, "switch 2": 3.9},
        "dots": {
            "switch 1": ((603.8, 330.0), (69.8, 1.0), (0.5, 68.5)),
            "switch 2": ((695.3, 332.5), (67.3, 0.7), (0.5, 67.0)),
            "switch 3": ((604.5, 420.3), (69.7, 0.3), (0.6, 67.4)),
            "switch 4": ((695.7, 420.7), (67, 0.2), (0.4, 66)),
            "top back 1": ((782.9, 335.1), (65, 0.5), (0, 65)),
            "top back 2": ((866.4, 337.0), (63, 0.3), (0, 63)),
            "top back 3": ((945.8, 339.5), (61.6, 0), (0, 61.6)),
            "top front 1": ((800.2, 327.2), (69.2, 0.7), (0.3, 69.6)),
            "top front 2": ((889.3, 330.3), (67.5, 0.2), (0.1, 67.8)),
            "middle back 1": ((866.4, 421.6), (62.8, 0), (0, 62.8)),
            "middle back 2": ((945.8, 422.1), (61.4, 0), (0, 61.4)),
            "middle back 3": ((1021.6, 422.2), (60, 0), (-0.1, 60.3)),
            "middle front 1": ((800.5, 419.9), (69.1, 0.1), (0.3, 68.8)),
            "middle front 2": ((889.4, 420.3), (67.3, 0.1), (0.1, 67.3)),
            "bottom 1": ((783.0, 507.0), (64.7, -0.4), (0.3, 64)),
            "bottom 2": ((866.1, 505.4), (62.6, -0.1), (0.1, 62.8)),
            "controller": ((1059.2, 182.1), (60.1, -1.4), (-0.2, 61.5)),
            "seat": ((366.1, 649.8), (100.4, -7.1), (1.5, 92.5)),
            "near engine": ((883.5, 775.0), (76, -0.9), (0.2, 78.2)),
            "far engine": ((1346.0, 675.3), (55, 0), (0, 55)),
        },
        "bearings": {
            "seat bearing": ((693.1, 591.2), (89.6, -3.6), (0.6, 88.1), (-2.5, -1.5)),
            "loose bearing": ((1010.4, 578.4), (75.2, -3.0), (-0.1, 80.8), (-5.2, -2.0)),
            "engine bearing": ((1081.6, 499.5), (72.6, -1.0), (-0.2, 79.6), (-6.5, -1.0)),
            "controller bearing": ((1150.9, 347.3), (69.8, 1.8), (-0.4, 78.4), (-7.5, 1.2)),
        },
    },
}
VIEWS = (*SCENES, *BACKGROUNDS)


def tinted(texture, colour):
    """The game multiplies white textures by the connection colour."""
    out = ImageChops.multiply(texture.convert("RGB"), Image.new("RGB", texture.size, colour))
    out.putalpha(texture.getchannel("A"))
    return out


def solve(rows):
    """Solve linear equations given as rows of coefficients followed by the value."""
    rows = [list(row) for row in rows]
    n = len(rows)
    for i in range(n):
        pivot = max(range(i, n), key=lambda r: abs(rows[r][i]))
        rows[i], rows[pivot] = rows[pivot], rows[i]
        rows[i] = [v / rows[i][i] for v in rows[i]]
        for r in range(n):
            if r != i and rows[r][i]:
                rows[r] = [a - rows[r][i] * b for a, b in zip(rows[r], rows[i])]
    return [row[-1] for row in rows]


def affine(points, targets):
    """Coefficients for Image.transform mapping three points to three targets."""
    return tuple(v for axis in (0, 1) for v in solve([(x, y, 1, t[axis]) for (x, y), t in zip(points, targets)]))


def perspective(points, targets):
    """The same for four points."""
    rows = []
    for (x, y), (u, v) in zip(points, targets):
        rows += [(x, y, 1, 0, 0, 0, -u * x, -u * y, u), (0, 0, 0, x, y, 1, -v * x, -v * y, v)]
    return solve(rows)


class Preview:
    def __init__(self, s, view, original=False, highlight=None):
        self.s, self.view, self.original, self.highlight = s, view, original, highlight

    def texture(self, rel):
        content = None if self.original else mod_file(rel, self.s)
        if content is None:
            return load("Backup/" + rel)
        return load(content) if isinstance(content, str) else content

    def mesh(self):
        content = "Backup/" + MESH if self.original else mod_file(MESH, self.s)
        return Mesh(content if isinstance(content, bytes) else (HERE / content).read_bytes())

    drawn = {}  # finished pieces, so that moving one slider only redraws what it changes

    def layer(self, key, source, points, scale, paint):
        """Paint on a larger transparent patch covering the points, then shrink it into place.

        The result is reused while the key and the source image stay the same.
        """
        key = (id(source), key)
        if key in self.drawn:
            _source, small, corner = self.drawn[key]
            self.image.paste(small, corner, small)
            return
        xs, ys = zip(*points)
        left, top = math.floor(min(xs)) - 1, math.floor(min(ys)) - 1
        width, height = math.ceil(max(xs)) - left + 2, math.ceil(max(ys)) - top + 2
        patch = paint((width * scale, height * scale), lambda p: ((p[0] - left) * scale, (p[1] - top) * scale))
        small = patch.resize((width, height), Image.BOX)
        self.image.paste(small, (left, top), small)
        if len(self.drawn) > 600:
            self.drawn.clear()
        self.drawn[key] = (source, small, (left, top))  # keeping the source keeps its id unique

    def sprite(self, texture, centre, right, down, colour=(255, 255, 255)):
        """Draw a square texture with the given edge vectors."""
        side = max(8, round(max(math.hypot(*right), math.hypot(*down)) * 2))
        corners = [(centre[0] + right[0] * u + down[0] * v, centre[1] + right[1] * u + down[1] * v)
                   for u, v in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))]

        def paint(size, at):
            image = tinted(texture, colour).resize((side, side), Image.LANCZOS)
            return image.transform(size, Image.AFFINE, affine(
                [at(p) for p in corners[:3]], [(0, 0), (side, 0), (side, side)]), Image.BILINEAR)

        self.layer((*corners, colour), texture, corners, 2, paint)

    def dot(self, centre, right, down, colour, texture, number, lit=False):
        if lit:  # the dot under the crosshair is brighter and larger
            colour = tuple(min(255, c + 55) for c in colour)
            right, down = [[v * 1.21 for v in edge] for edge in (right, down)]
        self.sprite(self.texture(f"{TEX}{texture}.png"), centre, right, down, colour)
        if number:
            self.sprite(self.texture(f"{TEX}{number}.png"), centre, right, down)

    def wire(self, start, end, start_scale, end_scale, colour, repeat=WIRE_REPEAT):
        length = math.dist(start, end)
        half = [scale * WIRE_WIDTH / 2 for scale in (start_scale, end_scale)]
        width = half[0] + half[1]
        across = (-(end[1] - start[1]) / length, (end[0] - start[0]) / length)
        corners = [(p[0] + across[0] * h, p[1] + across[1] * h)
                   for p, h in ((start, -half[0]), (end, -half[1]), (end, half[1]), (start, half[0]))]
        texture = self.texture(TEX + "connection.tga")

        def paint(size, at):
            tall, long = max(2, round(width * 3)), round(length * 3)
            tile = texture.convert("RGB").resize((max(8, round(width * repeat * 3)), tall), Image.LANCZOS)
            strip = Image.new("RGB", (long, tall))
            for x in range(0, long, tile.width):
                strip.paste(tile, (x, 0))
            strip.putalpha(255)
            return tinted(strip, colour).transform(size, Image.PERSPECTIVE, perspective(
                [at(p) for p in corners], [(0, 0), (long, 0), (long, tall), (0, tall)]), Image.BILINEAR)

        self.layer((*corners, colour, repeat), texture, corners, 3, paint)

    def bearing(self, centre, right, down, back, colour, texture, number):
        """Edge vectors cover the whole texture; back is where the rear rim sits."""
        mesh = self.mesh()
        rel = UNCONNECTED if texture == "transparent" else f"{TEX}{texture}.tga"
        image = self.texture(rel)

        def project(vertex):
            u, v, behind = vertex[0] * 0.957, -vertex[1] * 0.957, (-0.381 - vertex[2]) / 0.225
            return (centre[0] + right[0] * u + down[0] * v + back[0] * behind,
                    centre[1] + right[1] * u + down[1] * v + back[1] * behind)

        faces = []
        for i in range(0, len(mesh.indices), 3):
            corners = [mesh.vertices[k] for k in mesh.indices[i:i + 3]]
            nx, ny, nz = (sum(v[k] for v in corners) for k in (3, 4, 5))
            outward = (right[0] * nx - down[0] * ny) * back[0] + (right[1] * nx - down[1] * ny) * back[1]
            if nz > 1.5 or (abs(nz) < 1 and outward > 0):
                faces.append((nz > 1.5, corners))
        faces.sort(key=lambda face: face[0])

        def paint(size, at):
            patch = Image.new("RGBA", size, (*colour, 0))
            for _front, corners in faces:
                points = [at(project(v)) for v in corners]
                xs, ys = zip(*points)
                left, top = math.floor(min(xs)), math.floor(min(ys))
                area = (math.ceil(max(xs)) - left + 1, math.ceil(max(ys)) - top + 1)
                local = [(x - left, y - top) for x, y in points]
                (x0, y0), (x1, y1), (x2, y2) = local
                if abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)) < 0.5:
                    continue
                skin = image.transform(area, Image.AFFINE, affine(
                    local, [(v[6] * image.width, v[7] * image.height) for v in corners]), Image.BILINEAR)
                piece = Image.alpha_composite(Image.new("RGBA", area, (*colour, 255)), skin)
                mask = Image.new("L", area, 0)
                ImageDraw.Draw(mask).polygon(local, fill=255, outline=255)
                patch.paste(piece, (left, top), mask)
            return patch

        self.layer((mesh.data, centre, colour), image, [project(v) for v in mesh.vertices], 3, paint)
        if number:
            # Numbers face the camera and sit at the middle of the marker's depth.
            side = math.hypot(*down) * 0.945
            middle = (centre[0] + back[0] / 2, centre[1] + back[1] / 2)
            self.sprite(self.texture(f"{TEX}{number}.png"), middle, (side, 0), (0, side))

    def render(self):
        if self.view in SCENES:
            self.render_scene(SCENES[self.view])
        else:
            self.image = Image.new("RGB", (760, 625), BACKGROUNDS[self.view])
            self.render_closeup()
        return self.image

    def render_scene(self, scene):
        self.image = load(scene["image"]).convert("RGB")
        dots, bearings = scene["dots"], scene["bearings"]

        def end(name):
            """Centre, and the size of a standard dot at this distance."""
            if name in bearings:
                return bearings[name][0], bearings[name][2][1] * 0.78
            # A dot is drawn 0.75 blocks wide, the seat icon 1 block.
            return dots[name][0], dots[name][2][1] * (0.75 if name == "seat" else 1)

        for item in SCENE:
            if item in bearings:
                self.bearing(*bearings[item], *OBJECTS[item])
            elif item in dots:
                self.dot(*dots[item], *OBJECTS[item], lit=item == self.highlight)
            else:
                (start, start_scale), (finish, finish_scale) = map(end, item)
                self.wire(start, finish, start_scale, finish_scale, OBJECTS[item[0]][0],
                          scene["repeat"].get(item[1], WIRE_REPEAT))

    def render_closeup(self):
        side = 105
        rows = ((75, "j_01", PINK), (180, "j_02", GREEN), (285, "j_10", PINK))
        for y, _number, colour in rows:
            self.wire((80, y), (300, y), side, side, colour)
        self.wire((300, 75), (300, 180), side, side, BLUE)
        self.wire((300, 285), (300, 180), side, side, BLUE)
        for y, number, _colour in rows:
            self.dot((80, y), (side, 0), (0, side), PINK, "motorpoint", number)
            self.dot((300, y), (side, 0), (0, side), BLUE, "motorpoint", None)
        colours = (GREEN, (255, 202, 26), ORANGE, (0, 172, 252), (217, 98, 216), (203, 10, 0))
        for i, (icon, colour) in enumerate(zip(ICONS, colours)):
            size = side * 4 / 3 if icon == "driverseat" else side  # the game draws the seat icon larger
            self.dot((450 + i % 3 * 120, 115 + i // 3 * 135), (size, 0), (0, size), colour, "t_cp_" + icon, None)

        for i in range(10):
            self.dot((47 + i * 74, 578), (side, 0), (0, side), PINK, "motorpoint", f"j_{i + 1:02}")

        draw = ImageDraw.Draw(self.image)
        for x, colour, texture, number in ((115, PURPLE, "controlled", "j_01"), (290, PURPLE, "controlled_ccw", "j_02"),
                                           (465, GREEN, "cw", None), (640, SKY, "transparent", None)):
            # The metal bearing behind the marker, for scale.
            for shift, radius, fill in ((-50, 0.5, (105, 82, 38)), (-17, 0.5, (190, 148, 62)), (-17, 0.36, (112, 120, 130))):
                draw.ellipse((x + shift - radius * 102, 470 - radius * 125, x + shift + radius * 102, 470 + radius * 125), fill=fill)
            self.bearing((x, 470), (98, 0), (0, 120), (-17, 0), colour, texture, number)


# ---------------------------------------------------------------- window

BG, PANEL, TEXT, MUTED, ACCENT = "#1f2126", "#292c33", "#eceef2", "#a4a9b4", "#f5a623"
GOOD, BAD = "#23834a", "#b3352f"


@lru_cache(maxsize=None)
def hue_ring(size, outer, inner):
    centre = (size - 1) / 2
    hues = Image.new("L", (size, size))
    hues.putdata([round(math.atan2(centre - y, x - centre) / math.tau * 256) % 256
                  for y in range(size) for x in range(size)])
    full = Image.new("L", (size, size), 255)
    ring = Image.merge("HSV", (hues, full, full)).convert("RGB")
    ring.putalpha(ImageChops.subtract(disc(size, outer), disc(size, inner)))
    return ring


class ColourPicker(tk.Toplevel):
    """A ring for the hue around a square for the shade. Changes show in the preview at once."""

    SIZE, OUTER, INNER, HALF = 280, 134, 106, 70  # HALF: half the side of the square

    def __init__(self, app, var, title):
        super().__init__(app, bg=PANEL, padx=16, pady=16)
        self.withdraw()
        self.title(title)
        self.transient(app)
        self.resizable(False, False)
        self.var, self.before, self.part = var, var.get(), None
        self.hue = 0.0
        self.code = tk.StringVar(self)

        self.canvas = tk.Canvas(self, width=self.SIZE, height=self.SIZE, bg=PANEL, highlightthickness=0, cursor="crosshair")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)

        row = tk.Frame(self, bg=PANEL)
        row.pack(fill="x", pady=(12, 8))
        old = tk.Label(row, bg=self.before, width=6)  # click the old colour to go back to it
        old.pack(side="left", fill="y")
        old.bind("<Button-1>", lambda _event: self.use(self.before))
        self.new = tk.Label(row, width=6)
        self.new.pack(side="left", fill="y")
        entry = ttk.Entry(row, textvariable=self.code, width=9, justify="center")
        entry.pack(side="right", ipady=3)
        self.code.trace_add("write", self.typed)

        row = tk.Frame(self, bg=PANEL)
        row.pack(fill="x", pady=(0, 14))
        for i, colour in enumerate((*NUMBER_COLOURS, "#000000")):
            row.columnconfigure(i, weight=1, uniform="colour")
            chip = tk.Label(row, bg=colour, height=1, cursor="hand2")
            chip.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 3, 0))
            chip.bind("<Button-1>", lambda _event, c=colour: self.use(c))

        row = tk.Frame(self, bg=PANEL)
        row.pack(fill="x")
        ttk.Button(row, text="OK", style="Accent.TButton", command=self.destroy).pack(side="right")
        ttk.Button(row, text="Cancel", command=self.cancel).pack(side="right", padx=10)
        self.bind("<Return>", lambda _event: self.destroy())
        self.bind("<Escape>", lambda _event: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        self.use(self.before)
        # Open over the sliders, so that the preview stays visible.
        self.update_idletasks()
        x = app.winfo_rootx() + 60
        y = min(app.winfo_rooty() + 40, self.winfo_screenheight() - self.winfo_reqheight() - 60)
        self.geometry(f"+{x}+{max(0, y)}")
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        self.focus_set()

    def cancel(self):
        self.var.set(self.before)
        self.destroy()

    def use(self, colour):
        """Take over a "#rrggbb" colour."""
        hue, self.saturation, self.value = colorsys.rgb_to_hsv(*(v / 255 for v in ImageColor.getrgb(colour)))
        if self.saturation and self.value:
            self.hue = hue  # greys have no hue, so keep the ring where it was
        self.show(colour)

    def typed(self, *_):
        text = self.code.get().strip().lower().lstrip("#")
        if re.fullmatch("[0-9a-f]{6}", text) and f"#{text}" != self.var.get():
            self.use(f"#{text}")

    def press(self, event):
        x, y = event.x - self.SIZE / 2, event.y - self.SIZE / 2
        self.part = None
        if self.INNER - 4 <= math.hypot(x, y) <= self.OUTER + 4:
            self.part = "ring"
        elif max(abs(x), abs(y)) <= self.HALF + 6:
            self.part = "square"
        self.drag(event)

    def drag(self, event):
        x, y = event.x - self.SIZE / 2, event.y - self.SIZE / 2
        if self.part == "ring":
            self.hue = math.atan2(-y, x) / math.tau % 1
        elif self.part == "square":
            self.saturation = max(0, min(1, x / self.HALF / 2 + 0.5))
            self.value = max(0, min(1, 0.5 - y / self.HALF / 2))
        else:
            return
        self.show("#%02x%02x%02x" % tuple(round(v * 255) for v in
                                          colorsys.hsv_to_rgb(self.hue, self.saturation, self.value)))

    def show(self, colour):
        if self.var.get() != colour:
            self.var.set(colour)
        if self.code.get().strip().lower() != colour:
            self.code.set(colour)
        self.new.configure(bg=colour)

        image = Image.new("RGB", (self.SIZE, self.SIZE), PANEL)
        ring = hue_ring(self.SIZE, self.OUTER, self.INNER)
        image.paste(ring, (0, 0), ring)
        middle, side = self.SIZE / 2, self.HALF * 2
        down = Image.linear_gradient("L").resize((side, side))
        square = Image.merge("HSV", (Image.new("L", (side, side), round(self.hue * 255)),
                                     down.transpose(Image.ROTATE_90), ImageChops.invert(down))).convert("RGB")
        image.paste(square, (round(middle) - self.HALF,) * 2)

        angle, radius = self.hue * math.tau, (self.OUTER + self.INNER) / 2
        pure = tuple(round(v * 255) for v in colorsys.hsv_to_rgb(self.hue, 1, 1))
        for x, y, size, fill in (
                (math.cos(angle) * radius, -math.sin(angle) * radius, 13, pure),
                ((self.saturation - 0.5) * side, (0.5 - self.value) * side, 9, ImageColor.getrgb(colour))):
            corner = (round(middle + x) - 16, round(middle + y) - 16)
            for ring_colour, r in (((0, 0, 0), size + 1.5), ((255, 255, 255), size), (fill, size - 3)):
                image.paste(ring_colour, corner, disc(32, r))
        self.photo = ImageTk.PhotoImage(image, master=self)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Better Wires customizer")
        self.configure(bg=BG)
        self.minsize(900, 600)
        self.pending = None
        self.values = {k: (tk.BooleanVar if type(v) is bool else tk.StringVar if type(v) is str else tk.IntVar)(self, v)
                       for k, v in DEFAULTS.items()}
        self.view = tk.StringVar(self, VIEWS[0])
        self.highlight = None
        self.original = tk.BooleanVar(self, False)
        self.game = tk.StringVar(self)
        self.status = tk.StringVar(self, "Close the game before installing.")
        self.installed = None  # the settings installed since the window opened
        self.preset = tk.StringVar(self)
        self.own_presets = {str(name): valid_settings(data) for name, data in read_json(presets_file()).items()
                            if name not in PRESETS}

        self.style_widgets()
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self.build_controls()
        self.build_preview()
        self.build_footer()

        found = find_game()
        if found:
            self.use_game(found)
        for var in (*self.values.values(), self.view, self.original):
            var.trace_add("write", self.schedule)
        self.refresh()

    def style_widgets(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=PANEL, foreground=TEXT, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL,
                        troughcolor="#3a3e48", focuscolor=ACCENT)
        style.configure("Main.TFrame", background=BG)
        style.configure("Main.TLabel", background=BG)
        style.configure("Head.TLabel", foreground=ACCENT, font=("TkDefaultFont", 11, "bold"))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED)
        for name in ("TCheckbutton", "TRadiobutton", "Main.TCheckbutton", "Main.TRadiobutton"):
            back = BG if name.startswith("Main") else PANEL
            style.configure(name, background=back, indicatorbackground="#3a3e48", indicatorforeground=BG)
            style.map(name, background=[("active", back)], indicatorbackground=[("selected", ACCENT)])
        style.configure("TButton", background="#3a3e48", padding=(10, 5))
        style.configure("Small.TButton", padding=(6, 1))
        style.configure("Step.TButton", padding=(2, 1), anchor="center")
        style.configure("Accent.TButton", background=ACCENT, foreground="#1b1b1b", font=("TkDefaultFont", 10, "bold"))
        style.map("Accent.TButton", background=[("active", "#ffbd4a")])
        style.configure("Done.TButton", background=GOOD, foreground="#ffffff", font=("TkDefaultFont", 10, "bold"))
        style.map("Done.TButton", background=[("active", "#2c9d5a")])
        style.configure("Horizontal.TScale", background=ACCENT, gripcount=0, sliderlength=16, bordercolor="#3a3e48")
        style.map("Horizontal.TScale", background=[("active", "#ffbd4a")])
        style.configure("TEntry", fieldbackground="#3a3e48", insertcolor=TEXT)
        style.configure("TCombobox", fieldbackground="#3a3e48", background="#3a3e48", arrowcolor=TEXT, padding=4)
        style.map("TCombobox", fieldbackground=[("readonly", "#3a3e48")], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", "#3a3e48")], selectforeground=[("readonly", TEXT)],
                  background=[("active", "#4a4f5b")], bordercolor=[("focus", ACCENT)])
        style.map("TButton", foreground=[("disabled", "#737885")], background=[("disabled", PANEL), ("active", "#4a4f5b")])
        for option, colour in (("background", "#3a3e48"), ("foreground", TEXT),
                               ("selectBackground", ACCENT), ("selectForeground", "#1b1b1b")):
            self.option_add(f"*TCombobox*Listbox.{option}", colour)

    def build_controls(self):
        panel = ttk.Frame(self, padding=16)
        panel.grid(row=0, column=0, rowspan=2, sticky="ns")
        panel.columnconfigure(1, weight=1)
        self.panel, self.row = panel, 0
        self.swatches = {}

        self.heading("Preset")
        self.preset_box = self.menu(self.preset, ())
        self.preset_box.bind("<<ComboboxSelected>>", lambda _event: self.apply(self.presets()[self.preset.get()]), add="+")
        buttons = ttk.Frame(panel)
        buttons.grid(row=self.row, column=0, columnspan=4, sticky="ew", pady=(4, 0))
        ttk.Button(buttons, text="Save as...", style="Small.TButton", command=self.save_preset).pack(side="left")
        self.delete_button = ttk.Button(buttons, text="Delete", style="Small.TButton", command=self.delete_preset)
        self.delete_button.pack(side="left", padx=8)
        self.row += 1

        self.heading("Bearings")
        self.slider("Size", "bearing_size")
        self.slider("Depth", "bearing_depth")
        self.slider("Black bar", "bearing_bar")
        self.check("Colourblind arrows (orange and blue)", "colourblind")
        self.check("Black bar on unconnected bearings", "unconnected")

        self.heading("Dots")
        self.slider("Dot size", "dot_percent")
        self.slider("Icon size", "icon_size")
        self.slider("Black bar", "dot_bar")

        self.heading("Numbers")
        self.slider("Size", "number_size")
        self.slider("Outline", "number_bar")
        self.swatch(panel, "outline_colour", "Outline colour").grid(
            row=self.row - 1, column=3, sticky="nsew", padx=(8, 0), pady=3)
        self.menu(self.values["number_font"], NUMBER_FONTS, "Font")
        self.colours()
        self.check("Different colour for each number", "number_colours")

        self.heading("Wires")
        self.slider("Black bar", "wire_bar")
        self.menu(self.values["wire_style"], WIRE_STYLES, "Arrows")

        ttk.Button(panel, text="Reset all", command=lambda: self.apply(DEFAULTS)).grid(
            row=self.row, column=0, columnspan=4, sticky="ew", pady=(18, 0))

    def heading(self, text):
        ttk.Label(self.panel, text=text, style="Head.TLabel").grid(
            row=self.row, column=0, columnspan=4, sticky="w", pady=(0 if self.row == 0 else 14, 4))
        self.row += 1

    def swatch(self, parent, key, title, text=""):
        """A button that shows a colour and changes it."""
        var = self.values[key]
        button = tk.Button(parent, text=text, width=2, padx=0, pady=0, relief="flat", bd=0, highlightthickness=2,
                           highlightbackground="#737885", highlightcolor=ACCENT)
        button.configure(command=lambda: ColourPicker(self, var, title))

        def show(*_):
            red, green, blue = ImageColor.getrgb(var.get())
            ink = "#000000" if red * 0.3 + green * 0.59 + blue * 0.11 > 110 else "#ffffff"
            button.configure(bg=var.get(), activebackground=var.get(), fg=ink, activeforeground=ink)
        var.trace_add("write", show)
        show()
        self.swatches[key] = button
        return button

    def colours(self):
        """One colour for all numbers, or ten when each number has its own."""
        ttk.Label(self.panel, text="Colour").grid(row=self.row, column=0, sticky="w")
        same, each = ttk.Frame(self.panel), ttk.Frame(self.panel)
        self.swatch(same, "number_colour", "Number colour").pack(fill="x")
        for i in range(1, 11):
            each.columnconfigure(i, weight=1, uniform="number")
            self.swatch(each, f"number_{i}_colour", f"Colour of number {i}", str(i)).grid(
                row=0, column=i, sticky="ew", padx=(0 if i == 1 else 3, 0))
        for frame in (same, each):
            frame.grid(row=self.row, column=1, columnspan=3, sticky="ew", pady=3)

        def show(*_):
            shown, hidden = (each, same) if self.values["number_colours"].get() else (same, each)
            hidden.grid_remove()
            shown.grid()
        self.values["number_colours"].trace_add("write", show)
        show()
        self.row += 1

    def menu(self, variable, choices, text=None):
        column = 1 if text else 0
        if text:
            ttk.Label(self.panel, text=text).grid(row=self.row, column=0, sticky="w")
        frame = ttk.Frame(self.panel)
        frame.grid(row=self.row, column=column, columnspan=4 - column, sticky="ew", pady=3)
        box = ttk.Combobox(frame, textvariable=variable, values=choices, state="readonly", height=20)
        box.pack(side="left", fill="x", expand=True)

        def step(direction):
            """Move to the next or previous choice, going round at the ends."""
            names = box["values"]
            if variable.get() in names:
                index = names.index(variable.get()) + direction
            else:  # "Custom" is not in the list
                index = 0 if direction > 0 else -1
            variable.set(names[index % len(names)])
            box.event_generate("<<ComboboxSelected>>")
            box.focus_set()
            return "break"  # otherwise the Down key would open the list

        for key, text, direction in (("<Up>", "\u25b2", -1), ("<Down>", "\u25bc", 1)):
            box.bind(key, lambda _event, d=direction: step(d))
            ttk.Button(frame, text=text, width=2, style="Step.TButton", takefocus=False,
                       command=lambda d=direction: step(d)).pack(side="left", fill="y", padx=(4, 0))
        box.bind("<<ComboboxSelected>>", lambda _event: box.selection_clear(), add="+")
        # Scrolling over the panel should not change the choice by accident.
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            box.bind(event, lambda _event: "break")
        self.row += 1
        return box

    def slider(self, text, key):
        var = self.values[key]
        low, high = RANGES[key]
        ttk.Label(self.panel, text=text).grid(row=self.row, column=0, sticky="w", padx=(0, 10), pady=3)
        scale = ttk.Scale(self.panel, from_=low, to=high, length=190, value=var.get())

        def moved(value):
            # Dragging snaps to 5% and to the normal value, but keep exact values set by a preset.
            value = float(value)
            if abs(value - var.get()) >= 2.5:
                normal = DEFAULTS[key]
                var.set(normal if abs(value - normal) < 2.5 else round(value / 5) * 5)
        scale.configure(command=moved)
        scale.grid(row=self.row, column=1, sticky="ew")
        label = ttk.Label(self.panel, width=5, anchor="e")
        label.grid(row=self.row, column=2)

        def show(*_):
            label.configure(text=f"{var.get()}%")
            scale.set(var.get()) if abs(float(scale.get()) - var.get()) > 2.5 else None
        var.trace_add("write", show)
        show()
        self.row += 1

    def check(self, text, key):
        ttk.Checkbutton(self.panel, text=text, variable=self.values[key]).grid(
            row=self.row, column=0, columnspan=4, sticky="w", pady=3)
        self.row += 1

    def build_preview(self):
        area = ttk.Frame(self, style="Main.TFrame", padding=(16, 16, 16, 0))
        area.grid(row=0, column=1, sticky="nsew")
        area.rowconfigure(1, weight=1)
        area.columnconfigure(0, weight=1)
        bar = ttk.Frame(area, style="Main.TFrame")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(bar, text="Preview", style="Main.TLabel").pack(side="left", padx=(0, 10))
        for name in VIEWS:
            ttk.Radiobutton(bar, text=name, value=name, variable=self.view,
                            style="Main.TRadiobutton").pack(side="left", padx=(0, 10))
        ttk.Checkbutton(bar, text="Show original game", variable=self.original,
                        style="Main.TCheckbutton").pack(side="right")
        self.canvas = tk.Canvas(area, width=940, height=661, bg=BG, highlightthickness=0)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", self.schedule)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Leave>", self.hover)

    def build_footer(self):
        foot = ttk.Frame(self, style="Main.TFrame", padding=16)
        foot.grid(row=1, column=1, sticky="ew")
        foot.columnconfigure(1, weight=1)
        ttk.Label(foot, text="Game folder", style="Main.TLabel").grid(row=0, column=0, padx=(0, 10))
        ttk.Entry(foot, textvariable=self.game).grid(row=0, column=1, sticky="ew")
        ttk.Button(foot, text="Browse...", command=self.browse).grid(row=0, column=2, padx=(10, 0))
        self.banner = tk.Label(foot, textvariable=self.status, anchor="w", padx=0, pady=6, bg=BG, fg=MUTED)
        self.banner.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        actions = ttk.Frame(foot, style="Main.TFrame")
        actions.grid(row=1, column=2, sticky="e", pady=(12, 0))
        ttk.Button(actions, text="Restore originals", command=self.restore).pack(side="left", padx=10)
        self.install_button = ttk.Button(actions, text="Install", width=12, style="Accent.TButton", command=self.install)
        self.install_button.pack(side="left")

    # -- actions

    def tell(self, text, colour=None):
        """Show a message; important ones get a coloured background."""
        self.status.set(text)
        self.banner.configure(bg=BG, fg=MUTED, padx=0, font="TkDefaultFont")
        if colour:
            # A short pause makes it blink, so that a second install is noticed too.
            self.banner.after(120, lambda: self.status.get() == text and self.banner.configure(
                bg=colour, fg="#ffffff", padx=12, font=("TkDefaultFont", 11, "bold")))

    def show_installed(self, settings):
        self.installed = settings
        if settings:
            self.install_button.configure(text="\u2713 Installed", style="Done.TButton")
        else:
            self.install_button.configure(text="Install", style="Accent.TButton")

    def settings(self):
        return {k: var.get() for k, var in self.values.items()}

    def apply(self, settings):
        for key, value in settings.items():
            self.values[key].set(value)

    def presets(self):
        return {**PRESETS, **self.own_presets}

    def show_preset(self):
        """Name the preset that matches the current settings."""
        current = self.settings()
        # Prefer the one already selected, in case two presets are the same.
        names = sorted(self.presets(), key=lambda name: name != self.preset.get())
        name = next((n for n in names if self.presets()[n] == current), "Custom")
        self.preset.set(name)
        self.preset_box.configure(values=[*PRESETS, *sorted(self.own_presets, key=str.lower)])
        self.delete_button.state(["!disabled" if name in self.own_presets else "disabled"])

    def write_presets(self, presets):
        path = presets_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(presets, indent=2), encoding="utf-8")
        except OSError as error:
            messagebox.showerror("Better Wires", f"The preset could not be saved.\n\n{error}", parent=self)
            return False
        self.own_presets = presets
        return True

    def save_preset(self):
        name = (simpledialog.askstring("Save preset", "Preset name:", parent=self) or "").strip()
        if not name:
            return
        if name in PRESETS or name == "Custom":
            messagebox.showerror("Better Wires", f'"{name}" is a built-in name. Choose another one.', parent=self)
            return
        if name in self.own_presets and not messagebox.askyesno(
                "Better Wires", f'Replace your preset "{name}"?', parent=self):
            return
        if self.write_presets({**self.own_presets, name: self.settings()}):
            self.preset.set(name)
            self.show_preset()
            self.tell(f'Preset "{name}" saved.')

    def delete_preset(self):
        name = self.preset.get()
        if name in self.own_presets and messagebox.askyesno("Better Wires", f'Delete your preset "{name}"?', parent=self):
            if self.write_presets({n: v for n, v in self.own_presets.items() if n != name}):
                self.show_preset()
                self.tell(f'Preset "{name}" deleted.')

    def use_game(self, folder):
        self.game.set(str(folder))
        try:
            saved = Installer(folder).saved_settings()
            if saved:
                self.apply(saved)
        except (OSError, ValueError) as error:
            self.tell(str(error).replace("\n", " "), BAD)

    def browse(self):
        folder = filedialog.askdirectory(parent=self, title="Choose the Scrap Mechanic folder")
        if folder:
            self.use_game(folder)

    def schedule(self, *_):
        if self.pending is None:
            self.pending = self.after(15, self.refresh)

    def hover(self, event):
        """Highlight the dot under the mouse, like the Connect Tool does."""
        found = None
        if self.view.get() in SCENES and event.type == tk.EventType.Motion:
            x = (event.x - self.canvas.winfo_width() / 2) / self.factor + 640
            y = (event.y - self.canvas.winfo_height() / 2) / self.factor + 450
            near = {name: math.dist((x, y), dot[0]) / dot[2][1] for name, dot in SCENES[self.view.get()]["dots"].items()}
            closest = min(near, key=near.get)
            found = closest if near[closest] < 0.35 else None
        if found != self.highlight:
            self.highlight = found
            self.schedule()

    def refresh(self):
        self.pending = None
        self.show_preset()
        if self.installed and self.installed != self.settings():
            self.show_installed(None)
            self.tell("These changes are not in the game yet. Press Install to add them.")
        image = Preview(self.settings(), self.view.get(), self.original.get(), self.highlight).render()
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.factor = 1
        if width > 50 and height > 50:
            factor = self.factor = min(width / image.width, height / image.height)
            if abs(factor - 1) > 0.01:
                image = image.resize((round(image.width * factor), round(image.height * factor)), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(image, master=self)
        self.canvas.delete("all")
        self.canvas.create_image(max(width, 50) // 2, max(height, 50) // 2, image=self.photo)

    def run(self, action):
        try:
            action(Installer(self.game.get()))
        except (OSError, ValueError) as error:
            self.show_installed(None)
            self.tell("Not finished, because of an error.", BAD)
            messagebox.showerror("Better Wires", str(error), parent=self)
            return False
        return True

    def install(self):
        settings = self.settings()
        if self.run(lambda i: i.install(settings)):
            self.show_installed(settings)
            self.tell("\u2713  Installed! Start the game to see it. Your original files are saved.", GOOD)

    def restore(self):
        if self.run(lambda i: i.restore()):
            self.show_installed(None)
            self.tell("\u2713  Restored! The game has its original files again.", GOOD)


def self_test():
    """Used by the GitHub build: try every preset, a pretend game folder and the window."""
    with tempfile.TemporaryDirectory() as folder:
        game = Path(folder)
        shutil.copytree(HERE / "Backup/Data", game / "Data")

        def files():
            return {p.relative_to(game).as_posix(): p.read_bytes() for p in (game / "Data").rglob("*") if p.is_file()}
        before = files()
        for settings in (*PRESETS.values(), *({**DEFAULTS, "number_font": font} for font in NUMBER_FONTS)):
            Installer(game).install(settings)
            after = files()
            if any(after[rel] != data for rel, data in build(settings).items() if data is not None):
                raise RuntimeError("The installed files are wrong")
        Installer(game).restore()
        if files() != before:
            raise RuntimeError("The original files were not restored")
    app = App()
    for view in VIEWS:
        app.view.set(view)
        app.update()
        app.refresh()
    ColourPicker(app, app.values["number_colour"], "Test").destroy()
    app.destroy()


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            self_test()
        except Exception:
            # The Windows program has no console, so leave the reason in a file.
            Path("self-test-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
    else:
        App().mainloop()
