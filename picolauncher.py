import os
import subprocess
import sys
import time
import ctypes
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

EMU_EXE = os.path.join(BASE_DIR, "PicoDrive.exe")
ROM_ROOT = os.path.join(BASE_DIR, "rom")

# Supported ROM extensions
CUE_EXT = ".cue"
CART_EXTS = (
    ".bin", ".32x", ".md", ".smd", ".gen", ".68k",
    ".sms", ".iso", ".chd", ".zip",
)
ALL_ROM_EXTS = (CUE_EXT,) + CART_EXTS

# Backward compatibility for older Pillow versions
try:
    RESAMPLE = Image.Resampling.LANCZOS
except AttributeError:
    RESAMPLE = Image.LANCZOS

# Original poster aspect ratio (376x531)
RAW_POSTER_W = 376
RAW_POSTER_H = 531

# Dual-poster dimensions on Page 1
HERO_SCALE = 0.72
HERO_W = int(RAW_POSTER_W * HERO_SCALE)
HERO_H = int(RAW_POSTER_H * HERO_SCALE)

# List view poster preview dimensions on Page 2+
LIST_SCALE = 0.68
LIST_W = int(RAW_POSTER_W * LIST_SCALE)
LIST_H = int(RAW_POSTER_H * LIST_SCALE)

HOTKEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]

# ===== Xbox 360 Controller (XInput) Support via built-in ctypes =====
XI_DPAD_UP = 0x0001
XI_DPAD_DOWN = 0x0002
XI_DPAD_LEFT = 0x0004
XI_DPAD_RIGHT = 0x0008
XI_START = 0x0010
XI_LB = 0x0100
XI_RB = 0x0200
XI_A = 0x1000

STICK_THRESHOLD = 16000
TRIGGER_THRESHOLD = 128


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", ctypes.c_uint32),
        ("Gamepad", XINPUT_GAMEPAD),
    ]


def _load_xinput():
    if os.name != "nt":
        return None
    for dll in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            lib = ctypes.windll.LoadLibrary(dll)
            lib.XInputGetState.argtypes = [ctypes.c_uint32, ctypes.POINTER(XINPUT_STATE)]
            lib.XInputGetState.restype = ctypes.c_uint32
            return lib
        except (OSError, AttributeError):
            continue
    return None


XINPUT = _load_xinput()


def read_pad_actions(user_index):
    """Return a set of currently pressed actions; return None if controller is disconnected."""
    if XINPUT is None:
        return None
    state = XINPUT_STATE()
    if XINPUT.XInputGetState(user_index, ctypes.byref(state)) != 0:
        return None

    pad = state.Gamepad
    b = pad.wButtons
    actions = set()

    # D-Pad / Left Stick: Up/Left = prev; Down/Right = next
    if b & (XI_DPAD_UP | XI_DPAD_LEFT) or pad.sThumbLY > STICK_THRESHOLD or pad.sThumbLX < -STICK_THRESHOLD:
        actions.add("prev")
    if b & (XI_DPAD_DOWN | XI_DPAD_RIGHT) or pad.sThumbLY < -STICK_THRESHOLD or pad.sThumbLX > STICK_THRESHOLD:
        actions.add("next")

    # LB / LT = previous page; RB / RT = next page
    if b & XI_LB or pad.bLeftTrigger > TRIGGER_THRESHOLD:
        actions.add("page_prev")
    if b & XI_RB or pad.bRightTrigger > TRIGGER_THRESHOLD:
        actions.add("page_next")

    # A / Start = launch game
    if b & (XI_A | XI_START):
        actions.add("launch")

    return actions


def read_text_auto(file_path):
    for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def ensure_and_parse_ini(ini_path, default_title):
    """Create ini if missing; parse title/tittle, Rank (1~3), and Description."""
    if not os.path.exists(ini_path):
        try:
            os.makedirs(os.path.dirname(ini_path), exist_ok=True)
            with open(ini_path, "w", encoding="utf-8-sig") as f:
                f.write(f"title:{default_title}\nRank:\nDescription:\n")
        except OSError:
            pass
        return default_title, None, ""

    raw = read_text_auto(ini_path)
    title = default_title
    rank = None
    desc_lines = []
    in_desc = False

    for line in raw.splitlines():
        stripped = line.strip()
        lower = stripped.lower()
        if lower.startswith("tittle:") or lower.startswith("title:"):
            val = stripped.split(":", 1)[1].strip()
            if val:
                title = val
            in_desc = False
        elif lower.startswith(("rank:", "priority:", "order:")):
            val = stripped.split(":", 1)[1].strip()
            if val.isdigit():
                num = int(val)
                if 1 <= num <= 3:
                    rank = num
            in_desc = False
        elif lower.startswith("description:"):
            val = stripped.split(":", 1)[1].strip()
            if val:
                desc_lines.append(val)
            in_desc = True
        elif in_desc:
            desc_lines.append(line.rstrip())

    desc = "\n".join(desc_lines).strip()
    return title, rank, desc


def clear_duplicate_rank_in_ini(ini_path):
    """Clear duplicate Rank (or legacy priority/order) value in the ini file."""
    if not os.path.exists(ini_path):
        return
    try:
        raw = read_text_auto(ini_path)
        lines = raw.splitlines()
        new_lines = []
        replaced = False

        for line in lines:
            stripped = line.strip()
            lower = stripped.lower()
            if lower.startswith(("rank:", "priority:", "order:")):
                prefix = line.split(":", 1)[0]
                new_lines.append(f"{prefix}:")
                replaced = True
            else:
                new_lines.append(line)

        if not replaced:
            new_lines.insert(1, "Rank:")

        content = "\n".join(new_lines)
        if raw.endswith("\n") or raw.endswith("\r\n"):
            content += "\n"

        with open(ini_path, "w", encoding="utf-8-sig") as f:
            f.write(content)
    except OSError:
        pass


def find_rom_in_dir(folder_path):
    """Search subdirectory: prioritize .cue, then other supported ROM extensions."""
    try:
        entries = sorted(os.listdir(folder_path), key=lambda s: s.lower())
    except OSError:
        return None

    files = [
        os.path.join(folder_path, n)
        for n in entries
        if os.path.isfile(os.path.join(folder_path, n))
    ]

    for full in files:
        if os.path.splitext(full)[1].lower() == CUE_EXT:
            return full
    for ext in CART_EXTS:
        for full in files:
            if os.path.splitext(full)[1].lower() == ext:
                return full
    return None


def make_rom_arg(full_path):
    rel = os.path.relpath(full_path, BASE_DIR)
    return rel if rel.startswith(".") else os.path.join(".", rel)


def make_game(title, rank, ini_path, rom_path, image, desc):
    return {
        "title": title,
        "rank": rank,
        "ini_path": ini_path,
        "rom_name": os.path.basename(rom_path),
        "rom_path": rom_path,
        "rom_arg": make_rom_arg(rom_path),
        "image": image,
        "desc": desc,
    }


def build_pages():
    """
    Sorting logic:
    1. Games with Rank 1, 2, 3 are pinned at the front (Rank 1 & 2 on Hero Page, Rank 3 at [1] on Page 2).
       Duplicate Ranks (1~3) are automatically cleared from later-discovered ini files.
    2. Remaining games: ROM subdirectories first -> root directory ROM files second.
    """
    os.makedirs(ROM_ROOT, exist_ok=True)

    dir_games = []
    direct_games = []

    entries = sorted(os.listdir(ROM_ROOT), key=lambda s: s.lower())

    # 1. Scan subdirectories under rom/ (poster and ini match the ROM filename stem, e.g., *.cue -> *.jpg / *.ini)
    for name in entries:
        full_dir = os.path.join(ROM_ROOT, name)
        if os.path.isdir(full_dir):
            rom_path = find_rom_in_dir(full_dir)
            if rom_path:
                rom_stem = os.path.splitext(os.path.basename(rom_path))[0]
                ini_path = os.path.join(full_dir, f"{rom_stem}.ini")
                poster_path = os.path.join(full_dir, f"{rom_stem}.jpg")
                title, rank, desc = ensure_and_parse_ini(ini_path, rom_stem)
                dir_games.append(make_game(title, rank, ini_path, rom_path, poster_path, desc))

    # 2. Scan ROM files directly inside rom/
    root_files = [
        n for n in entries
        if os.path.isfile(os.path.join(ROM_ROOT, n))
        and os.path.splitext(n)[1].lower() in ALL_ROM_EXTS
    ]

    # Count matching stems to avoid collision between foo.bin and foo.32x
    stem_count = {}
    cue_stems = set()
    for n in root_files:
        stem, ext = os.path.splitext(n)
        key = stem.lower()
        stem_count[key] = stem_count.get(key, 0) + 1
        if ext.lower() == CUE_EXT:
            cue_stems.add(key)

    for n in root_files:
        stem, ext = os.path.splitext(n)
        key = stem.lower()

        # Skip companion .bin when a matching .cue exists
        if ext.lower() == ".bin" and key in cue_stems:
            continue

        full_file = os.path.join(ROM_ROOT, n)
        if stem_count[key] > 1:
            ini_path = os.path.join(ROM_ROOT, f"{n}.ini")
            poster_path = os.path.join(ROM_ROOT, f"{n}.jpg")
            default_title = n
        else:
            ini_path = os.path.join(ROM_ROOT, f"{stem}.ini")
            poster_path = os.path.join(ROM_ROOT, f"{stem}.jpg")
            default_title = stem

        title, rank, desc = ensure_and_parse_ini(ini_path, default_title)
        direct_games.append(make_game(title, rank, ini_path, full_file, poster_path, desc))

    all_candidates = dir_games + direct_games

    # Deduplicate Rank 1~3: keep the first occurrence and clear subsequent duplicates
    seen_ranks = set()
    for game in all_candidates:
        r = game["rank"]
        if r in (1, 2, 3):
            if r in seen_ranks:
                game["rank"] = None
                clear_duplicate_rank_in_ini(game["ini_path"])
            else:
                seen_ranks.add(r)

    pinned_games = [g for g in all_candidates if g["rank"] in (1, 2, 3)]
    pinned_games.sort(key=lambda g: g["rank"])

    pinned_paths = {g["rom_path"] for g in pinned_games}
    normal_games = [g for g in all_candidates if g["rom_path"] not in pinned_paths]

    final_ordered = pinned_games + normal_games

    hero_games = final_ordered[:2]
    rest_games = final_ordered[2:]

    pages = [{"mode": "hero", "games": hero_games}]
    for i in range(0, len(rest_games), 10):
        pages.append({"mode": "list", "games": rest_games[i : i + 10]})

    return pages


class MultiPagePicoLauncher:
    def __init__(self, root):
        self.root = root
        self.root.title("PicoDrive Multi-Page Launcher")
        self.root.geometry("920x660")
        self.root.configure(bg="#12151B")
        self.root.resizable(False, False)

        self.pages = build_pages()
        self.page_idx = 0
        self.selected = 0
        self.photo_cache = {}

        self.hero_cards = []
        self.hero_desc_text = None
        self.list_rows = []
        self.list_poster_lbl = None
        self.list_desc_text = None

        self._build_shell()
        self._bind_keys()
        self._render_page()
        self._init_gamepad()

    def _build_shell(self):
        header = tk.Frame(self.root, bg="#1A1F28", height=52)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        self.header_title = tk.Label(
            header,
            text="PicoDrive",
            font=("Segoe UI", 15, "bold"),
            fg="#F5B041",
            bg="#1A1F28",
        )
        self.header_title.pack(side=tk.LEFT, padx=22)

        nav_box = tk.Frame(header, bg="#1A1F28")
        nav_box.pack(side=tk.RIGHT, padx=18)

        tk.Button(
            nav_box,
            text="◀ PgUp",
            font=("Consolas", 9, "bold"),
            fg="#E6EDF3",
            bg="#283244",
            activebackground="#36435A",
            bd=0,
            padx=10,
            pady=4,
            cursor="hand2",
            takefocus=0,
            command=lambda: self._change_page(-1),
        ).pack(side=tk.LEFT, padx=4)

        self.page_lbl = tk.Label(
            nav_box,
            text="Page 1 / 1",
            font=("Consolas", 11, "bold"),
            fg="#F5B041",
            bg="#1A1F28",
            width=11,
        )
        self.page_lbl.pack(side=tk.LEFT, padx=4)

        tk.Button(
            nav_box,
            text="PgDn ▶",
            font=("Consolas", 9, "bold"),
            fg="#E6EDF3",
            bg="#283244",
            activebackground="#36435A",
            bd=0,
            padx=10,
            pady=4,
            cursor="hand2",
            takefocus=0,
            command=lambda: self._change_page(1),
        ).pack(side=tk.LEFT, padx=4)

        self.content_area = tk.Frame(self.root, bg="#12151B")
        self.content_area.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        footer = tk.Frame(self.root, bg="#12151B")
        footer.pack(fill=tk.X, padx=22, pady=(0, 12))

        self.hint_lbl = tk.Label(
            footer,
            text="",
            justify=tk.LEFT,
            font=("Segoe UI", 9),
            fg="#8B949E",
            bg="#12151B",
        )
        self.hint_lbl.pack(side=tk.LEFT, pady=4)

        tk.Button(
            footer,
            text="Launch Game",
            font=("Segoe UI", 11, "bold"),
            fg="#12151B",
            bg="#F5B041",
            activebackground="#F8C471",
            bd=0,
            padx=22,
            pady=4,
            cursor="hand2",
            takefocus=0,
            command=lambda: self._launch(self.selected),
        ).pack(side=tk.RIGHT)

    def _get_photo(self, path, w, h):
        key = (path, w, h)
        if key in self.photo_cache:
            return self.photo_cache[key]
        if not os.path.exists(path):
            return None
        try:
            img = Image.open(path)
            resized = img.resize((w, h), RESAMPLE)
            photo = ImageTk.PhotoImage(resized)
            self.photo_cache[key] = photo
            return photo
        except Exception:
            return None

    def _clear_content(self):
        for child in self.content_area.winfo_children():
            child.destroy()
        self.hero_cards = []
        self.hero_desc_text = None
        self.list_rows = []
        self.list_poster_lbl = None
        self.list_desc_text = None

    def _render_page(self):
        self._clear_content()
        total_pages = len(self.pages)
        page_data = self.pages[self.page_idx]
        games = page_data["games"]
        self.selected = 0

        self.page_lbl.configure(text=f"Page {self.page_idx + 1} / {total_pages}")

        if page_data["mode"] == "hero":
            self.hint_lbl.configure(
                text="Keys [1 / 2] Launch   |   [←/→] Select + [Enter] Launch   |   [PgUp / PgDn] Page   |   [Esc] Exit\nGamepad: [D-Pad / L-Stick] Select   |   [A / Start] Launch   |   [LB / RB] Page"
            )
            self._build_hero_view(games)
        else:
            self.hint_lbl.configure(
                text="Keys [1-0] Launch   |   [↑/↓] Select + [Enter] Launch   |   [PgUp / PgDn] Page   |   [Esc] Exit\nGamepad: [D-Pad / L-Stick] Select   |   [A / Start] Launch   |   [LB / RB] Page"
            )
            self._build_list_view(games)

        if games:
            self._refresh_selection()

    def _build_hero_view(self, games):
        if not games:
            tk.Label(
                self.content_area,
                text="No playable ROM files found in the rom\\ directory.\nPress Page Down to switch pages.",
                font=("Segoe UI", 11),
                fg="#8B949E",
                bg="#12151B",
            ).pack(expand=True)
            return

        cards_wrap = tk.Frame(self.content_area, bg="#12151B")
        cards_wrap.pack(pady=(2, 8))

        for idx, game in enumerate(games):
            card = tk.Frame(
                cards_wrap,
                bg="#1E242E",
                highlightthickness=3,
                highlightbackground="#2E3644",
                cursor="hand2",
            )
            card.grid(row=0, column=idx, padx=24, sticky="n")

            img_box = tk.Frame(card, bg="#0D1015", width=HERO_W, height=HERO_H)
            img_box.pack(padx=0, pady=(0, 6))
            img_box.pack_propagate(False)

            img_lbl = tk.Label(img_box, bg="#0D1015", bd=0)
            img_lbl.pack(fill=tk.BOTH, expand=True)
            photo = self._get_photo(game["image"], HERO_W, HERO_H)
            if photo:
                img_lbl.configure(image=photo)
            else:
                img_lbl.configure(
                    text=f"No Poster Image\n{os.path.basename(game['image'])}",
                    font=("Segoe UI", 10),
                    fg="#8B949E",
                )

            title_lbl = tk.Label(
                card,
                text=f"[{idx + 1}] {game['title']}",
                font=("Segoe UI", 12, "bold"),
                fg="#FFFFFF",
                bg="#1E242E",
            )
            title_lbl.pack(pady=(1, 1), padx=8)

            sub_lbl = tk.Label(
                card,
                text=game["rom_name"],
                font=("Consolas", 9),
                fg="#9AA5B4",
                bg="#1E242E",
            )
            sub_lbl.pack(pady=(0, 6), padx=8)

            for w in (card, img_box, img_lbl, title_lbl, sub_lbl):
                w.bind("<Button-1>", lambda e, i=idx: self._select(i))
                w.bind("<Double-Button-1>", lambda e, i=idx: self._launch(i))

            self.hero_cards.append((card, [title_lbl, sub_lbl]))

        desc_frame = tk.Frame(self.content_area, bg="#181D26", bd=1, relief=tk.SOLID)
        desc_frame.pack(fill=tk.BOTH, expand=True, padx=46, pady=(2, 0))

        self.hero_desc_text = tk.Text(
            desc_frame,
            font=("Segoe UI", 10),
            fg="#E6EDF3",
            bg="#181D26",
            wrap=tk.WORD,
            bd=0,
            padx=14,
            pady=8,
            spacing2=3,
            takefocus=0,
            state=tk.DISABLED,
        )
        self.hero_desc_text.pack(fill=tk.BOTH, expand=True)

    def _build_list_view(self, games):
        left_panel = tk.Frame(self.content_area, bg="#181D26", width=440, bd=1, relief=tk.SOLID)
        left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 14))
        left_panel.pack_propagate(False)

        tk.Label(
            left_panel,
            text=f"GAME LIST  (Page {self.page_idx + 1} / {len(self.pages)})",
            font=("Consolas", 10, "bold"),
            fg="#8B949E",
            bg="#181D26",
            anchor="w",
        ).pack(fill=tk.X, padx=14, pady=(8, 4))

        for idx, game in enumerate(games):
            key_label = HOTKEYS[idx]
            row = tk.Frame(
                left_panel,
                bg="#181D26",
                cursor="hand2",
                highlightthickness=1,
                highlightbackground="#252C3A",
            )
            row.pack(fill=tk.X, padx=10, pady=2)

            num_lbl = tk.Label(
                row,
                text=f"[{key_label}]",
                font=("Consolas", 11, "bold"),
                fg="#F5B041",
                bg="#181D26",
                width=4,
            )
            num_lbl.pack(side=tk.LEFT, padx=(6, 4), pady=4)

            txt_box = tk.Frame(row, bg="#181D26")
            txt_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=3)

            title_lbl = tk.Label(
                txt_box,
                text=f"{game['title']}",
                font=("Segoe UI", 10, "bold"),
                fg="#E6EDF3",
                bg="#181D26",
                anchor="w",
            )
            title_lbl.pack(fill=tk.X)

            sub_lbl = tk.Label(
                txt_box,
                text=game["rom_name"],
                font=("Consolas", 8),
                fg="#8B949E",
                bg="#181D26",
                anchor="w",
            )
            sub_lbl.pack(fill=tk.X)

            for w in (row, num_lbl, txt_box, title_lbl, sub_lbl):
                w.bind("<Button-1>", lambda e, i=idx: self._select(i))
                w.bind("<Double-Button-1>", lambda e, i=idx: self._launch(i))

            self.list_rows.append((row, [num_lbl, txt_box, title_lbl, sub_lbl]))

        right_panel = tk.Frame(self.content_area, bg="#181D26", bd=1, relief=tk.SOLID)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        poster_wrap = tk.Frame(right_panel, bg="#0D1015", width=LIST_W, height=LIST_H)
        poster_wrap.pack(pady=(12, 8))
        poster_wrap.pack_propagate(False)

        self.list_poster_lbl = tk.Label(poster_wrap, bg="#0D1015", bd=0)
        self.list_poster_lbl.pack(fill=tk.BOTH, expand=True)
        self.list_poster_lbl.bind("<Double-Button-1>", lambda e: self._launch(self.selected))

        self.list_desc_text = tk.Text(
            right_panel,
            font=("Segoe UI", 10),
            fg="#E6EDF3",
            bg="#181D26",
            wrap=tk.WORD,
            bd=0,
            padx=14,
            pady=6,
            spacing2=3,
            takefocus=0,
            state=tk.DISABLED,
        )
        self.list_desc_text.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 8))

    def _bind_keys(self):
        self.root.bind("<Prior>", lambda e: self._change_page(-1))  # Page Up
        self.root.bind("<Next>", lambda e: self._change_page(1))    # Page Down
        self.root.bind("<Left>", lambda e: self._move(-1))
        self.root.bind("<Right>", lambda e: self._move(1))
        self.root.bind("<Up>", lambda e: self._move(-1))
        self.root.bind("<Down>", lambda e: self._move(1))
        for idx, key in enumerate(HOTKEYS):
            self.root.bind(key, lambda e, i=idx: self._hotkey_launch(i))
        self.root.bind("<Return>", lambda e: self._launch(self.selected))
        self.root.bind("<Escape>", lambda e: self.root.destroy())

    def _change_page(self, delta):
        if len(self.pages) <= 1:
            return
        self.page_idx = (self.page_idx + delta) % len(self.pages)
        self._render_page()

    def _move(self, delta):
        games = self.pages[self.page_idx]["games"]
        if not games:
            return
        self._select((self.selected + delta) % len(games))

    def _select(self, idx):
        games = self.pages[self.page_idx]["games"]
        if not games or idx < 0 or idx >= len(games):
            return
        self.selected = idx
        self._refresh_selection()

    def _hotkey_launch(self, idx):
        games = self.pages[self.page_idx]["games"]
        if idx < 0 or idx >= len(games):
            return
        self._select(idx)
        self._launch(idx)

    def _refresh_selection(self):
        page_data = self.pages[self.page_idx]
        games = page_data["games"]
        if not games:
            return

        game = games[self.selected]
        desc_body = (
            game["desc"]
            if game["desc"]
            else "(No description yet. Edit the corresponding .ini file to add a Description.)"
        )

        if page_data["mode"] == "hero":
            for idx, (card, labels) in enumerate(self.hero_cards):
                active = idx == self.selected
                bg = "#272F3D" if active else "#1E242E"
                border = "#F5B041" if active else "#2E3644"
                card.configure(bg=bg, highlightbackground=border)
                for lbl in labels:
                    lbl.configure(bg=bg)

            if self.hero_desc_text:
                self.hero_desc_text.configure(state=tk.NORMAL)
                self.hero_desc_text.delete("1.0", tk.END)
                self.hero_desc_text.insert(tk.END, f"[{game['title']}]\n\n{desc_body}")
                self.hero_desc_text.configure(state=tk.DISABLED)
        else:
            for idx, (row, children) in enumerate(self.list_rows):
                active = idx == self.selected
                bg = "#283244" if active else "#181D26"
                border = "#F5B041" if active else "#252C3A"
                row.configure(bg=bg, highlightbackground=border)
                for child in children:
                    child.configure(bg=bg)

            photo = self._get_photo(game["image"], LIST_W, LIST_H)
            if photo:
                self.list_poster_lbl.configure(image=photo, text="")
            else:
                self.list_poster_lbl.configure(
                    image="",
                    text=f"No Poster Image\n{os.path.basename(game['image'])}",
                    font=("Segoe UI", 10),
                    fg="#8B949E",
                )

            if self.list_desc_text:
                key_label = HOTKEYS[self.selected]
                self.list_desc_text.configure(state=tk.NORMAL)
                self.list_desc_text.delete("1.0", tk.END)
                self.list_desc_text.insert(tk.END, f"[{key_label}] {game['title']}\n\n{desc_body}")
                self.list_desc_text.configure(state=tk.DISABLED)

    # ---------- Xbox 360 Controller ----------
    def _init_gamepad(self):
        self.pad_index = None
        self.pad_next_probe = 0.0
        self.pad_held = {}  # action -> next repeat trigger timestamp
        self.pad_ignore_until = 0.0
        if XINPUT is not None:
            self._poll_gamepad()

    def _poll_gamepad(self):
        try:
            self._handle_gamepad()
        except Exception:
            pass
        self.root.after(33, self._poll_gamepad)

    def _handle_gamepad(self):
        now = time.monotonic()
        actions = None

        if self.pad_index is not None:
            actions = read_pad_actions(self.pad_index)
            if actions is None:
                self.pad_index = None
                self.pad_held.clear()

        if self.pad_index is None:
            # Probe once per second when no controller is active
            if now < self.pad_next_probe:
                return
            self.pad_next_probe = now + 1.0
            for i in range(4):
                found = read_pad_actions(i)
                if found is not None:
                    self.pad_index = i
                    # Ignore buttons already held upon detection
                    self.pad_held = {a: float("inf") for a in found}
                    break
            return

        # Ignore input when window is hidden, unfocused, or in post-launch cooldown
        if (
            self.root.state() != "normal"
            or self.root.focus_displayof() is None
            or now < self.pad_ignore_until
        ):
            self.pad_held = {a: float("inf") for a in actions}
            return

        for a in list(self.pad_held):
            if a not in actions:
                del self.pad_held[a]

        for a in actions:
            if a not in self.pad_held:
                # Directional inputs auto-repeat; action/page buttons fire once
                self.pad_held[a] = now + 0.4 if a in ("prev", "next") else float("inf")
                self._pad_fire(a)
            elif now >= self.pad_held[a]:
                self.pad_held[a] = now + 0.12
                self._pad_fire(a)

    def _pad_fire(self, action):
        if action == "prev":
            self._move(-1)
        elif action == "next":
            self._move(1)
        elif action == "page_prev":
            self._change_page(-1)
        elif action == "page_next":
            self._change_page(1)
        elif action == "launch":
            self._launch(self.selected)

    def _launch(self, idx):
        games = self.pages[self.page_idx]["games"]
        if not games or idx < 0 or idx >= len(games):
            return

        game = games[idx]
        if not os.path.exists(EMU_EXE):
            messagebox.showerror("Emulator Not Found", f"Cannot find PicoDrive.exe:\n{EMU_EXE}")
            return

        if not os.path.exists(game["rom_path"]):
            messagebox.showerror("ROM File Not Found", f"Cannot find ROM file:\n{game['rom_path']}")
            return

        self.root.withdraw()
        try:
            subprocess.run([EMU_EXE, game["rom_arg"]], cwd=BASE_DIR)
        except Exception as exc:
            messagebox.showerror("Launch Failed", f"Error executing PicoDrive:\n{exc}")
        finally:
            self.root.deiconify()
            self.root.focus_force()
            self.pad_ignore_until = time.monotonic() + 0.6


if __name__ == "__main__":
    root = tk.Tk()
    app = MultiPagePicoLauncher(root)
    root.mainloop()