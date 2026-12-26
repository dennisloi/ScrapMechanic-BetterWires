# Better Wires

![Better Wires preview](src/preview.jpg)

[Steam Workshop page](https://steamcommunity.com/sharedfiles/filedetails/?id=2623326387)

This mod makes the wires and bearings easier to see. It adds a dark contour on wires, bearings and connection points to make them more visible.

This mod replaces game files, so subscribing is not enough: follow the steps below.

## How to install

Close the game, then go to:
`...\Steam\steamapps\workshop\content\387990\2623326387`

- Windows: double-click install.bat
- Linux: run install.sh in a terminal
- Choose 1 to install Better Wires

The installer finds the game, saves your original files and clears the old textures from the game's cache.

## Options

After the normal installation, run the installer again to add any of these:

- Alternative Wires: a different wire style
- Colourblind: orange and blue arrows on controlled bearings, instead of red and teal
- NotConnectedBearing: a contour on bearings that are not connected
- Small Bearing: smaller bearing markers
- Smaller Dot: smaller connection points

![Smaller Dot and Alternative Wires](images/options.jpg)

![Bearings: original, modded and small](images/bearings.jpg)

NotConnectedBearing is experimental: it replaces a generic texture that other things could use. We could not find anything broken by it, if you do please let us know!

## Change it in the game (SMLoader)

With the mod loader [SMLoader](https://github.com/CazymirTM/SMLoader), Better Wires has its own settings page in the pause menu (MODS), and changes show up right away. No game file is replaced.

- Install SMLoader, then unpack `BetterWires-SMLoader.zip` from the [Releases page](https://github.com/dennisloi/ScrapMechanic-BetterWires/releases/latest) in the game folder
- It needs game version 1.1.0 build 917. On another version it turns itself off
- On Linux, SMLoader 1.6.2 does not start yet. It was not tested on Windows
- More in [smloader/README.md](smloader/README.md)

## Custom sizes

![The customizer](images/customizer.jpg)

`customizer.py` is a window with a live preview on a real game screenshot. It has sliders for the size of bearings, dots and icons, and for the thickness of the black bars, more wire arrows, and presets. The numbers can have another size, font and colour. You can save your own presets too.

- Download it for Windows or Linux from the [Releases page](https://github.com/dennisloi/ScrapMechanic-BetterWires/releases/latest) and open it. It contains the whole mod, so nothing else is needed
- Close the game, move the sliders and press Install

Windows may warn about an unknown publisher, because the program is not signed: choose "More info", then "Run anyway".

To run `customizer.py` yourself instead, install Python from python.org, then run: `python -m pip install pillow`

The installer can also remove what the customizer installed.

## How to uninstall

Run the installer and choose r to restore your original files.
You can also use "Verify integrity of game files" in Steam.

## After a game update

Updates can put the original files back. Run the installer again to reinstall the mod.

## Manual installation

- Copy the Data folder into `...\Steam\steamapps\common\Scrap Mechanic` and replace the existing files
- In `...\Steam\steamapps\common\Scrap Mechanic\Cache` delete the Textures and Mesh folders, otherwise you will see no changes
- For an option, do the same with the Data folder inside "Alternative"
- To uninstall, do the same with the Data folder inside "Backup"

## For developers

Edit the files in `src/`, then run `python3 build.py`. It creates `Release/`, the folder to upload to the Workshop. `Release/` is not stored in git.

- `src/Data`: the main mod
- `src/Alternative`: the options
- `src/Backup`: the original game files
- `src/customizer.py`: the customizer. `src/scene_side.jpg` is its preview picture, `src/Fonts` its number fonts and their licences
- `src/steam-description.txt`: the Workshop description
- `src/mod-hashes.txt`: updated by the build, commit it when it changes

New work goes on the `develop` branch. `main` has the released version.

To publish a release, merge `develop` into `main` and push a tag that starts with `v`, such as `v1.1.0`. GitHub then builds and tests the programs and adds them to the Releases page. Every push to `main` also builds them without publishing: download them from the run on the Actions page. "Run workflow" there does the same.

`testpack/` has test textures with labels, borders and grids, to see exactly how the game places, colours and stretches each one. With the game closed, run `python3 testpack/testpack.py install`, and `restore` when you are done. Restore before using the customizer or the installers, or they will save the test textures as your originals.

The two small bars in the top-left corner of the bearing textures are used by the bearing mesh to draw its outline. Don't remove them.

The last version for game version 0.5 is in the `0.5-final` git tag.
