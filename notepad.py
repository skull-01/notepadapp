#!/usr/bin/env python3
"""PyEdit - a cross-platform Notepad-like text editor.

A single-file, standard-library-only (tkinter) text editor that runs
identically on Windows 11 and macOS (Apple Silicon). It mirrors the feel
of Windows Notepad while respecting native macOS conventions (application
menu, Cmd shortcuts, document-modified dot, etc.).

Run from source:
    python notepad.py [file]      # Windows
    python3 notepad.py [file]     # macOS

Only the Python standard library is used.
"""

import codecs
import json
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

APP_NAME = "PyEdit"
APP_VERSION = "1.0.0"

# --- Platform single-source-of-truth -------------------------------------
IS_MAC = (sys.platform == "darwin")
IS_WIN = (sys.platform == "win32")
MOD = "Command" if IS_MAC else "Control"        # Tk bind keyword
ACCEL_MOD = "Cmd" if IS_MAC else "Ctrl"          # label text


def bind_seq(key, shift=False, alt=False):
    """Build a Tk bind sequence for the platform modifier, e.g. '<Control-s>'.

    The letter is kept lowercase; Shift is added explicitly (never uppercase
    the letter, which is inconsistent across windowing systems).
    """
    parts = [MOD]
    if shift:
        parts.append("Shift")
    if alt:
        parts.append("Option" if IS_MAC else "Alt")
    parts.append(key)
    return "<" + "-".join(parts) + ">"


#: Friendly menu glyphs for keysyms whose name is not what users expect.
ACCEL_SYMBOLS = {"Plus": "+", "Minus": "-", "Equal": "=", "Return": "Enter"}


def accel(key, shift=False, alt=False):
    """Build a cosmetic accelerator label for menus, e.g. 'Ctrl+Shift+S'."""
    parts = [ACCEL_MOD]
    if shift:
        parts.append("Shift")
    if alt:
        parts.append("Option" if IS_MAC else "Alt")
    label = ACCEL_SYMBOLS.get(key)
    if label is None:
        label = key.upper() if len(key) == 1 else key
    parts.append(label)
    return "+".join(parts)


#: Allowed editor font-size range (also the clamp used everywhere).
MIN_FONT_SIZE = 6
MAX_FONT_SIZE = 96


def clamp_size(value, default):
    """Coerce *value* to an int font size within the allowed range.

    Tolerates non-numeric or out-of-range config values so a corrupt config
    can never produce a zero/negative size (which would divide-by-zero in the
    zoom indicator) or a nonsensical font.
    """
    try:
        size = int(value)
    except (TypeError, ValueError):
        size = int(default)
    return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))


# --- EOL helpers ----------------------------------------------------------
EOL_SEQUENCES = {"CRLF": "\r\n", "CR": "\r", "LF": "\n"}
EOL_LABELS = {
    "CRLF": "Windows (CRLF)",
    "CR": "Macintosh (CR)",
    "LF": "Unix (LF)",
}
DEFAULT_EOL = "CRLF" if IS_WIN else "LF"


def detect_eol(raw_text):
    """Return 'CRLF', 'CR' or 'LF' based on the first line ending seen."""
    if "\r\n" in raw_text:
        return "CRLF"
    if "\r" in raw_text:
        return "CR"
    return "LF"


# --- Encoding helpers -----------------------------------------------------
ENCODING_CHOICES = [
    ("UTF-8", "utf-8"),
    ("UTF-8 with BOM", "utf-8-sig"),
    ("UTF-16 LE", "utf-16"),
    ("UTF-32 LE", "utf-32"),
    ("ANSI / locale", "cp1252" if IS_WIN else "latin-1"),
]
ENCODING_LABELS = {
    "utf-8": "UTF-8",
    "utf-8-sig": "UTF-8 BOM",
    "utf-16": "UTF-16",
    "utf-16-le": "UTF-16",
    "utf-32": "UTF-32",
    "cp1252": "ANSI",
    "latin-1": "Latin-1",
}

#: Map a decoder's canonical/variant codec name to the nearest save choice.
ENCODING_NORMALIZE = {
    "utf-16-le": "utf-16",
    "utf-16-be": "utf-16",
    "utf-32-le": "utf-32",
    "utf-32-be": "utf-32",
}


def load_text(path):
    """Read *path* in binary and decode it.

    Returns (text, encoding, eol). The BOM is sniffed first; otherwise UTF-8
    is attempted, falling back to a locale codec with replacement so the read
    never crashes.
    """
    with open(path, "rb") as handle:
        raw = handle.read()

    # Order matters: the UTF-32 LE BOM (\xff\xfe\x00\x00) starts with the
    # UTF-16 LE BOM (\xff\xfe), so the longer/more-specific UTF-32 BOMs must
    # be tested first or UTF-32 LE files would be mis-decoded as UTF-16.
    boms = (
        (codecs.BOM_UTF8, "utf-8-sig"),
        (codecs.BOM_UTF32_LE, "utf-32"),
        (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16"),
    )
    encoding = None
    text = None
    for bom, enc in boms:
        if raw.startswith(bom):
            encoding = enc
            text = raw.decode(enc)
            break

    fallback_used = False
    if text is None:
        try:
            encoding = "utf-8"
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            encoding = "cp1252" if IS_WIN else "latin-1"
            text = raw.decode(encoding, errors="replace")
            fallback_used = True

    eol = detect_eol(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, encoding, eol, fallback_used


# --- Config persistence ---------------------------------------------------
def config_dir():
    """Return an OS-appropriate per-user config directory for PyEdit."""
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, APP_NAME)
    if IS_MAC:
        return os.path.join(
            os.path.expanduser("~"), "Library", "Application Support", APP_NAME
        )
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    return os.path.join(base, "pyedit")


CONFIG_PATH = os.path.join(config_dir(), "config.json")

DEFAULT_CONFIG = {
    "recent": [],
    "font_family": "",
    "font_size": 13 if IS_MAC else 11,
    "base_size": 13 if IS_MAC else 11,
    "wrap": True,
    "dark": False,
    "show_status": True,
    "geometry": "",
}


def load_config():
    """Load config JSON, tolerating a missing or corrupt file."""
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            cfg.update({k: data[k] for k in data if k in DEFAULT_CONFIG})
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    """Write config JSON atomically (temp file then os.replace)."""
    try:
        os.makedirs(config_dir(), exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, indent=2)
        os.replace(tmp, CONFIG_PATH)
    except OSError:
        pass


# --- Color palettes -------------------------------------------------------
LIGHT = {
    "bg": "#ffffff",
    "fg": "#1e1e1e",
    "caret": "#000000",
    "sel_bg": "#cce5ff",
    "sel_fg": "#000000",
    "found": "#ffd24d",
    "status_bg": "#f0f0f0",
    "status_fg": "#1e1e1e",
    "menu_bg": "#f0f0f0",
    "menu_fg": "#1e1e1e",
}
DARK = {
    "bg": "#1e1e1e",
    "fg": "#e6e6e6",
    "caret": "#ffffff",
    "sel_bg": "#264f78",
    "sel_fg": "#ffffff",
    "found": "#8a6d00",
    "status_bg": "#2d2d2d",
    "status_fg": "#e6e6e6",
    "menu_bg": "#2d2d2d",
    "menu_fg": "#e6e6e6",
}


class FindReplaceDialog(tk.Toplevel):
    """Modeless Find / Replace dialog driven by the parent App."""

    def __init__(self, app, replace_mode=False):
        super().__init__(app.root)
        self.app = app
        self.replace_mode = replace_mode
        self.title("Replace" if replace_mode else "Find")
        self.transient(app.root)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.find_var = tk.StringVar(value=app.last_query)
        self.replace_var = tk.StringVar()
        self.case_var = tk.BooleanVar(value=app.find_match_case)
        self.wrap_var = tk.BooleanVar(value=app.find_wrap)
        self.dir_var = tk.StringVar(value=app.find_direction)

        self._build_widgets()
        self.bind("<Return>", lambda e: self.find_next())
        self.bind("<Escape>", lambda e: self.close())
        self.apply_palette(app.palette())
        self.find_entry.focus_set()

    def apply_palette(self, pal):
        """Match the dialog background to the active theme."""
        try:
            self.configure(bg=pal["status_bg"])
        except tk.TclError:
            pass

    def _build_widgets(self):
        frm = ttk.Frame(self, padding=10)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frm, text="Find what:").grid(row=0, column=0, sticky="w", pady=2)
        self.find_entry = ttk.Entry(frm, textvariable=self.find_var, width=32)
        self.find_entry.grid(row=0, column=1, columnspan=2, sticky="we", pady=2)

        row = 1
        if self.replace_mode:
            ttk.Label(frm, text="Replace with:").grid(
                row=row, column=0, sticky="w", pady=2
            )
            self.replace_entry = ttk.Entry(
                frm, textvariable=self.replace_var, width=32
            )
            self.replace_entry.grid(
                row=row, column=1, columnspan=2, sticky="we", pady=2
            )
            row += 1

        opts = ttk.Frame(frm)
        opts.grid(row=row, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Checkbutton(opts, text="Match case", variable=self.case_var).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Checkbutton(opts, text="Wrap around", variable=self.wrap_var).grid(
            row=1, column=0, sticky="w"
        )

        dirf = ttk.LabelFrame(frm, text="Direction")
        dirf.grid(row=row, column=2, sticky="e", pady=(6, 0))
        ttk.Radiobutton(dirf, text="Up", variable=self.dir_var, value="up").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Radiobutton(
            dirf, text="Down", variable=self.dir_var, value="down"
        ).grid(row=0, column=1, sticky="w")
        row += 1

        btns = ttk.Frame(frm)
        btns.grid(row=0, column=3, rowspan=row, sticky="n", padx=(10, 0))
        ttk.Button(btns, text="Find Next", command=self.find_next).grid(
            row=0, column=0, sticky="we", pady=2
        )
        if self.replace_mode:
            ttk.Button(btns, text="Replace", command=self.replace_one).grid(
                row=1, column=0, sticky="we", pady=2
            )
            ttk.Button(btns, text="Replace All", command=self.replace_all).grid(
                row=2, column=0, sticky="we", pady=2
            )
        ttk.Button(btns, text="Close", command=self.close).grid(
            row=3, column=0, sticky="we", pady=2
        )
        frm.columnconfigure(1, weight=1)

    def _sync_state(self):
        """Push dialog state back into the app so Find Next/Prev agree."""
        self.app.last_query = self.find_var.get()
        self.app.find_match_case = self.case_var.get()
        self.app.find_wrap = self.wrap_var.get()
        self.app.find_direction = self.dir_var.get()

    def find_next(self):
        self._sync_state()
        backwards = self.dir_var.get() == "up"
        self.app.do_find(self.find_var.get(), backwards=backwards, announce=True)

    def replace_one(self):
        self._sync_state()
        self.app.do_replace_one(self.find_var.get(), self.replace_var.get())

    def replace_all(self):
        self._sync_state()
        self.app.do_replace_all(self.find_var.get(), self.replace_var.get())

    def close(self):
        self.app.find_dialog = None
        self.destroy()


class FontDialog(tk.Toplevel):
    """Custom font chooser (Tk has no built-in one)."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Font")
        self.transient(app.root)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        current_family = app.editor_font.cget("family")
        current_size = app.editor_font.cget("size")

        frm = ttk.Frame(self, padding=10)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frm, text="Font:").grid(row=0, column=0, sticky="w")
        ttk.Label(frm, text="Size:").grid(row=0, column=1, sticky="w")

        fam_frame = ttk.Frame(frm)
        fam_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        self.family_list = tk.Listbox(fam_frame, height=10, width=30,
                                      exportselection=False)
        fam_scroll = ttk.Scrollbar(fam_frame, orient="vertical",
                                   command=self.family_list.yview)
        self.family_list.configure(yscrollcommand=fam_scroll.set)
        self.family_list.grid(row=0, column=0, sticky="nsew")
        fam_scroll.grid(row=0, column=1, sticky="ns")

        families = sorted({f for f in tkfont.families() if not f.startswith("@")})
        for fam in families:
            self.family_list.insert("end", fam)
        if current_family in families:
            idx = families.index(current_family)
            self.family_list.selection_set(idx)
            self.family_list.see(idx)

        self.size_var = tk.IntVar(value=current_size)
        size_spin = tk.Spinbox(frm, from_=6, to=96, width=6,
                               textvariable=self.size_var)
        size_spin.grid(row=1, column=1, sticky="nw")

        self.preview = tk.Label(frm, text="AaBbYyZz 0123",
                                relief="groove", height=2, width=30)
        self.preview.grid(row=2, column=0, columnspan=2, sticky="we", pady=10)

        btns = ttk.Frame(frm)
        btns.grid(row=3, column=0, columnspan=2, sticky="e")
        ttk.Button(btns, text="OK", command=self.apply_and_close).grid(
            row=0, column=0, padx=4
        )
        ttk.Button(btns, text="Cancel", command=self.destroy).grid(
            row=0, column=1
        )

        self.family_list.bind("<<ListboxSelect>>", lambda e: self.update_preview())
        self.size_var.trace_add("write", lambda *a: self.update_preview())
        self.update_preview()

        # Theme the classic (non-ttk) widgets and the dialog background.
        pal = app.palette()
        try:
            self.family_list.configure(
                bg=pal["bg"], fg=pal["fg"],
                selectbackground=pal["sel_bg"], selectforeground=pal["sel_fg"])
            size_spin.configure(bg=pal["bg"], fg=pal["fg"],
                                insertbackground=pal["caret"])
            self.preview.configure(bg=pal["bg"], fg=pal["fg"])
        except tk.TclError:
            pass
        app.style_dialog(self)

    def _selected_family(self):
        sel = self.family_list.curselection()
        if sel:
            return self.family_list.get(sel[0])
        return self.app.editor_font.cget("family")

    def update_preview(self):
        try:
            size = int(self.size_var.get())
        except (tk.TclError, ValueError):
            size = self.app.editor_font.cget("size")
        try:
            self.preview.configure(font=(self._selected_family(), size))
        except tk.TclError:
            pass

    def apply_and_close(self):
        try:
            size = int(self.size_var.get())
        except (tk.TclError, ValueError):
            size = self.app.editor_font.cget("size")
        size = max(6, min(96, size))
        self.app.apply_font(self._selected_family(), size)
        self.destroy()


class App:
    """The main editor application window and controller."""

    def __init__(self, root, open_path=None):
        self.root = root
        self.config = load_config()

        # Document state
        self.filename = None
        self.encoding = "utf-8"
        self.eol = DEFAULT_EOL
        self.dirty = False
        self._modified_guard = False  # reentrancy guard for edit_modified

        # Find/replace state
        self.last_query = ""
        self.find_match_case = False
        self.find_wrap = True
        self.find_direction = "down"
        self.find_dialog = None

        # View state (base_size is the zoom-100% divisor, so it must never be
        # zero/negative even if the config file was hand-edited or corrupted).
        self.base_size = clamp_size(
            self.config.get("base_size", DEFAULT_CONFIG["base_size"]),
            DEFAULT_CONFIG["base_size"],
        )
        self.wrap_on = tk.BooleanVar(value=self.config.get("wrap", True))
        self.dark_on = tk.BooleanVar(value=self.config.get("dark", False))
        self.status_on = tk.BooleanVar(value=self.config.get("show_status", True))

        # ttk styling handle (used to theme dialogs in dark mode).
        self.style = ttk.Style()
        try:
            self._default_theme = self.style.theme_use()
        except tk.TclError:
            self._default_theme = ""

        self._build_fonts()
        self._build_widgets()
        self._build_menu()
        self._build_context_menu()
        self._bind_keys()
        self._bind_mac_specials()

        self.apply_theme()
        self.apply_wrap()

        self.root.protocol("WM_DELETE_WINDOW", self.on_quit)

        geom = self.config.get("geometry")
        if geom:
            try:
                self.root.geometry(geom)
            except tk.TclError:
                pass

        if open_path:
            self.load_file(os.path.abspath(open_path), allow_missing=True)
        else:
            self.reset_document()

        self.update_status()
        self.update_title()
        self.text.focus_set()

    # -- Fonts -------------------------------------------------------------
    def _build_fonts(self):
        """Create the single shared editor Font used by the Text widget."""
        avail = set(tkfont.families())

        def pick(*candidates):
            for cand in candidates:
                if cand in avail:
                    return cand
            return "TkFixedFont"

        configured = self.config.get("font_family", "")
        if configured and configured in avail:
            family = configured
        elif IS_MAC:
            family = pick("Menlo", "Monaco", "Courier New")
        elif IS_WIN:
            family = pick("Consolas", "Cascadia Mono", "Courier New")
        else:
            family = pick("DejaVu Sans Mono", "Liberation Mono", "Courier New")

        size = clamp_size(
            self.config.get("font_size", DEFAULT_CONFIG["font_size"]),
            DEFAULT_CONFIG["font_size"],
        )
        self.editor_font = tkfont.Font(family=family, size=size)

    # -- Widgets -----------------------------------------------------------
    def _build_widgets(self):
        """Create the text area, scrollbars and status bar."""
        self.main = tk.Frame(self.root)
        self.main.pack(side="top", fill="both", expand=True)

        self.text = tk.Text(
            self.main,
            undo=True,
            autoseparators=True,
            maxundo=-1,
            wrap="word",
            font=self.editor_font,
            relief="flat",
            padx=4,
            pady=2,
        )
        self.vscroll = ttk.Scrollbar(self.main, orient="vertical",
                                     command=self.text.yview)
        self.hscroll = ttk.Scrollbar(self.main, orient="horizontal",
                                     command=self.text.xview)
        self.text.configure(yscrollcommand=self.vscroll.set,
                            xscrollcommand=self.hscroll.set)
        self.apply_tabs()

        self.main.rowconfigure(0, weight=1)
        self.main.columnconfigure(0, weight=1)
        self.text.grid(row=0, column=0, sticky="nsew")
        self.vscroll.grid(row=0, column=1, sticky="ns")
        # hscroll is gridded/forgotten by apply_wrap()

        # Status bar
        self.status = tk.Frame(self.root)
        self.pos_label = tk.Label(self.status, anchor="w", padx=8)
        self.count_label = tk.Label(self.status, anchor="w", padx=8)
        self.zoom_label = tk.Label(self.status, anchor="w", padx=8)
        self.enc_label = tk.Label(self.status, anchor="e", padx=8)
        self.eol_label = tk.Label(self.status, anchor="e", padx=8)
        self.pos_label.pack(side="left")
        self.count_label.pack(side="left")
        self.zoom_label.pack(side="left")
        self.eol_label.pack(side="right")
        self.enc_label.pack(side="right")
        self.apply_status_visibility()

        # Find-match highlight tag
        self.text.tag_configure("found", background=LIGHT["found"])

        # Event hooks for status + dirty tracking
        self.text.bind("<<Modified>>", self.on_modified)
        self.text.bind("<KeyRelease>", lambda e: self.update_status())
        self.text.bind("<ButtonRelease>", lambda e: self.update_status())
        self.text.bind("<<Selection>>", lambda e: self.update_status())

    def _build_menu(self):
        """Construct the full menu bar, honoring mac vs Windows conventions."""
        self.menubar = tk.Menu(self.root)

        if IS_MAC:
            # First cascade becomes the bold application menu on aqua.
            app_menu = tk.Menu(self.menubar, name="apple", tearoff=0)
            self.menubar.add_cascade(menu=app_menu)
            app_menu.add_command(label="About " + APP_NAME,
                                 command=self.show_about)

        # File menu
        self.file_menu = tk.Menu(self.menubar, tearoff=0)
        self.file_menu.add_command(label="New", accelerator=accel("N"),
                                   command=self.do_new)
        self.file_menu.add_command(label="Open...", accelerator=accel("O"),
                                   command=self.do_open)
        self.recent_menu = tk.Menu(self.file_menu, tearoff=0)
        self.file_menu.add_cascade(label="Open Recent", menu=self.recent_menu)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Save", accelerator=accel("S"),
                                   command=self.do_save)
        self.file_menu.add_command(label="Save As...",
                                   accelerator=accel("S", shift=True),
                                   command=self.do_save_as)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Print...", accelerator=accel("P"),
                                   command=self.do_print)
        if not IS_MAC:
            self.file_menu.add_separator()
            self.file_menu.add_command(label="Exit", accelerator=accel("Q"),
                                       command=self.on_quit)
        self.menubar.add_cascade(label="File", menu=self.file_menu)

        # Edit menu (postcommand greys out items that are unavailable, the way
        # Windows Notepad and our own right-click menu already do).
        self.edit_menu = tk.Menu(self.menubar, tearoff=0,
                                 postcommand=self._sync_edit_menu)
        self.edit_menu.add_command(label="Undo", accelerator=accel("Z"),
                                   command=self.do_undo)
        redo_accel = accel("Z", shift=True) if IS_MAC else accel("Y")
        self.edit_menu.add_command(label="Redo", accelerator=redo_accel,
                                   command=self.do_redo)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Cut", accelerator=accel("X"),
                                   command=self.do_cut)
        self.edit_menu.add_command(label="Copy", accelerator=accel("C"),
                                   command=self.do_copy)
        self.edit_menu.add_command(label="Paste", accelerator=accel("V"),
                                   command=self.do_paste)
        # On mac laptops the key labelled "delete" is BackSpace; true
        # forward-delete is Fn+Delete, so the "Del" hint is misleading there.
        self.edit_menu.add_command(label="Delete",
                                   accelerator="" if IS_MAC else "Del",
                                   command=self.do_delete)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Find...", accelerator=accel("F"),
                                   command=self.open_find)
        fn_accel = accel("G") if IS_MAC else "F3"
        self.edit_menu.add_command(label="Find Next", accelerator=fn_accel,
                                   command=self.find_next)
        fp_accel = accel("G", shift=True) if IS_MAC else "Shift+F3"
        self.edit_menu.add_command(label="Find Previous", accelerator=fp_accel,
                                   command=self.find_previous)
        rep_accel = accel("H") if not IS_MAC else accel("H", shift=True)
        self.edit_menu.add_command(label="Replace...", accelerator=rep_accel,
                                   command=self.open_replace)
        goto_accel = accel("L") if IS_MAC else accel("G")
        self.edit_menu.add_command(label="Go To...", accelerator=goto_accel,
                                   command=self.do_goto)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Select All", accelerator=accel("A"),
                                   command=self.do_select_all)
        self.edit_menu.add_command(label="Time/Date", accelerator="F5",
                                   command=self.insert_datetime)
        self.menubar.add_cascade(label="Edit", menu=self.edit_menu)

        # Format menu
        self.format_menu = tk.Menu(self.menubar, tearoff=0)
        self.format_menu.add_checkbutton(label="Word Wrap",
                                         variable=self.wrap_on,
                                         command=self.toggle_wrap)
        self.format_menu.add_command(label="Font...", command=self.open_font)
        self.menubar.add_cascade(label="Format", menu=self.format_menu)

        # View menu
        self.view_menu = tk.Menu(self.menubar, tearoff=0)
        self.view_menu.add_command(label="Zoom In",
                                   accelerator=accel("Plus"),
                                   command=self.zoom_in)
        self.view_menu.add_command(label="Zoom Out",
                                   accelerator=accel("Minus"),
                                   command=self.zoom_out)
        self.view_menu.add_command(label="Restore Default Zoom",
                                   accelerator=accel("0"),
                                   command=self.zoom_reset)
        self.view_menu.add_separator()
        self.view_menu.add_checkbutton(label="Dark Mode",
                                       variable=self.dark_on,
                                       accelerator=accel("D", shift=True),
                                       command=self.toggle_theme)
        self.view_menu.add_checkbutton(label="Status Bar",
                                       variable=self.status_on,
                                       command=self.toggle_status)
        self.menubar.add_cascade(label="View", menu=self.view_menu)

        # Help menu (Windows/Linux only; on mac About lives in the app menu)
        if not IS_MAC:
            self.help_menu = tk.Menu(self.menubar, tearoff=0)
            self.help_menu.add_command(label="About " + APP_NAME,
                                       accelerator="F1",
                                       command=self.show_about)
            self.menubar.add_cascade(label="Help", menu=self.help_menu)

        self.root.config(menu=self.menubar)
        self.rebuild_recent_menu()

    def _build_context_menu(self):
        """Right-click context menu for the text area."""
        self.ctx_menu = tk.Menu(self.root, tearoff=0)
        self.ctx_menu.add_command(label="Cut", command=self.do_cut)
        self.ctx_menu.add_command(label="Copy", command=self.do_copy)
        self.ctx_menu.add_command(label="Paste", command=self.do_paste)
        self.ctx_menu.add_command(label="Delete", command=self.do_delete)
        self.ctx_menu.add_separator()
        self.ctx_menu.add_command(label="Select All", command=self.do_select_all)

        if IS_MAC:
            self.text.bind("<Button-2>", self.show_context_menu)
            self.text.bind("<Control-Button-1>", self.show_context_menu)
            self.text.bind("<Button-3>", self.show_context_menu)
        else:
            self.text.bind("<Button-3>", self.show_context_menu)

    def _bind_keys(self):
        """Bind keyboard accelerators on the Text widget (menu labels are
        only cosmetic).

        Bindings live on the Text *instance*, not ``root.bind_all``. Tk
        dispatches an event through bindtags in order
        ``instance -> class (Text) -> toplevel -> all``; ``bind_all`` installs
        on the ``all`` tag, which runs LAST, so returning ``"break"`` from
        there cannot cancel the built-in Text class action that already ran.
        That made Ctrl/Cmd+V paste twice and Ctrl/Cmd+Z undo two steps.
        Binding on the instance (first in line) lets ``"break"`` actually
        suppress the class default, and also disables Tk's emacs-style class
        bindings (e.g. Ctrl+O inserting a newline, Ctrl+A jumping to line
        start) that would otherwise hijack our accelerators.
        """

        def on(seq, fn):
            def handler(_event):
                fn()
                return "break"
            self.text.bind(seq, handler)

        # File
        on(bind_seq("n"), self.do_new)
        on(bind_seq("o"), self.do_open)
        on(bind_seq("s"), self.do_save)
        on(bind_seq("s", shift=True), self.do_save_as)
        on(bind_seq("p"), self.do_print)
        if not IS_MAC:
            on(bind_seq("q"), self.on_quit)

        # Edit
        on(bind_seq("z"), self.do_undo)
        if IS_MAC:
            on(bind_seq("z", shift=True), self.do_redo)
        else:
            on(bind_seq("y"), self.do_redo)
            on(bind_seq("z", shift=True), self.do_redo)
        on(bind_seq("x"), self.do_cut)
        on(bind_seq("c"), self.do_copy)
        on(bind_seq("v"), self.do_paste)
        self.text.bind("<Delete>", self._on_delete_key)
        on(bind_seq("a"), self.do_select_all)
        on(bind_seq("f"), self.open_find)
        if IS_MAC:
            on(bind_seq("g"), self.find_next)
            on(bind_seq("g", shift=True), self.find_previous)
            on(bind_seq("h", shift=True), self.open_replace)
            on(bind_seq("l"), self.do_goto)
        else:
            on("<F3>", self.find_next)
            on("<Shift-F3>", self.find_previous)
            on(bind_seq("h"), self.open_replace)
            on(bind_seq("g"), self.do_goto)
        on("<F5>", self.insert_datetime)
        if not IS_MAC:
            on("<F1>", self.show_about)

        # View / zoom (bind several keysyms for +/-)
        for seq in ("plus", "equal", "KP_Add"):
            on(bind_seq(seq), self.zoom_in)
        for seq in ("minus", "underscore", "KP_Subtract"):
            on(bind_seq(seq), self.zoom_out)
        on(bind_seq("0"), self.zoom_reset)
        on(bind_seq("d", shift=True), self.toggle_theme)

        # Mouse-wheel zoom
        if IS_MAC:
            self.text.bind("<Command-MouseWheel>", self._on_zoom_wheel)
        else:
            self.text.bind("<Control-MouseWheel>", self._on_zoom_wheel)
            # Linux uses Button-4/5
            self.text.bind("<Control-Button-4>",
                           lambda e: (self.zoom_in(), "break")[1])
            self.text.bind("<Control-Button-5>",
                           lambda e: (self.zoom_out(), "break")[1])

    def _bind_mac_specials(self):
        """Register the standard macOS application-menu commands."""
        if not IS_MAC:
            return
        try:
            self.root.createcommand("tk::mac::Quit", self.on_quit)
        except tk.TclError:
            pass
        try:
            self.root.createcommand("tk::mac::ShowPreferences", self.show_prefs)
        except tk.TclError:
            pass
        try:
            self.root.createcommand("tk::mac::standardAboutPanel",
                                    self.show_about)
        except tk.TclError:
            pass
        try:
            self.root.createcommand("tk::mac::ReopenApplication",
                                    self.root.deiconify)
        except tk.TclError:
            pass

    # -- Dirty / title -----------------------------------------------------
    def on_modified(self, _event=None):
        """Handle the Text <<Modified>> virtual event with recursion guard."""
        if self._modified_guard:
            return
        self.dirty = bool(self.text.edit_modified())
        self.update_title()
        self.update_status()

    def set_modified(self, value):
        """Set the Text modified flag without re-triggering our handler."""
        self._modified_guard = True
        try:
            self.text.edit_modified(value)
        finally:
            self._modified_guard = False
        self.dirty = value
        self.update_title()

    def update_title(self):
        """Refresh the window title and macOS document-modified indicators."""
        name = os.path.basename(self.filename) if self.filename else "Untitled"
        if IS_MAC:
            self.root.title(name)
            try:
                self.root.attributes("-modified", self.dirty)
            except tk.TclError:
                pass
            if self.filename:
                try:
                    self.root.attributes("-titlepath", self.filename)
                except tk.TclError:
                    pass
        else:
            mark = "*" if self.dirty else ""
            self.root.title("{}{} - {}".format(mark, name, APP_NAME))

    # -- Document lifecycle ------------------------------------------------
    def reset_document(self):
        """Reset to a fresh empty document."""
        self._modified_guard = True
        try:
            self.text.delete("1.0", "end")
            self.text.edit_reset()
            self.text.edit_modified(False)
        finally:
            self._modified_guard = False
        self.filename = None
        self.encoding = "utf-8"
        self.eol = DEFAULT_EOL
        self.dirty = False
        self.update_title()
        self.update_status()

    def confirm_discard(self):
        """If dirty, prompt Save/Don't Save/Cancel. Return True to proceed."""
        if not self.dirty:
            return True
        name = os.path.basename(self.filename) if self.filename else "Untitled"
        answer = messagebox.askyesnocancel(
            APP_NAME,
            "Do you want to save changes to {}?".format(name),
            parent=self.root,
        )
        if answer is None:
            return False  # Cancel
        if answer:
            return self.do_save()  # True only if the save actually succeeded
        return True  # Don't Save

    def do_new(self):
        """File > New."""
        if not self.confirm_discard():
            return
        self.reset_document()

    def do_open(self):
        """File > Open."""
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if path:
            self.load_file(os.path.abspath(path))

    def load_file(self, path, allow_missing=False):
        """Load *path* into the editor, detecting encoding and EOL."""
        if not os.path.exists(path):
            if allow_missing:
                # Notepad behavior: treat as a new file with this name.
                self.reset_document()
                self.filename = path
                self.update_title()
                return
            messagebox.showerror(APP_NAME,
                                 "File not found:\n{}".format(path),
                                 parent=self.root)
            return
        try:
            text, enc, eol, fallback_used = load_text(path)
        except OSError as exc:
            messagebox.showerror(APP_NAME,
                                 "Could not open file:\n{}".format(exc),
                                 parent=self.root)
            return

        self._modified_guard = True
        try:
            self.text.delete("1.0", "end")
            self.text.insert("1.0", text)
            self.text.mark_set("insert", "1.0")
            self.text.see("1.0")
            self.text.edit_reset()
            self.text.edit_modified(False)
        finally:
            self._modified_guard = False

        self.filename = path
        self.encoding = enc
        self.eol = eol
        self.dirty = False
        self.push_recent(path)
        self.update_title()
        self.update_status()

        if fallback_used:
            messagebox.showwarning(
                APP_NAME,
                "File is not valid UTF-8; opened as {} with replacement "
                "characters. Saving may alter the original bytes.".format(
                    ENCODING_LABELS.get(enc, enc)
                ),
                parent=self.root,
            )

    def _write_file(self, path, encoding):
        """Encode the buffer with *encoding* and chosen EOL; write bytes."""
        content = self.text.get("1.0", "end-1c")  # drop Tk's trailing newline
        content = content.replace("\n", EOL_SEQUENCES[self.eol])
        data = content.encode(encoding, errors="strict")
        with open(path, "wb") as handle:  # binary -> no newline translation
            handle.write(data)

    def do_save(self):
        """File > Save. Returns True on a successful write."""
        if not self.filename:
            return self.do_save_as()
        try:
            self._write_file(self.filename, self.encoding)
        except (OSError, UnicodeEncodeError) as exc:
            messagebox.showerror(APP_NAME,
                                 "Could not save file:\n{}".format(exc),
                                 parent=self.root)
            return False
        self.set_modified(False)
        self.push_recent(self.filename)
        return True

    def do_save_as(self):
        """File > Save As, offering an encoding choice. Returns True on save."""
        path = filedialog.asksaveasfilename(
            parent=self.root,
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return False
        path = os.path.abspath(path)
        encoding = self._ask_encoding()
        if encoding is None:
            return False
        try:
            self._write_file(path, encoding)
        except (OSError, UnicodeEncodeError) as exc:
            messagebox.showerror(APP_NAME,
                                 "Could not save file:\n{}".format(exc),
                                 parent=self.root)
            return False
        self.filename = path
        self.encoding = encoding
        self.set_modified(False)
        self.push_recent(path)
        self.update_status()
        return True

    def _ask_encoding(self):
        """Prompt for an output encoding; return a codec name or None."""
        dlg = tk.Toplevel(self.root)
        dlg.title("Encoding")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        result = {"enc": None}

        ttk.Label(dlg, text="Save with encoding:", padding=10).pack(anchor="w")
        combo = ttk.Combobox(dlg, state="readonly",
                             values=[label for label, _ in ENCODING_CHOICES])
        # Preselect the current encoding (normalizing codec variants like
        # 'utf-16-le' -> 'utf-16') if it maps to one of the choices.
        current = ENCODING_NORMALIZE.get(self.encoding, self.encoding)
        for i, (_label, enc) in enumerate(ENCODING_CHOICES):
            if enc == current:
                combo.current(i)
                break
        else:
            combo.current(0)
        combo.pack(fill="x", padx=10)

        def confirm():
            idx = combo.current()
            result["enc"] = ENCODING_CHOICES[idx][1]
            dlg.destroy()

        btns = ttk.Frame(dlg, padding=10)
        btns.pack(fill="x")
        ttk.Button(btns, text="OK", command=confirm).pack(side="right", padx=4)
        ttk.Button(btns, text="Cancel", command=dlg.destroy).pack(side="right")

        dlg.bind("<Return>", lambda e: confirm())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        self.style_dialog(dlg)
        dlg.grab_set()
        self.root.wait_window(dlg)
        return result["enc"]

    def do_print(self):
        """Print (Windows shell-print) or explain the limitation elsewhere."""
        if IS_WIN and self.filename and not self.dirty:
            try:
                os.startfile(self.filename, "print")  # type: ignore[attr-defined]
                return
            except OSError as exc:
                messagebox.showerror(APP_NAME,
                                     "Could not print:\n{}".format(exc),
                                     parent=self.root)
                return
        if IS_WIN and self.filename and self.dirty:
            messagebox.showinfo(
                APP_NAME,
                "Please save the file before printing.",
                parent=self.root,
            )
            return
        messagebox.showinfo(
            APP_NAME,
            "Direct printing is not supported on this platform.\n"
            "Use Save As to write the text to a file, then print it from "
            "another application.",
            parent=self.root,
        )

    # -- Recent files ------------------------------------------------------
    def push_recent(self, path):
        """Add *path* to the front of the recent list (deduped, capped)."""
        path = os.path.abspath(path)
        recent = [p for p in self.config.get("recent", []) if p != path]
        recent.insert(0, path)
        self.config["recent"] = recent[:10]
        self.rebuild_recent_menu()

    def rebuild_recent_menu(self):
        """Rebuild the Open Recent submenu, pruning missing files."""
        self.recent_menu.delete(0, "end")
        recent = [p for p in self.config.get("recent", []) if os.path.exists(p)]
        self.config["recent"] = recent
        if not recent:
            self.recent_menu.add_command(label="(No recent files)",
                                         state="disabled")
            return
        for i, path in enumerate(recent, start=1):
            label = "{}  {}".format(i, path)
            self.recent_menu.add_command(
                label=label,
                command=lambda p=path: self.open_recent(p),
            )
        self.recent_menu.add_separator()
        self.recent_menu.add_command(label="Clear Recent",
                                     command=self.clear_recent)

    def open_recent(self, path):
        """Open a file from the recent list, honoring the dirty guard."""
        if not self.confirm_discard():
            return
        self.load_file(path)

    def clear_recent(self):
        """Empty the recent-files list."""
        self.config["recent"] = []
        self.rebuild_recent_menu()

    # -- Edit operations ---------------------------------------------------
    def do_undo(self):
        try:
            self.text.edit_undo()
        except tk.TclError:
            pass
        self.update_status()

    def do_redo(self):
        try:
            self.text.edit_redo()
        except tk.TclError:
            pass
        self.update_status()

    def do_copy(self):
        """Copy the selection to the clipboard (no native event needed)."""
        if self.text.tag_ranges("sel"):
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(
                    self.text.get("sel.first", "sel.last"))
            except tk.TclError:
                pass

    def do_cut(self):
        """Cut the selection to the clipboard as a single undo unit."""
        if self.text.tag_ranges("sel"):
            self.do_copy()
            self.text.edit_separator()
            self.text.delete("sel.first", "sel.last")
        self.update_status()

    def do_paste(self):
        """Custom paste: replace the selection so text is not duplicated."""
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            return  # empty / non-text clipboard
        self.text.edit_separator()
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", clip)
        self.text.edit_separator()
        self.text.see("insert")
        self.update_status()

    def _on_delete_key(self, _event):
        """Handle the Del key: delete selection or the forward character."""
        self.do_delete()
        return "break"

    def do_delete(self):
        """Delete the selection, else the character right of the cursor."""
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        else:
            self.text.delete("insert")
        self.update_status()

    def do_select_all(self):
        """Select the whole buffer and place the cursor at the start."""
        self.text.tag_add("sel", "1.0", "end-1c")
        self.text.mark_set("insert", "1.0")
        self.text.see("insert")

    def insert_datetime(self):
        """Insert the current time/date at the cursor (F5, like Notepad)."""
        stamp = datetime.now().strftime("%I:%M %p %m/%d/%Y")
        self.text.edit_separator()
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", stamp)
        self.text.edit_separator()
        self.update_status()

    # -- Find / Replace ----------------------------------------------------
    def open_find(self):
        self._open_find_dialog(replace_mode=False)

    def open_replace(self):
        self._open_find_dialog(replace_mode=True)

    def _open_find_dialog(self, replace_mode):
        sel = self.text.tag_ranges("sel")
        if sel:
            self.last_query = self.text.get("sel.first", "sel.last")
        if self.find_dialog is not None and self.find_dialog.winfo_exists():
            if self.find_dialog.replace_mode == replace_mode:
                self.find_dialog.lift()
                self.find_dialog.find_entry.focus_set()
                return
            self.find_dialog.close()
        self.find_dialog = FindReplaceDialog(self, replace_mode=replace_mode)

    def find_next(self):
        if not self.last_query:
            self.open_find()
            return
        self.do_find(self.last_query, backwards=False, announce=True)

    def find_previous(self):
        if not self.last_query:
            self.open_find()
            return
        self.do_find(self.last_query, backwards=True, announce=True)

    def do_find(self, query, backwards=False, announce=False):
        """Search for *query* and select the next match. Returns bool found."""
        if not query:
            return False
        self.text.tag_remove("found", "1.0", "end")
        nocase = not self.find_match_case

        if backwards:
            start = self.text.index("insert")
            if self.text.tag_ranges("sel"):
                start = self.text.index("sel.first")
            stop = "1.0"
        else:
            start = self.text.index("insert")
            if self.text.tag_ranges("sel"):
                start = self.text.index("sel.last")
            stop = "end"

        count = tk.IntVar()
        pos = self.text.search(query, start, stopindex=stop, nocase=nocase,
                               backwards=backwards, count=count)
        if not pos and self.find_wrap:
            wrap_start = "end" if backwards else "1.0"
            pos = self.text.search(query, wrap_start, stopindex=start,
                                   nocase=nocase, backwards=backwards,
                                   count=count)
        if not pos:
            if announce:
                messagebox.showinfo(APP_NAME,
                                    'Cannot find "{}"'.format(query),
                                    parent=self.find_dialog or self.root)
            return False

        length = count.get()
        end = "{}+{}c".format(pos, length)
        self.text.tag_remove("sel", "1.0", "end")
        self.text.tag_add("sel", pos, end)
        self.text.tag_add("found", pos, end)
        self.text.mark_set("insert", end if not backwards else pos)
        self.text.see(pos)
        return True

    def do_replace_one(self, query, replacement):
        """Replace the current selection if it matches, then find next."""
        if not query:
            return
        nocase = not self.find_match_case
        if self.text.tag_ranges("sel"):
            selected = self.text.get("sel.first", "sel.last")
            match = (selected.lower() == query.lower()) if nocase \
                else (selected == query)
            if match:
                self.text.edit_separator()
                self.text.delete("sel.first", "sel.last")
                self.text.insert("insert", replacement)
                self.text.edit_separator()
                self.update_status()
        self.do_find(query, backwards=False, announce=True)

    def do_replace_all(self, query, replacement):
        """Replace every occurrence in one undo unit; report the count."""
        if not query:
            return
        nocase = not self.find_match_case
        self.text.tag_remove("found", "1.0", "end")
        self.text.edit_separator()
        count = 0
        start = "1.0"
        match_len = tk.IntVar()
        while True:
            pos = self.text.search(query, start, stopindex="end",
                                   nocase=nocase, count=match_len)
            if not pos:
                break
            length = match_len.get()
            if length == 0:
                break
            end = "{}+{}c".format(pos, length)
            self.text.delete(pos, end)
            self.text.insert(pos, replacement)
            # Advance past the inserted text to avoid re-matching it.
            start = "{}+{}c".format(pos, len(replacement))
            count += 1
        self.text.edit_separator()
        self.update_status()
        messagebox.showinfo(APP_NAME,
                            "Replaced {} occurrence(s).".format(count),
                            parent=self.find_dialog or self.root)

    def do_goto(self):
        """Go To Line dialog (validated against the document length)."""
        last_line = int(self.text.index("end-1c").split(".")[0])
        line = simpledialog.askinteger(
            "Go To Line",
            "Line number (1-{}):".format(last_line),
            parent=self.root,
            minvalue=1,
            maxvalue=last_line,
        )
        if line is None:
            return
        index = "{}.0".format(line)
        self.text.mark_set("insert", index)
        self.text.see(index)
        self.text.focus_set()
        self.update_status()

    # -- Format ------------------------------------------------------------
    def toggle_wrap(self):
        self.apply_wrap()

    def apply_wrap(self):
        """Apply the word-wrap setting and show/hide the horizontal scrollbar."""
        if self.wrap_on.get():
            self.text.configure(wrap="word")
            self.hscroll.grid_forget()
        else:
            self.text.configure(wrap="none")
            self.hscroll.grid(row=1, column=0, sticky="we")

    def apply_tabs(self):
        """Set the tab stop to four character widths of the current font.

        Tk's ``tabs`` option treats a bare unit like ``"4c"`` as a physical
        distance (4 cm!), not character columns. Measuring the font keeps a
        tab ~4 characters wide and makes it scale with zoom.
        """
        try:
            width = self.editor_font.measure("    ")
            if width > 0:
                self.text.configure(tabs=(width,))
        except tk.TclError:
            pass

    def open_font(self):
        FontDialog(self)

    def apply_font(self, family, size):
        """Configure the shared editor font and persist family/size."""
        size = clamp_size(size, self.base_size)
        self.editor_font.configure(family=family, size=size)
        self.base_size = size
        self.apply_tabs()
        self.update_status()

    # -- View / zoom -------------------------------------------------------
    def _set_size(self, size):
        size = clamp_size(size, self.base_size)
        self.editor_font.configure(size=size)
        self.apply_tabs()
        self.update_status()

    def zoom_in(self):
        self._set_size(self.editor_font.cget("size") + 1)

    def zoom_out(self):
        self._set_size(self.editor_font.cget("size") - 1)

    def zoom_reset(self):
        self._set_size(self.base_size)

    def _on_zoom_wheel(self, event):
        """Ctrl/Cmd + mouse wheel zoom (normalize delta sign across OSes)."""
        step = 1 if event.delta > 0 else -1
        self._set_size(self.editor_font.cget("size") + step)
        return "break"

    def toggle_status(self):
        self.apply_status_visibility()

    def apply_status_visibility(self):
        """Pack or forget the status bar based on the toggle."""
        if self.status_on.get():
            self.status.pack(side="bottom", fill="x")
        else:
            self.status.pack_forget()

    # -- Theme -------------------------------------------------------------
    def palette(self):
        """Return the active color palette."""
        return DARK if self.dark_on.get() else LIGHT

    def toggle_theme(self):
        self.apply_theme()

    def style_dialog(self, win):
        """Tint a Toplevel dialog's own background to match the palette.

        ttk child widgets follow the ttk style configured in
        :meth:`_apply_ttk_theme`; this handles the bare Toplevel itself.
        """
        try:
            win.configure(bg=self.palette()["status_bg"])
        except tk.TclError:
            pass

    def _apply_ttk_theme(self, pal):
        """Recolor ttk widgets so the dialogs follow dark/light mode.

        The native themes (``vista`` on Windows, ``aqua`` on macOS) ignore
        background/foreground overrides, so dark mode switches to ``clam``
        (which honors them) and restores the native theme in light mode.
        """
        dark = self.dark_on.get()
        try:
            self.style.theme_use("clam" if dark else self._default_theme)
        except tk.TclError:
            pass
        if not dark:
            return  # native light theme: leave default colors alone
        fg = pal["fg"]
        panel = pal["status_bg"]
        field = pal["bg"]
        try:
            for name in ("TFrame", "TLabelframe"):
                self.style.configure(name, background=panel)
            for name in ("TLabel", "TLabelframe.Label", "TCheckbutton",
                         "TRadiobutton"):
                self.style.configure(name, background=panel, foreground=fg)
            self.style.configure("TButton", background=pal["menu_bg"],
                                 foreground=fg)
            self.style.map("TButton",
                           background=[("active", pal["sel_bg"])],
                           foreground=[("active", pal["sel_fg"])])
            for name in ("TEntry", "TCombobox", "TSpinbox"):
                self.style.configure(name, fieldbackground=field,
                                     foreground=fg, insertcolor=pal["caret"])
            self.style.map("TCombobox",
                           fieldbackground=[("readonly", field)],
                           foreground=[("readonly", fg)])
        except tk.TclError:
            pass

    def apply_theme(self):
        """Apply the light/dark palette to the text area, status bar, menus."""
        pal = DARK if self.dark_on.get() else LIGHT
        self.root.configure(bg=pal["bg"])
        self.main.configure(bg=pal["bg"])
        self.text.configure(
            bg=pal["bg"],
            fg=pal["fg"],
            insertbackground=pal["caret"],
            selectbackground=pal["sel_bg"],
            selectforeground=pal["sel_fg"],
        )
        self.text.tag_configure("found", background=pal["found"])

        self.status.configure(bg=pal["status_bg"])
        for lbl in (self.pos_label, self.count_label, self.zoom_label,
                    self.enc_label, self.eol_label):
            lbl.configure(bg=pal["status_bg"], fg=pal["status_fg"])

        # Menu colors are honored on Windows/Linux; macOS ignores them.
        if not IS_MAC:
            for menu in (self.menubar, self.file_menu, self.edit_menu,
                         self.format_menu, self.view_menu, self.recent_menu,
                         self.ctx_menu):
                try:
                    menu.configure(bg=pal["menu_bg"], fg=pal["menu_fg"],
                                   activebackground=pal["sel_bg"],
                                   activeforeground=pal["sel_fg"])
                except tk.TclError:
                    pass
            if hasattr(self, "help_menu"):
                try:
                    self.help_menu.configure(bg=pal["menu_bg"],
                                             fg=pal["menu_fg"])
                except tk.TclError:
                    pass

        # ttk dialogs / scrollbars.
        self._apply_ttk_theme(pal)
        if self.find_dialog is not None and self.find_dialog.winfo_exists():
            self.find_dialog.apply_palette(pal)

    # -- Menu state --------------------------------------------------------
    def _can(self, what):
        """Return whether the Text widget reports it ``canundo``/``canredo``.

        ``edit canundo``/``canredo`` exist in recent Tk; if unsupported, fall
        back to leaving the item enabled.
        """
        try:
            return bool(self.text.tk.getboolean(self.text.edit(what)))
        except tk.TclError:
            return True

    def _sync_edit_menu(self):
        """Grey out Edit-menu items that are currently unavailable."""
        sel_state = "normal" if self.text.tag_ranges("sel") else "disabled"
        try:
            self.root.clipboard_get()
            paste_state = "normal"
        except tk.TclError:
            paste_state = "disabled"
        states = {
            "Cut": sel_state,
            "Copy": sel_state,
            "Delete": sel_state,
            "Paste": paste_state,
            "Undo": "normal" if self._can("canundo") else "disabled",
            "Redo": "normal" if self._can("canredo") else "disabled",
        }
        for label, state in states.items():
            try:
                self.edit_menu.entryconfig(label, state=state)
            except tk.TclError:
                pass

    # -- Context menu ------------------------------------------------------
    def show_context_menu(self, event):
        """Pop up the right-click menu, enabling items by selection state."""
        has_sel = bool(self.text.tag_ranges("sel"))
        state = "normal" if has_sel else "disabled"
        self.ctx_menu.entryconfig("Cut", state=state)
        self.ctx_menu.entryconfig("Copy", state=state)
        self.ctx_menu.entryconfig("Delete", state=state)
        try:
            self.ctx_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.ctx_menu.grab_release()
        return "break"

    # -- Status bar --------------------------------------------------------
    def update_status(self):
        """Refresh line/col, character count, zoom %, encoding and EOL."""
        if not self.status_on.get():
            return
        try:
            index = self.text.index("insert")
            line, col0 = index.split(".")
            col = int(col0) + 1
        except (tk.TclError, ValueError):
            line, col = "1", 1
        self.pos_label.configure(text="Ln {}, Col {}".format(line, col))

        char_count = len(self.text.get("1.0", "end-1c"))
        self.count_label.configure(text="{} chars".format(char_count))

        zoom_pct = int(round(self.editor_font.cget("size") / self.base_size * 100))
        self.zoom_label.configure(text="{}%".format(zoom_pct))

        self.enc_label.configure(
            text=ENCODING_LABELS.get(self.encoding, self.encoding))
        self.eol_label.configure(text=EOL_LABELS.get(self.eol, self.eol))

    # -- Help / mac specials ----------------------------------------------
    def show_about(self):
        """Show the About dialog."""
        messagebox.showinfo(
            "About " + APP_NAME,
            "{name} {ver}\n\n"
            "A cross-platform Notepad-like editor.\n"
            "Python {py}\nTk {tk}\n\n"
            "Standard library only. MIT-style; no warranty.".format(
                name=APP_NAME,
                ver=APP_VERSION,
                py=sys.version.split()[0],
                tk=tk.TkVersion,
            ),
            parent=self.root,
        )

    def show_prefs(self):
        """macOS Preferences handler (kept minimal)."""
        messagebox.showinfo(
            APP_NAME,
            "Preferences are available under the Format and View menus.",
            parent=self.root,
        )

    # -- Quit --------------------------------------------------------------
    def persist_config(self):
        """Snapshot UI state into the config dict and write it to disk."""
        self.config["font_family"] = self.editor_font.cget("family")
        self.config["font_size"] = self.editor_font.cget("size")
        self.config["base_size"] = self.base_size
        self.config["wrap"] = self.wrap_on.get()
        self.config["dark"] = self.dark_on.get()
        self.config["show_status"] = self.status_on.get()
        try:
            self.config["geometry"] = self.root.geometry()
        except tk.TclError:
            pass
        save_config(self.config)

    def on_quit(self):
        """Single quit handler routed from the X button, Cmd+Q and Exit."""
        if not self.confirm_discard():
            return
        self.persist_config()
        self.root.destroy()


def configure_dpi():
    """Make the process DPI-aware on Windows (before Tk() is created)."""
    if IS_WIN:
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - best effort, never fatal
            pass


def main():
    """Entry point: parse argv[1] as an optional file path and run the GUI."""
    configure_dpi()
    root = tk.Tk()

    # Tk scaling: only adjust on Windows; macOS Retina is handled by the OS.
    if IS_WIN:
        try:
            dpi = root.winfo_fpixels("1i")
            root.tk.call("tk", "scaling", dpi / 72.0)
        except tk.TclError:
            pass

    root.geometry("800x600")
    root.minsize(320, 200)

    open_path = sys.argv[1] if len(sys.argv) > 1 else None
    App(root, open_path=open_path)
    root.mainloop()


if __name__ == "__main__":
    main()
