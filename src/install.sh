#!/usr/bin/env bash
# Better Wires installer for Linux.
# Usage: ./install.sh [--game "/path/to/Scrap Mechanic"]
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
hashes="$here/mod-hashes.txt"
game=""

die() {
  echo "ERROR: $*" >&2
  exit 1
}

is_game() { [[ -d "$1/Data/Textures/ConnectTool" ]]; }

find_game() {
  # The Workshop folder sits in the same Steam library as the game.
  local candidate="$here/../../../../common/Scrap Mechanic"
  if is_game "$candidate"; then
    (cd "$candidate" && pwd)
    return
  fi

  local root vdf lib
  for root in \
    "$HOME/.steam/steam" \
    "$HOME/.local/share/Steam" \
    "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam" \
    "$HOME/snap/steam/common/.local/share/Steam"; do
    if is_game "$root/steamapps/common/Scrap Mechanic"; then
      echo "$root/steamapps/common/Scrap Mechanic"
      return
    fi
    # Extra library drives are listed in libraryfolders.vdf.
    vdf="$root/steamapps/libraryfolders.vdf"
    [[ -f "$vdf" ]] || continue
    while IFS= read -r lib; do
      if is_game "$lib/steamapps/common/Scrap Mechanic"; then
        echo "$lib/steamapps/common/Scrap Mechanic"
        return
      fi
    done < <(sed -n 's/^[[:space:]]*"path"[[:space:]]*"\(.*\)".*$/\1/p' "$vdf")
  done
  return 1
}

# True if the file is one of ours (this version or an older one).
is_mod_file() {
  local sum
  sum="$(sha256sum <"$1")"
  # custom-hashes.txt lists files made by customizer.py.
  grep -qsF "${sum%% *}" "$hashes" "$backup/custom-hashes.txt"
}

# The game keeps converted copies named <name>_<16 hex digits>.<ext>
clear_cache() {
  local name dir
  name="$(basename "${1%.*}")"
  for dir in "$game/Cache/Textures" "$game/Cache/Mesh"; do
    [[ -d "$dir" ]] || continue
    find "$dir" -maxdepth 1 -type f -name "${name}_????????????????.*" -delete
  done
}

install_from() {
  local source="$1" file rel target saved count=0
  [[ -d "$source/Data" ]] || die "Mod files not found: $source/Data"

  while IFS= read -r -d '' file; do
    rel="${file#"$source"/}"
    target="$game/$rel"
    saved="$backup/$rel"

    # Save the player's own file, but never save one of our textures as an original.
    mkdir -p "$(dirname "$saved")" "$(dirname "$target")"
    if [[ -f "$target" ]] && ! is_mod_file "$target"; then
      cp "$target" "$saved"
    fi

    cp "$file" "$target"
    clear_cache "$rel"
    count=$((count + 1))
  done < <(find "$source/Data" -type f -print0)

  [[ $count -gt 0 ]] || die "No mod files found in $source/Data"
  echo "Installed $count files. Your original files are saved in: $backup"
}

restore() {
  local file rel target original count=0
  while IFS= read -r -d '' file; do
    rel="${file#"$here/Backup"/}"
    target="$game/$rel"
    # Leave files alone if the game (or the player) has already replaced ours.
    if [[ -f "$target" ]] && ! is_mod_file "$target"; then
      continue
    fi
    original="$backup/$rel"
    [[ -f "$original" ]] || original="$file"
    mkdir -p "$(dirname "$target")"
    cp "$original" "$target"
    clear_cache "$rel"
    count=$((count + 1))
  done < <(find "$here/Backup/Data" -type f -print0)
  echo "Restored $count original files."
}

while [[ $# -gt 0 ]]; do
  case "$1" in
  --game)
    [[ $# -ge 2 ]] || die "--game needs a folder"
    game="${2%/}"
    shift 2
    ;;
  *) die "Unknown option: $1" ;;
  esac
done

[[ -f "$hashes" && -d "$here/Data" && -d "$here/Backup/Data" ]] ||
  die "Mod files are missing next to install.sh. Download the whole mod folder."

if [[ -z "$game" ]]; then
  game="$(find_game)" ||
    die "Could not find Scrap Mechanic. Run: ./install.sh --game \"/path/to/Scrap Mechanic\""
fi
is_game "$game" || die "This is not a Scrap Mechanic folder: $game"
backup="$game/BetterWires_Backup"

alternatives=()
for dir in "$here"/Alternative/*/; do
  [[ -d "$dir" ]] && alternatives+=("$(basename "$dir")")
done

echo "Game folder: $game"
echo "Close the game before continuing."

while true; do
  echo
  echo "1) Install Better Wires"
  for i in "${!alternatives[@]}"; do
    echo "$((i + 2))) Add option: ${alternatives[$i]}"
  done
  echo "r) Restore original files (uninstall)"
  echo "0) Exit"
  read -rp "Enter choice: " choice || exit 0

  case "$choice" in
  0) exit 0 ;;
  1) install_from "$here" ;;
  r | R) restore ;;
  *)
    if [[ "$choice" =~ ^[1-9][0-9]?$ ]] && ((choice - 2 < ${#alternatives[@]})); then
      install_from "$here/Alternative/${alternatives[$((choice - 2))]}"
    else
      echo "Invalid choice."
    fi
    ;;
  esac
done
