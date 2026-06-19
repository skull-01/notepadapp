# build_windows.ps1 - Build a single, windowed Notepad.exe with PyInstaller.
#
# Usage (from the project root that contains notepad.py):
#   powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
#
# Output: .\dist\Notepad.exe  (portable single file, no console window)
#
# Requires a Python (python.org recommended) with tkinter and PyInstaller:
#   python -m venv .venv
#   .\.venv\Scripts\Activate.ps1
#   python -m pip install --upgrade pip -r requirements-build.txt

$ErrorActionPreference = 'Stop'

$Entry = 'notepad.py'
$Name  = 'Notepad'
$Icon  = 'app.ico'   # optional; only used if present (.ico, not .png/.icns)

# Sanity check: Tk must be importable in the build interpreter.
Write-Host 'Checking Python / Tk...'
python -c "import sys, tkinter; print(sys.version); print('Tk', tkinter.TkVersion)"

# Clean stale artifacts so flag changes take effect.
Remove-Item -Recurse -Force build, dist, "$Name.spec" -ErrorAction SilentlyContinue

$pyiArgs = @('--onefile', '--windowed', '--name', $Name, '--clean', '--noconfirm')
if (Test-Path $Icon) {
    $pyiArgs += @('--icon', $Icon)
    Write-Host "Using icon: $Icon"
}
$pyiArgs += $Entry

Write-Host "Running: python -m PyInstaller $($pyiArgs -join ' ')"
python -m PyInstaller @pyiArgs

Write-Host "Built: $(Resolve-Path .\dist\$Name.exe)"
