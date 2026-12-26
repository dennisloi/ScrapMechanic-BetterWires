# Better Wires for SMLoader

The same looks as the customizer, but as a DLL mod for [SMLoader](https://github.com/CazymirTM/SMLoader): change them in the
game, under pause menu > MODS > Better Wires, and see the result right away. No game file is changed.

**Install:** download `BetterWires-SMLoader.zip` from the [Releases page](https://github.com/dennisloi/ScrapMechanic-BetterWires/releases/latest) and unpack it in the game folder, so that
`BetterWires.dll` ends up in `SMLoader/mods`. Needs SMLoader 1.6 or newer and Scrap Mechanic 1.1.0.917.
On another version of the game it does nothing and says so in `SMLoader/loader.log`. To remove it, delete the file.

The MODS button only exists inside a world, and not in every custom game. Files installed by the customizer can stay: this mod's textures are used instead.

## How it works

- `textures.h` draws the textures. It is a port of `src/customizer.py`; `python3 test/compare.py` checks that both give the same pictures.
- `betterwires.cpp` has the settings page, puts the textures in place of the game's in graphics memory, and scales the bearing markers.
- `gen_assets.py` takes the pictures, presets and limits from the customizer, so those are defined in one place only.
- `test/remote.cpp` is a helper mod that changes settings from a text file, for tests.

`./build.sh` makes `build/BetterWires.dll` and `BetterWires-SMLoader.zip` on Linux. The zip is committed, because GitHub puts that file on the Releases page. The addresses for the game version are at the top of `betterwires.cpp`.

`smloader.h` is part of SMLoader, © 2026 CeZeY22, under the MIT licence in `LICENSE-SMLoader.txt`.
