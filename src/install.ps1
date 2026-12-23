# Better Wires installer for Windows. Start it with install.bat.
# Usage: install.bat [-Game "D:\SteamLibrary\steamapps\common\Scrap Mechanic"]
param([string]$Game = "")

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot

function Test-Game([string]$Path) {
    return (Test-Path -LiteralPath (Join-Path $Path "Data/Textures/ConnectTool") -PathType Container)
}

function Find-Game {
    # The Workshop folder sits in the same Steam library as the game.
    $candidate = Join-Path $here "../../../../common/Scrap Mechanic"
    if (Test-Game $candidate) { return (Resolve-Path -LiteralPath $candidate).ProviderPath }

    $roots = @()
    foreach ($entry in @(
            @("HKCU:\Software\Valve\Steam", "SteamPath"),
            @("HKLM:\SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"))) {
        $key = Get-ItemProperty -Path $entry[0] -ErrorAction SilentlyContinue
        if ($key -and $key.($entry[1])) { $roots += $key.($entry[1]) }
    }
    if (${env:ProgramFiles(x86)}) { $roots += (Join-Path ${env:ProgramFiles(x86)} "Steam") }

    foreach ($root in $roots) {
        $libraries = @($root)
        # Extra library drives are listed in libraryfolders.vdf.
        $vdf = Join-Path $root "steamapps/libraryfolders.vdf"
        if (Test-Path -LiteralPath $vdf) {
            foreach ($line in (Get-Content -LiteralPath $vdf -Encoding UTF8)) {
                if ($line -match '^\s*"path"\s+"(.*)"') { $libraries += $Matches[1].Replace('\\', '\') }
            }
        }
        foreach ($library in $libraries) {
            # Plain string: Join-Path fails if the drive is not plugged in.
            $path = "$library/steamapps/common/Scrap Mechanic"
            if (Test-Path -LiteralPath "$path/Data/Textures/ConnectTool") { return $path }
        }
    }
    return ""
}

# True if the file is one of ours (this version or an older one).
function Test-ModFile([string]$Path) {
    return $modHashes -contains (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}

# Relative paths of every file in <Base>/Data, such as Data/Mesh/x.mesh
function Get-DataFiles([string]$Base) {
    $data = Join-Path $Base "Data"
    if (-not (Test-Path -LiteralPath $data)) { throw "Mod files not found: $data" }
    $prefix = (Resolve-Path -LiteralPath $Base).ProviderPath.TrimEnd('\', '/').Length + 1
    $files = @(Get-ChildItem -LiteralPath $data -Recurse -File | ForEach-Object { $_.FullName.Substring($prefix) })
    if ($files.Count -eq 0) { throw "No mod files found in $data" }
    return $files
}

function Copy-To([string]$From, [string]$To) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $To) | Out-Null
    Copy-Item -LiteralPath $From -Destination $To -Force
}

# The game keeps converted copies named <name>_<16 hex digits>.<ext>
function Clear-GameCache([string]$Relative) {
    $name = [IO.Path]::GetFileNameWithoutExtension($Relative)
    foreach ($folder in @("Cache/Textures", "Cache/Mesh")) {
        $dir = Join-Path $Game $folder
        if (Test-Path -LiteralPath $dir) {
            Get-ChildItem -LiteralPath $dir -File |
                Where-Object { $_.Name -like "${name}_????????????????.*" } |
                Remove-Item -Force
        }
    }
}

function Install-From([string]$Source) {
    $files = @(Get-DataFiles $Source)
    foreach ($rel in $files) {
        $target = Join-Path $Game $rel
        # Save the player's own file, but never save one of our textures as an original.
        if ((Test-Path -LiteralPath $target) -and -not (Test-ModFile $target)) {
            Copy-To $target (Join-Path $backup $rel)
        }
        Copy-To (Join-Path $Source $rel) $target
        Clear-GameCache $rel
    }
    Write-Host "Installed $($files.Count) files. Your original files are saved in: $backup"
}

function Restore-Originals {
    $count = 0
    $shipped = Join-Path $here "Backup"
    foreach ($rel in @(Get-DataFiles $shipped)) {
        $target = Join-Path $Game $rel
        # Leave files alone if the game (or the player) has already replaced ours.
        if ((Test-Path -LiteralPath $target) -and -not (Test-ModFile $target)) { continue }
        $original = Join-Path $backup $rel
        if (-not (Test-Path -LiteralPath $original)) { $original = Join-Path $shipped $rel }
        Copy-To $original $target
        Clear-GameCache $rel
        $count++
    }
    Write-Host "Restored $count original files."
}

try {
    $hashFile = Join-Path $here "mod-hashes.txt"
    if (-not (Test-Path -LiteralPath $hashFile)) {
        throw "Mod files are missing next to install.ps1. Download the whole mod folder."
    }
    $modHashes = @(Get-Content -LiteralPath $hashFile)

    if (-not $Game) { $Game = Find-Game }
    if (-not $Game) { $Game = (Read-Host "Scrap Mechanic was not found. Paste its folder path").Trim('"', ' ') }
    if (-not $Game -or -not (Test-Game $Game)) { throw "This is not a Scrap Mechanic folder: $Game" }
    $backup = Join-Path $Game "BetterWires_Backup"
    # Files made by customizer.py.
    $customHashes = Join-Path $backup "custom-hashes.txt"
    if (Test-Path -LiteralPath $customHashes) { $modHashes += @(Get-Content -LiteralPath $customHashes) }
    $alternatives = @(Get-ChildItem -LiteralPath (Join-Path $here "Alternative") -Directory | Sort-Object Name)

    Write-Host "Game folder: $Game"
    Write-Host "Close the game before continuing."

    while ($true) {
        Write-Host ""
        Write-Host "1) Install Better Wires"
        for ($i = 0; $i -lt $alternatives.Count; $i++) {
            Write-Host "$($i + 2)) Add option: $($alternatives[$i].Name)"
        }
        Write-Host "r) Restore original files (uninstall)"
        Write-Host "0) Exit"
        $choice = "$(Read-Host 'Enter choice')".Trim()

        if ($choice -eq "0") { exit 0 }
        elseif ($choice -eq "1") { Install-From $here }
        elseif ($choice -eq "r") { Restore-Originals }
        elseif ($choice -match '^[1-9][0-9]?$' -and ([int]$choice - 2) -lt $alternatives.Count) {
            Install-From $alternatives[[int]$choice - 2].FullName
        }
        else { Write-Host "Invalid choice." }
    }
}
catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
