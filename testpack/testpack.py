#!/usr/bin/env python3
"""Test textures that show how the game draws dots, numbers, bearings and wires.

testpack.py install [game folder]   save the current game files, then put the test files in
testpack.py restore                 put exactly the same files back
testpack.py make                    draw the textures in files/ again (replaces your edits there)

Restore before using the customizer or the installers, or they will save the test textures as originals.
"""
import hashlib, json, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
MESH = "Data/Mesh/bearing_connect.mesh"
FILES, SAVED, MANIFEST = HERE / "files", HERE / "saved", HERE / "saved.json"
CT = "Data/Textures/ConnectTool/"
K, W = (0, 0, 0, 255), (255, 255, 255, 255)
RGB = [(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255)]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def text(d, xy, s, size, fill):
    d.text(xy, s, font=ImageFont.load_default(size), fill=fill, anchor="mm")


def point(label):
    """256x256, opaque to the very edge, so the whole quad is visible."""
    im = Image.new("RGBA", (256, 256), W); d = ImageDraw.Draw(im)
    for i in range(16):                                   # checkered frame = quad border
        for x, y in ((i, 0), (i, 15), (0, i), (15, i)):
            d.rectangle((x * 16, y * 16, x * 16 + 15, y * 16 + 15), fill=K if (x + y) % 2 else W)
    d.polygon([(128, 20), (112, 44), (144, 44)], fill=K)  # up
    d.rectangle((216, 120, 236, 136), fill=K)             # right
    for i, c in enumerate(RGB):
        d.rectangle((24 + i * 16, 200, 39 + i * 16, 231), fill=c)
    for i, g in enumerate((64, 128, 192)):
        d.rectangle((184 + i * 16, 200, 199 + i * 16, 231), fill=(g, g, g, 255))
    for i, a in enumerate((0, 128)):                      # how transparency is handled
        d.rectangle((24 + i * 20, 24, 43 + i * 20, 43), fill=(255, 255, 255, a))
    text(d, (128, 215), label, 26, K)
    return im


def number(n):
    im = Image.new("RGBA", (128, 128), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for x, y, sx, sy in ((24, 24, 1, 1), (103, 24, -1, 1), (24, 103, 1, -1), (103, 103, -1, -1)):
        d.line((x, y, x + 16 * sx, y), fill=(255, 0, 255, 255), width=3)
        d.line((x, y, x, y + 16 * sy), fill=(255, 0, 255, 255), width=3)
    d.rectangle((42, 44, 86, 84), fill=W)
    text(d, (64, 64), str(n), 36, K)
    return im


def bearing(label):
    im = Image.new("RGBA", (128, 128), W); d = ImageDraw.Draw(im)
    for y in range(8):
        for x in range(8):
            if (x + y) % 2:
                d.rectangle((x * 16, y * 16, x * 16 + 15, y * 16 + 15), fill=K)
    d.rectangle((56, 6, 71, 21), fill=RGB[0])             # top red, right green, bottom blue
    d.rectangle((106, 56, 121, 71), fill=RGB[1])
    d.rectangle((56, 106, 71, 121), fill=RGB[2])
    d.rectangle((44, 44, 83, 83), fill=W)
    text(d, (64, 64), label, 34, K)
    d.rectangle((24, 88, 39, 103), fill=(255, 255, 255, 0))
    d.rectangle((88, 88, 103, 103), fill=(255, 255, 255, 128))
    for x in range(20):                                   # the side of the marker
        for y in range(16):
            im.putpixel((x, y), K if (x // 4 + y // 2) % 2 else W)
    return im


def wire(label, mode, width):
    im = Image.new("RGBA", (width, 32), W); d = ImageDraw.Draw(im)
    for i in range(width // 32):
        alpha = 127 if mode == "RGB" else (0, 127, 255, 127)[i % 4]
        d.rectangle((i * 32, 0, i * 32 + 31, 31), fill=(255, 255, 255, alpha))
        d.rectangle((i * 32, 0, i * 32 + 3, 31), fill=(0, 0, 0, alpha))
        text(d, (i * 32 + 18, 17), label or str(i), 22, (0, 0, 0, alpha))
    for x in range(0, width, 8):                          # top edge dashed, bottom edge solid
        d.rectangle((x, 0, x + 3, 2), fill=(0, 0, 0, im.getpixel((x, 10))[3]))
    d.rectangle((0, 30, width, 31), fill=(0, 0, 0, 127))
    return im.convert(mode)


def make():
    shutil.rmtree(FILES, ignore_errors=True)
    (FILES / CT).mkdir(parents=True)
    tga = dict(compression="tga_rle", orientation=-1)
    point("DOT").save(FILES / CT / "motorpoint.png")
    for n, l in (("driverseat", "SEAT"), ("battery", "BATT"), ("gas", "GAS"), ("water", "WATER"), ("chemical", "CHEM"), ("ammo", "AMMO")):
        point(l).save(FILES / CT / f"t_cp_{n}.png")
    for i in range(1, 11):
        number(i).save(FILES / CT / f"j_{i:02d}.png")
    for n, l in (("cw", "A"), ("ccw", "B"), ("controlled", "C"), ("controlled_ccw", "D")):
        bearing(l).save(FILES / CT / f"{n}.tga", **tga)
    bearing("E").save(FILES / "Data/Textures/transparent.tga", **tga)
    wire("", "RGBA", 256).save(FILES / CT / "connection.tga", **tga)
    wire("U", "RGB", 128).save(FILES / CT / "connection_unidirectional.tga", **tga)
    wire("B", "RGB", 128).save(FILES / CT / "connection_bidirectional.tga", **tga)


def rels():
    return [MESH] + [p.relative_to(FILES).as_posix() for p in sorted(FILES.rglob("*")) if p.is_file()]


def source(rel):
    return (SRC if rel == MESH else FILES) / rel


def game_running():
    # Linux cuts program names off at 15 characters.
    command = ["tasklist"] if sys.platform == "win32" else ["ps", "-eo", "comm"]
    return "scrapmechanic.e" in subprocess.run(command, capture_output=True, text=True, errors="replace").stdout.lower()


def find_game():
    sys.path.insert(0, str(SRC))
    import customizer
    return customizer.find_game()


def clear_cache(game, rel):
    for folder in ("Cache/Textures", "Cache/Mesh"):
        for p in (game / folder).glob(f"{Path(rel).stem}_{'?' * 16}.*"):
            p.unlink()


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action not in ("install", "restore", "make"):
        sys.exit(__doc__)
    if action == "make":
        make()
        return print(f"Drew the test textures in {FILES}")
    if game_running():
        sys.exit("Close Scrap Mechanic first.")
    if action == "install":
        if MANIFEST.exists():
            sys.exit("The test pack is already installed. Restore it first.")
        game = Path(sys.argv[2]) if len(sys.argv) > 2 else find_game()
        if not game or not (game / CT).is_dir():
            sys.exit("Game not found. Add its folder at the end of the command.")
        missing = [r for r in rels() if not (game / r).is_file()]
        if missing:
            sys.exit(f"Missing in the game, nothing changed: {missing}")
        for r in rels():
            (SAVED / r).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(game / r, SAVED / r)
        hashes = {r: sha(game / r) for r in rels()}
        if any(sha(SAVED / r) != h for r, h in hashes.items()):
            sys.exit("The backup did not match, nothing changed.")
        MANIFEST.write_text(json.dumps({"game": str(game.resolve()), "files": hashes}, indent=1))
        for r in rels():
            shutil.copyfile(source(r), game / r); clear_cache(game, r)
        bad = [r for r in rels() if sha(game / r) != sha(source(r))]
        print(f"Installed {len(hashes)} test files. Backup: {SAVED}" if not bad else f"PROBLEM: {bad}")
    else:
        if not MANIFEST.exists():
            sys.exit("The test pack is not installed.")
        info = json.loads(MANIFEST.read_text())
        game = Path(info["game"])
        for r in info["files"]:
            shutil.copy2(SAVED / r, game / r); clear_cache(game, r)
        bad = [r for r, h in info["files"].items() if sha(game / r) != h]
        if bad:
            sys.exit(f"PROBLEM, not restored: {bad}")
        MANIFEST.unlink()
        print(f"Restored {len(info['files'])} files exactly as they were.")


main()
