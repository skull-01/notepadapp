# PyEdit

A cross-platform, Notepad-like text editor written in **Python 3** using **only
the standard library** (`tkinter`, `tkinter.ttk`, `tkinter.filedialog`,
`tkinter.messagebox`, `tkinter.font`, `tkinter.simpledialog`). One file,
`notepad.py`, runs identically on **Windows 11** and **macOS on Apple Silicon**,
while respecting each platform's native conventions (Ctrl vs Cmd, the macOS
application menu, the document-modified dot, Retina/HiDPI scaling, etc.).

## Features

- **File**: New, Open, Save, Save As (with encoding choice), Open Recent
  (deduped, persisted, pruned), Print (Windows shell-print / export note
  elsewhere), Exit/Quit.
- **Edit**: Undo / Redo, Cut / Copy / **selection-replacing Paste**, Delete,
  Find, Find Next, Find Previous, Replace + Replace All, Go To Line,
  Select All, Insert Time/Date (F5).
- **Format**: Word Wrap toggle (with auto horizontal scrollbar when off), a
  custom Font chooser (family list + size + live preview).
- **View**: Zoom In / Out / Restore (keyboard and Ctrl/Cmd + mouse wheel),
  Dark Mode toggle, Status Bar toggle.
- **Status bar**: live `Ln X, Col Y` (1-based column), character count,
  zoom %, detected encoding, and EOL type (`Windows (CRLF)` / `Unix (LF)` /
  `Macintosh (CR)`).
- **Find/Replace**: a modeless dialog with Match case, Wrap around, Up/Down
  direction, and highlighted matches.
- **Dirty tracking**: the title shows the file name with a `*` on Windows (and
  the red-button dot + proxy icon on macOS) when there are unsaved changes;
  New / Open / Recent / Quit all prompt Save / Don't Save / Cancel.
- **Robust file I/O**: files are read in binary and decoded with BOM sniffing
  (UTF-8, UTF-8-BOM, UTF-16/32), falling back to a locale codec with
  replacement (never crashes). The original EOL is detected and restored on
  save; writes are binary so Windows never doubles `\r`.
- **Right-click context menu** (Cut/Copy/Paste/Select All) bound to the correct
  button per platform.
- **Command line**: `python notepad.py somefile.txt` opens that file; a
  nonexistent path becomes a new file with that name.
- **Config persistence**: recent files, font, theme, wrap, status-bar
  visibility and window geometry are saved atomically to a per-user dir.

## Requirements

- **CPython 3.8+** with the Tk (tkinter) GUI library, **Tk 8.6 or newer**.
- **Windows**: the python.org installer ships Tcl/Tk by default (keep the
  "tcl/tk and IDLE" option checked).
- **macOS**: do **not** use the system `/usr/bin/python3` (it links a broken
  Tk 8.5). Install either the **python.org universal2** build (recommended,
  and needed for a clean arm64 interpreter) or Homebrew's
  `brew install python-tk`.

Verify Tk before running or packaging:

```sh
# Windows (PowerShell)
python  -c "import sys, tkinter; print(sys.version); print('Tk', tkinter.TkVersion)"
# macOS (bash/zsh)
python3 -c "import sys, tkinter; print(sys.version); print('Tk', tkinter.TkVersion)"
```

Expect `Tk 8.6` or higher.

## Running from source

No build is needed for development.

```sh
# Windows (PowerShell)
python notepad.py
python notepad.py "C:\path\to\file.txt"

# macOS (Terminal)
python3 notepad.py
python3 notepad.py /path/to/file.txt
```

If `python` opens the Microsoft Store on Windows, install from python.org or
disable the Store alias under *Settings > Apps > Advanced app settings >
App execution aliases*.

## Building standalone apps

Both targets use **PyInstaller** (`requirements-build.txt`). Build in a venv
created from the *good* Python so the correct Tk is bundled. PyInstaller cannot
cross-compile: build the `.exe` on Windows and the `.app` on an Apple Silicon
Mac.

### Windows -> `dist\Notepad.exe`

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

Produces a single windowed `dist\Notepad.exe` (no console). The script cleans
`build/`, `dist/`, `Notepad.spec` first and picks up an optional `app.ico` if
present. Unsigned one-file exes may trip SmartScreen on first launch
("More info > Run anyway") - normal for unsigned builds.

### macOS (Apple Silicon) -> `dist/Notepad.app`

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip -r requirements-build.txt
chmod +x build_macos.sh
./build_macos.sh
```

Produces an arm64 `dist/Notepad.app` (bundle id `com.example.notepad`, optional
`app.icns`). The script strips the quarantine flag after building so the
unsigned local app launches. If you move it to another Mac and Gatekeeper says
it is "damaged"/"from an unidentified developer", clear quarantine:

```bash
xattr -dr com.apple.quarantine dist/Notepad.app
```

Verify the architecture:

```bash
file dist/Notepad.app/Contents/MacOS/Notepad   # should report arm64
```

> Icons are OS-specific: `--icon` wants a `.ico` on Windows and a `.icns` on
> macOS. The scripts only add `--icon` if the matching file exists.
>
> The shell script must keep **LF** line endings. A `.gitattributes` rule such
> as `*.sh text eol=lf` prevents a CRLF checkout on Windows from breaking bash.

## Keyboard shortcuts

Accelerators are built from one platform helper, so labels and bindings always
match the OS.

| Action              | Windows / Linux          | macOS                        |
| ------------------- | ------------------------ | ---------------------------- |
| New                 | Ctrl+N                   | Cmd+N                        |
| Open                | Ctrl+O                   | Cmd+O                        |
| Save                | Ctrl+S                   | Cmd+S                        |
| Save As             | Ctrl+Shift+S             | Cmd+Shift+S                  |
| Print               | Ctrl+P                   | Cmd+P                        |
| Exit / Quit         | Ctrl+Q (or Alt+F4)       | Cmd+Q (app menu)             |
| Undo                | Ctrl+Z                   | Cmd+Z                        |
| Redo                | Ctrl+Y (or Ctrl+Shift+Z) | Cmd+Shift+Z                  |
| Cut                 | Ctrl+X                   | Cmd+X                        |
| Copy                | Ctrl+C                   | Cmd+C                        |
| Paste               | Ctrl+V                   | Cmd+V                        |
| Delete              | Del                      | Delete (Fn+Delete = forward) |
| Find                | Ctrl+F                   | Cmd+F                        |
| Find Next           | F3                       | Cmd+G                        |
| Find Previous       | Shift+F3                 | Cmd+Shift+G                  |
| Replace             | Ctrl+H                   | Cmd+Shift+H                  |
| Go To Line          | Ctrl+G                   | Cmd+L                        |
| Select All          | Ctrl+A                   | Cmd+A                        |
| Insert Time/Date    | F5                       | F5                           |
| Word Wrap           | (Format menu toggle)     | (Format menu toggle)         |
| Font                | (Format menu)            | (Format menu)                |
| Zoom In             | Ctrl+Plus / Ctrl+=       | Cmd+Plus / Cmd+=             |
| Zoom Out            | Ctrl+Minus               | Cmd+Minus                    |
| Restore Zoom        | Ctrl+0                   | Cmd+0                        |
| Zoom (wheel)        | Ctrl + mouse wheel       | Cmd + mouse wheel            |
| Dark Mode           | Ctrl+Shift+D             | Cmd+Shift+D                  |
| Status Bar          | (View menu toggle)       | (View menu toggle)           |
| About               | F1 (Help menu)           | (Application menu)           |

On macOS, **About** lives in the bold application menu and **Quit** is handled
by `tk::mac::Quit`, so both route through the same unsaved-changes prompt as the
window's red close button. On Windows, **About** is under Help and **Exit** is
under File.

## License

Provided as-is for educational use; no warranty. Standard library only - no
third-party runtime dependencies.
