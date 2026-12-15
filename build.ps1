# Run from the repository root in PowerShell 7 with requirements.txt installed.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
New-Item -ItemType Directory -Force build | Out-Null
$env:ZIG_GLOBAL_CACHE_DIR="$PWD\build\zig-global"
$env:ZIG_LOCAL_CACHE_DIR="$PWD\build\zig-local"
.venv/Scripts/python -m ziglang cc -target x86_64-windows-gnu -Os -shared native/menu.c -o build/SolverseMenu.dll -lole32 -lshlwapi -luuid
.venv/Scripts/python -m PyInstaller --noconfirm --log-level WARN --windowed --onedir --name Solverse --icon src/logo.png --add-data "src/logo.png:." --collect-all pypdfium2_raw --copy-metadata pypdfium2 --copy-metadata pikepdf --copy-metadata Pillow --copy-metadata PySide6-Essentials --copy-metadata shiboken6 --exclude-module tkinter --specpath . src/studio.py
.venv/Scripts/python native/package.py
$sdk=(Get-ChildItem 'C:/Program Files (x86)/Windows Kits/10/bin/*/x64/makeappx.exe' | Sort-Object FullName | Select-Object -Last 1).FullName
& $sdk pack /o /d build/identity /p dist/Solverse-v3-x64.msix | Select-Object -Last 4
& 'C:/Program Files (x86)/Inno Setup 6/ISCC.exe' /Q native/setup.iss
$version = .venv/Scripts/python -c "from src.version import VERSION;print(VERSION)"
Get-FileHash "dist/PDF_Tools_Setup_v$version.exe" |
    ForEach-Object { "$($_.Hash)  $(Split-Path $_.Path -Leaf)" } |
    Set-Content -Encoding ascii dist/SHA256SUMS.txt
Get-Content dist/SHA256SUMS.txt
Get-FileHash dist/Solverse-v3-x64.msix | ForEach-Object { "$($_.Hash)  $(Split-Path $_.Path -Leaf)" } |
    Set-Content -Encoding ascii dist/MSIX-SHA256SUMS.txt
