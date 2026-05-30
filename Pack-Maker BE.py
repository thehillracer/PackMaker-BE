import os
import json
import uuid
import shutil
import zipfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from tkinter import ttk
from PIL import Image, ImageTk

try:
    import pygame
except ImportError:
    pygame = None

# ---------------------------------------------------------
# PATHS & CONSTANTS
# ---------------------------------------------------------

BASE_DIR = os.getcwd()

APPDATA_DIR = os.path.join(BASE_DIR, "AppData")
SETTINGS_PATH = os.path.join(APPDATA_DIR, "Settings.json")

APPDATA_TEXTURES_DIR = os.path.join(APPDATA_DIR, "Textures")
BACKGROUND_IMAGE_PATH = os.path.join(APPDATA_TEXTURES_DIR, "Logo.jpg")
BUTTON_IMAGE_PATH = os.path.join(APPDATA_TEXTURES_DIR, "Button1.jpg")
SETTINGS_ICON_PATH = os.path.join(APPDATA_TEXTURES_DIR, "Settings.jpg")

RESOURCE_PACK_DIR = os.path.join(BASE_DIR, "resource_pack")
TEXTURES_ROOT = os.path.join(RESOURCE_PACK_DIR, "textures")
SOUNDS_ROOT = os.path.join(RESOURCE_PACK_DIR, "sounds")

SOUNDS_JSON_PATH = os.path.join(SOUNDS_ROOT, "sounds.json")
SOUND_DEFINITIONS_JSON_PATH = os.path.join(SOUNDS_ROOT, "sound_definitions.json")
MUSIC_DEFINITIONS_JSON_PATH = os.path.join(SOUNDS_ROOT, "music_definitions.json")

SPLASHES_JSON_PATH = os.path.join(RESOURCE_PACK_DIR, "splashes.json")

EXPORT_BASE_DIR = os.path.join(BASE_DIR, "ExportedPacks")

TEXTURE_SIZE = (1024, 1024)

CLICK_SOUND = None
FAIL_SOUND = None

# ---------------------------------------------------------
# DEFAULT SETTINGS
# ---------------------------------------------------------

DEFAULT_SETTINGS = {
    "extension_splashes": False,
    "extension_sounds": False,
    "undo_hotkey": "Control-z",
    "redo_hotkey": "Control-y",
    "theme": "dark"
}

# ---------------------------------------------------------
# SETTINGS MANAGER
# ---------------------------------------------------------

def load_settings():
    if not os.path.exists(SETTINGS_PATH):
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()

    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()

    updated = DEFAULT_SETTINGS.copy()
    updated.update(data)
    save_settings(updated)
    return updated


def save_settings(settings):
    os.makedirs(APPDATA_DIR, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=4)

# ---------------------------------------------------------
# AUDIO
# ---------------------------------------------------------

def init_audio():
    global CLICK_SOUND, FAIL_SOUND
    if pygame is None:
        return
    try:
        pygame.mixer.init()
        click_path = os.path.join(BASE_DIR, "AppData", "SFX", "ButtonPress.mp3")
        fail_path = os.path.join(BASE_DIR, "AppData", "SFX", "Fail.mp3")
        if os.path.isfile(click_path):
            CLICK_SOUND = pygame.mixer.Sound(click_path)
        if os.path.isfile(fail_path):
            FAIL_SOUND = pygame.mixer.Sound(fail_path)
    except Exception:
        pass


def play_click():
    if CLICK_SOUND:
        threading.Thread(target=lambda: CLICK_SOUND.play(), daemon=True).start()


def play_fail():
    if FAIL_SOUND:
        threading.Thread(target=lambda: FAIL_SOUND.play(), daemon=True).start()


def error_popup(title, message):
    play_fail()
    messagebox.showerror(title, message)


class SoundButton(tk.Button):
    def __init__(self, *args, **kwargs):
        original = kwargs.get("command")

        def wrapped():
            play_click()
            if original:
                original()

        kwargs["command"] = wrapped
        super().__init__(*args, **kwargs)

# ---------------------------------------------------------
# MAIN APP
# ---------------------------------------------------------

class TexturePackApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PackMaker BE")

        try:
            self.root.state("zoomed")
        except Exception:
            self.root.geometry("1600x900")
        self.root.minsize(1200, 700)
        self.root.resizable(True, True)

        self.settings = load_settings()

        self.undo_stack = []
        self.redo_stack = []

        self.bg_image_pil = None
        self.bg_image_tk = None
        self.button_image = None
        self.settings_icon = None
        self.load_custom_ui_assets()

        self.entries = []
        self.filtered_ids = []
        self.selected_textures = {}
        self.json_refs = []

        self.custom_splashes = []

        self.sound_entries = []
        self.selected_sounds = {}

        self.scan_all_textures()
        self.scan_json_metadata()
        self.merge_metadata()
        self.scan_sounds_metadata()

        self.bg_label = None
        self.main_container = None
        self.left_frame = None
        self.right_frame = None
        self.left_label_search = None
        self.search_entry = None
        self.search_var = None
        self.tree = None
        self.right_label_preview = None
        self.preview_canvas = None
        self.settings_button = None
        self.splashes_button = None
        self.sounds_button = None

        self.build_ui()

        self.apply_theme()
        self.bind_hotkeys()

        self.root.bind("<Configure>", self.on_configure)

    # ---------------------------------------------------------
    # LOAD CUSTOM UI ASSETS
    # ---------------------------------------------------------

    def load_custom_ui_assets(self):
        if os.path.isfile(BACKGROUND_IMAGE_PATH):
            try:
                self.bg_image_pil = Image.open(BACKGROUND_IMAGE_PATH).convert("RGB")
            except Exception:
                self.bg_image_pil = None

        if os.path.isfile(BUTTON_IMAGE_PATH):
            try:
                btn = Image.open(BUTTON_IMAGE_PATH).resize((200, 40), Image.LANCZOS)
                self.button_image = ImageTk.PhotoImage(btn)
            except Exception:
                self.button_image = None

        if os.path.isfile(SETTINGS_ICON_PATH):
            try:
                icon = Image.open(SETTINGS_ICON_PATH).resize((32, 32), Image.LANCZOS)
                self.settings_icon = ImageTk.PhotoImage(icon)
            except Exception:
                self.settings_icon = None

    # ---------------------------------------------------------
    # THEME ENGINE
    # ---------------------------------------------------------

    def apply_theme(self):
        theme = self.settings.get("theme", "dark")

        if theme == "dark":
            bg = "#000000"
            fg = "white"
            panel = "#111111"
            panel2 = "#222222"
            canvas_bg = "#444444"
        else:
            bg = "#ffffff"
            fg = "black"
            panel = "#dddddd"
            panel2 = "#cccccc"
            canvas_bg = "#eeeeee"

        self.root.configure(bg=bg)

        if self.bg_label is not None:
            self.bg_label.configure(bg=bg)

        if self.settings_button is not None:
            self.settings_button.configure(bg=bg, activebackground=bg, fg=fg, activeforeground=fg)

        if self.left_frame is not None:
            self.left_frame.configure(bg=panel)
        if self.left_label_search is not None:
            self.left_label_search.configure(bg=panel, fg=fg)
        if self.search_entry is not None:
            self.search_entry.configure(
                bg="white" if theme == "light" else "#333333",
                fg="black" if theme == "light" else "white",
                insertbackground=fg
            )

        if self.right_frame is not None:
            self.right_frame.configure(bg=panel)
        if self.right_label_preview is not None:
            self.right_label_preview.configure(bg=panel2, fg=fg)
        if self.preview_canvas is not None:
            self.preview_canvas.configure(bg=canvas_bg)

    # ---------------------------------------------------------
    # HOTKEY BINDING
    # ---------------------------------------------------------

    def bind_hotkeys(self):
        undo_key = self.settings.get("undo_hotkey", "Control-z")
        redo_key = self.settings.get("redo_hotkey", "Control-y")

        try:
            self.root.bind_all(f"<{undo_key}>", self.on_undo_hotkey)
        except Exception:
            pass
        try:
            self.root.bind_all(f"<{redo_key}>", self.on_redo_hotkey)
        except Exception:
            pass

    def on_undo_hotkey(self, event=None):
        self.undo_action()

    def on_redo_hotkey(self, event=None):
        self.redo_action()

    # ---------------------------------------------------------
    # UNDO/REDO CORE
    # ---------------------------------------------------------

    def snapshot_state(self):
        textures_copy = {}
        for k, img in self.selected_textures.items():
            try:
                textures_copy[k] = img.copy()
            except Exception:
                textures_copy[k] = img
        settings_copy = self.settings.copy()
        splashes_copy = list(self.custom_splashes)
        sounds_copy = dict(self.selected_sounds)
        return {
            "selected_textures": textures_copy,
            "settings": settings_copy,
            "custom_splashes": splashes_copy,
            "selected_sounds": sounds_copy
        }

    def restore_state(self, state):
        self.selected_textures = {}
        for k, img in state.get("selected_textures", {}).items():
            try:
                self.selected_textures[k] = img.copy()
            except Exception:
                self.selected_textures[k] = img
        self.settings = state.get("settings", self.settings)
        self.custom_splashes = list(state.get("custom_splashes", []))
        self.selected_sounds = dict(state.get("selected_sounds", {}))

        save_settings(self.settings)
        self.apply_theme()
        self.bind_hotkeys()
        self.update_plugin_buttons()
        self.refresh_tree()
        self.refresh_preview_after_state_change()

    def push_undo_state(self):
        self.undo_stack.append(self.snapshot_state())
        self.redo_stack.clear()

    def undo_action(self):
        if not self.undo_stack:
            return
        current = self.snapshot_state()
        last = self.undo_stack.pop()
        self.redo_stack.append(current)
        self.restore_state(last)

    def redo_action(self):
        if not self.redo_stack:
            return
        current = self.snapshot_state()
        nxt = self.redo_stack.pop()
        self.undo_stack.append(current)
        self.restore_state(nxt)

    def refresh_preview_after_state_change(self):
        entry = self.get_selected_entry()
        if entry and entry["id"] in self.selected_textures:
            self.show_preview(self.selected_textures[entry["id"]], is_custom=True)
        elif entry:
            img = self.load_vanilla(entry["rel_path"])
            if img:
                self.show_preview(img, is_custom=False)
            else:
                self.show_placeholder("Missing")
        else:
            self.show_placeholder("No selection")

    # ---------------------------------------------------------
    # SCAN TEXTURES
    # ---------------------------------------------------------

    def scan_all_textures(self):
        self.entries = []
        valid_ext = [".png", ".tga", ".jpg", ".jpeg"]

        for root, _, files in os.walk(TEXTURES_ROOT):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext not in valid_ext:
                    continue

                name = os.path.splitext(file)[0]
                if name.endswith("_mers"):
                    continue

                rel = os.path.relpath(os.path.join(root, file), RESOURCE_PACK_DIR)

                self.entries.append({
                    "id": len(self.entries),
                    "name": name,
                    "rel_path": rel.replace("\\", "/"),
                    "json_refs": []
                })

        self.filtered_ids = [e["id"] for e in self.entries]

    # ---------------------------------------------------------
    # SCAN JSON METADATA (TEXTURES)
    # ---------------------------------------------------------

    def scan_json_metadata(self):
        self.json_refs = []

        def add_ref(name, ref, json_path):
            ref = ref.replace("\\", "/")
            if not ref.startswith("textures/"):
                return
            if name.endswith("_mers"):
                return
            self.json_refs.append({
                "name": name,
                "ref": ref,
                "json_path": json_path
            })

        def scan_json_file(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                return

            if isinstance(data, dict) and "texture_data" in data:
                for name, entry in data["texture_data"].items():
                    tex = entry.get("textures")
                    if isinstance(tex, str):
                        add_ref(name, tex, json_path)
                    elif isinstance(tex, list):
                        for t in tex:
                            if isinstance(t, str):
                                add_ref(name, t, json_path)

            def walk(node):
                if isinstance(node, dict):
                    for v in node.values():
                        walk(v)
                elif isinstance(node, list):
                    for v in node:
                        walk(v)
                elif isinstance(node, str):
                    if "textures/" in node:
                        name = os.path.splitext(os.path.basename(node))[0]
                        add_ref(name, node, json_path)

            walk(data)

        for file in os.listdir(RESOURCE_PACK_DIR):
            if file.endswith(".json"):
                scan_json_file(os.path.join(RESOURCE_PACK_DIR, file))

        for root, _, files in os.walk(TEXTURES_ROOT):
            for file in files:
                if file.endswith(".json"):
                    scan_json_file(os.path.join(root, file))

    # ---------------------------------------------------------
    # MERGE METADATA (TEXTURES)
    # ---------------------------------------------------------

    def merge_metadata(self):
        name_map = {e["name"]: e for e in self.entries}

        for ref in self.json_refs:
            name = ref["name"]
            if name in name_map:
                name_map[name]["json_refs"].append({
                    "json_path": ref["json_path"],
                    "original_ref": ref["ref"]
                })
            else:
                self.entries.append({
                    "id": len(self.entries),
                    "name": name,
                    "rel_path": ref["ref"] + ".png",
                    "json_refs": [{
                        "json_path": ref["json_path"],
                        "original_ref": ref["ref"]
                    }]
                })

        self.filtered_ids = [e["id"] for e in self.entries]

    # ---------------------------------------------------------
    # SCAN SOUNDS METADATA
    # ---------------------------------------------------------

    def scan_sounds_metadata(self):
        self.sound_entries = []
        sid = 0

        def process_definitions(json_path, root_key):
            nonlocal sid
            if not os.path.isfile(json_path):
                return
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                return

            defs = data.get(root_key)
            if not isinstance(defs, dict):
                return

            for event_name, entry in defs.items():
                sounds = entry.get("sounds")
                if isinstance(sounds, list):
                    for s in sounds:
                        if isinstance(s, str):
                            original_ref = s.replace("\\", "/")
                            self.sound_entries.append({
                                "id": sid,
                                "event_name": event_name,
                                "json_path": json_path,
                                "root_key": root_key,
                                "original_ref": original_ref
                            })
                            sid += 1
                        elif isinstance(s, dict):
                            name = s.get("name")
                            if isinstance(name, str):
                                original_ref = name.replace("\\", "/")
                                self.sound_entries.append({
                                    "id": sid,
                                    "event_name": event_name,
                                    "json_path": json_path,
                                    "root_key": root_key,
                                    "original_ref": original_ref
                                })
                                sid += 1

        process_definitions(SOUND_DEFINITIONS_JSON_PATH, "sound_definitions")
        process_definitions(MUSIC_DEFINITIONS_JSON_PATH, "music_definitions")

    # ---------------------------------------------------------
    # UI
    # ---------------------------------------------------------

    def build_ui(self):
        self.bg_label = tk.Label(self.root)
        self.bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.update_background_image()

        outer = tk.Frame(self.root, bg="", highlightthickness=0, bd=0)
        outer.pack(fill="both", expand=True, padx=40, pady=40)

        self.main_container = tk.Frame(outer, bg="#000000")
        self.main_container.pack(fill="both", expand=True)

        self.left_frame = tk.Frame(self.main_container, bg="#000000")
        self.left_frame.pack(side="left", fill="y")
        self.left_frame.update_idletasks()
        self.left_frame.config(width=600)
        self.left_frame.pack_propagate(False)

        self.right_frame = tk.Frame(self.main_container, bg="#000000")
        self.right_frame.pack(side="left", fill="both", expand=True)

        if self.settings_icon:
            self.settings_button = tk.Button(
                self.root,
                image=self.settings_icon,
                text="Settings",
                compound=tk.LEFT,
                command=self.open_settings_window,
                borderwidth=0,
                highlightthickness=0,
                bg="#000000",
                fg="white",
                activebackground="#000000",
                activeforeground="white",
                padx=5
            )
        else:
            self.settings_button = tk.Button(
                self.root,
                text="Settings",
                command=self.open_settings_window,
                borderwidth=0,
                highlightthickness=0,
                bg="#000000",
                fg="white",
                activebackground="#000000",
                activeforeground="white"
            )
        self.settings_button.place(relx=1.0, x=-10, y=10, anchor="ne")
        self.settings_button.lift()

        self.left_label_search = tk.Label(self.left_frame, text="Search", bg="#000000", fg="white")
        self.left_label_search.pack(fill=tk.X, pady=(10, 0))

        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(self.left_frame, textvariable=self.search_var)
        self.search_entry.pack(fill=tk.X, padx=8, pady=5)
        self.search_entry.bind("<KeyRelease>", self.on_search)

        self.tree = ttk.Treeview(self.left_frame, columns=("name",), show="headings")
        self.tree.heading("name", text="Texture")
        self.tree.column("name", width=580, anchor="w")
        self.tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        btn_frame = tk.Frame(self.left_frame, bg="#000000")
        btn_frame.pack(fill="x", pady=8)

        if self.button_image:
            SoundButton(
                btn_frame,
                image=self.button_image,
                compound=tk.CENTER,
                text="Import Texture",
                fg="white",
                command=self.import_texture,
                borderwidth=0
            ).pack(side="left", padx=4)
        else:
            SoundButton(
                btn_frame,
                text="Import Texture",
                command=self.import_texture
            ).pack(side="left", padx=4)

        SoundButton(
            btn_frame,
            text="Undo",
            command=self.undo_action
        ).pack(side="left", padx=4)

        SoundButton(
            btn_frame,
            text="Redo",
            command=self.redo_action
        ).pack(side="left", padx=4)

        ext_frame = tk.Frame(self.left_frame, bg="#000000")
        ext_frame.pack(fill="x", pady=(4, 8))

        self.splashes_button = SoundButton(
            ext_frame,
            text="Edit Splashes",
            command=self.open_splashes_editor
        )
        self.sounds_button = SoundButton(
            ext_frame,
            text="Edit Sounds",
            command=self.open_sounds_editor
        )

        self.update_plugin_buttons()

        self.right_label_preview = tk.Label(self.right_frame, text="Preview", bg="#222222", fg="white")
        self.right_label_preview.pack(fill=tk.X, pady=(10, 0))

        preview_container = tk.Frame(self.right_frame, bg="#000000")
        preview_container.pack(fill="both", expand=True)

        self.preview_canvas = tk.Canvas(preview_container, width=512, height=512, bg="#444444", highlightthickness=0)
        self.preview_canvas.pack(pady=20)
        self.show_placeholder("No selection")

        bottom_frame = tk.Frame(self.right_frame, bg="#000000")
        bottom_frame.pack(fill="x", pady=10)

        if self.button_image:
            SoundButton(
                bottom_frame,
                image=self.button_image,
                compound=tk.CENTER,
                text="Export Pack",
                fg="white",
                command=self.export_pack,
                borderwidth=0
            ).pack(side="right", padx=10)
        else:
            SoundButton(
                bottom_frame,
                text="Export Pack",
                command=self.export_pack
            ).pack(side="right", padx=10)

        self.refresh_tree()

    # ---------------------------------------------------------
    # PLUGIN BUTTON VISIBILITY
    # ---------------------------------------------------------

    def update_plugin_buttons(self):
        if self.splashes_button is not None:
            self.splashes_button.pack_forget()
        if self.sounds_button is not None:
            self.sounds_button.pack_forget()

        if self.splashes_button is not None and self.settings.get("extension_splashes", False):
            self.splashes_button.pack(side="left", padx=4)
        if self.sounds_button is not None and self.settings.get("extension_sounds", False):
            self.sounds_button.pack(side="left", padx=4)

    # ---------------------------------------------------------
    # BACKGROUND RESIZE
    # ---------------------------------------------------------

    def update_background_image(self):
        if self.bg_image_pil is None:
            self.bg_label.config(image="", bg="#000000")
            return
        w = max(self.root.winfo_width(), 1)
        h = max(self.root.winfo_height(), 1)
        try:
            resized = self.bg_image_pil.resize((w, h), Image.LANCZOS)
            self.bg_image_tk = ImageTk.PhotoImage(resized)
            self.bg_label.config(image=self.bg_image_tk)
        except Exception:
            self.bg_label.config(image="", bg="#000000")

    def on_configure(self, event=None):
        self.update_background_image()

    # ---------------------------------------------------------
    # SETTINGS WINDOW
    # ---------------------------------------------------------

    def open_settings_window(self):
        win = tk.Toplevel(self.root)
        win.title("Settings")
        win.transient(self.root)
        win.grab_set()
        win.resizable(False, False)

        theme = self.settings.get("theme", "dark")
        if theme == "dark":
            bg = "#111111"
            fg = "white"
            panel = "#222222"
        else:
            bg = "#ffffff"
            fg = "black"
            panel = "#dddddd"

        win.configure(bg=bg)

        main_frame = tk.Frame(win, bg=bg)
        main_frame.pack(padx=10, pady=10)

        left_frame = tk.Frame(main_frame, bg=panel)
        right_frame = tk.Frame(main_frame, bg=panel)
        left_frame.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        right_frame.grid(row=0, column=1, padx=5, pady=5, sticky="nsew")

        tk.Label(left_frame, text="Extensions", bg=panel, fg=fg,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        ext_splashes_var = tk.BooleanVar(value=self.settings.get("extension_splashes", False))
        ext_sounds_var = tk.BooleanVar(value=self.settings.get("extension_sounds", False))

        tk.Checkbutton(
            left_frame,
            text="Enable Splashes.json support",
            variable=ext_splashes_var,
            bg=panel,
            fg=fg,
            selectcolor=panel,
            activebackground=panel,
            activeforeground=fg
        ).pack(anchor="w", padx=12, pady=2)

        tk.Checkbutton(
            left_frame,
            text="Enable Custom Sounds support",
            variable=ext_sounds_var,
            bg=panel,
            fg=fg,
            selectcolor=panel,
            activebackground=panel,
            activeforeground=fg
        ).pack(anchor="w", padx=12, pady=2)

        tk.Label(left_frame, text="", bg=panel).pack(pady=4)

        tk.Label(left_frame, text="Theme", bg=panel, fg=fg,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        theme_var = tk.StringVar(value=self.settings.get("theme", "dark"))

        theme_frame = tk.Frame(left_frame, bg=panel)
        theme_frame.pack(anchor="w", padx=12, pady=2)

        tk.Radiobutton(
            theme_frame,
            text="Light",
            value="light",
            variable=theme_var,
            bg=panel,
            fg=fg,
            selectcolor=panel,
            activebackground=panel,
            activeforeground=fg
        ).pack(side=tk.LEFT, padx=4)

        tk.Radiobutton(
            theme_frame,
            text="Dark",
            value="dark",
            variable=theme_var,
            bg=panel,
            fg=fg,
            selectcolor=panel,
            activebackground=panel,
            activeforeground=fg
        ).pack(side=tk.LEFT, padx=4)

        tk.Label(right_frame, text="Hotkeys", bg=panel, fg=fg,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        hk_frame_undo = tk.Frame(right_frame, bg=panel)
        hk_frame_undo.pack(anchor="w", padx=12, pady=4)
        tk.Label(hk_frame_undo, text="Undo:", bg=panel, fg=fg).pack(side=tk.LEFT)
        undo_var = tk.StringVar(value=self.settings.get("undo_hotkey", "Control-z"))
        undo_entry = tk.Entry(hk_frame_undo, textvariable=undo_var, width=15)
        undo_entry.pack(side=tk.LEFT, padx=6)

        hk_frame_redo = tk.Frame(right_frame, bg=panel)
        hk_frame_redo.pack(anchor="w", padx=12, pady=4)
        tk.Label(hk_frame_redo, text="Redo:", bg=panel, fg=fg).pack(side=tk.LEFT)
        redo_var = tk.StringVar(value=self.settings.get("redo_hotkey", "Control-y"))
        redo_entry = tk.Entry(hk_frame_redo, textvariable=redo_var, width=15)
        redo_entry.pack(side=tk.LEFT, padx=6)

        btn_frame = tk.Frame(win, bg=bg)
        btn_frame.pack(pady=(5, 10))

        def on_save():
            self.push_undo_state()

            self.settings["extension_splashes"] = bool(ext_splashes_var.get())
            self.settings["extension_sounds"] = bool(ext_sounds_var.get())
            self.settings["undo_hotkey"] = undo_var.get().strip() or "Control-z"
            self.settings["redo_hotkey"] = redo_var.get().strip() or "Control-y"
            self.settings["theme"] = theme_var.get() if theme_var.get() in ("light", "dark") else "dark"

            save_settings(self.settings)
            self.apply_theme()
            self.bind_hotkeys()
            self.update_plugin_buttons()
            win.destroy()

        save_btn = tk.Button(btn_frame, text="Save Settings", command=on_save)
        save_btn.pack()

        def on_close():
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", on_close)

        win.update_idletasks()
        w = win.winfo_width()
        h = win.winfo_height()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        win.geometry(f"+{x}+{y}")

    # ---------------------------------------------------------
    # TREEVIEW + SEARCH
    # ---------------------------------------------------------

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for e in self.entries:
            if e["id"] in self.filtered_ids:
                self.tree.insert("", tk.END, iid=str(e["id"]), values=(e["name"],))

    def on_search(self, event=None):
        text = self.search_var.get().lower().strip()
        if not text:
            self.filtered_ids = [e["id"] for e in self.entries]
        else:
            self.filtered_ids = [e["id"] for e in self.entries if text in e["name"].lower()]
        self.refresh_tree()

    def get_selected_entry(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return self.entries[int(sel[0])]

    # ---------------------------------------------------------
    # PREVIEW
    # ---------------------------------------------------------

    def on_tree_select(self, event=None):
        entry = self.get_selected_entry()
        if not entry:
            return

        if entry["id"] in self.selected_textures:
            self.show_preview(self.selected_textures[entry["id"]], is_custom=True)
            return

        img = self.load_vanilla(entry["rel_path"])
        if img:
            self.show_preview(img, is_custom=False)
        else:
            self.show_placeholder("Missing")

    def load_vanilla(self, rel_path):
        base, _ = os.path.splitext(rel_path)
        for ext in [".png", ".tga", ".jpg", ".jpeg"]:
            full = os.path.join(RESOURCE_PACK_DIR, base + ext)
            if os.path.isfile(full):
                try:
                    return Image.open(full).convert("RGBA").copy()
                except Exception:
                    pass
        return None

    def show_placeholder(self, text):
        self.preview_canvas.delete("all")
        self.preview_canvas.create_rectangle(0, 0, 512, 512, fill="#222222")
        self.preview_canvas.create_text(256, 256, text=text, fill="white")

    def show_preview(self, img, is_custom):
        img = img.resize((512, 512), Image.NEAREST)
        if not is_custom:
            fade_bg = Image.new("RGBA", img.size, (0, 0, 0, 128))
            img = Image.alpha_composite(fade_bg, img)

        self.preview_image_tk = ImageTk.PhotoImage(img)
        self.preview_canvas.delete("all")
        self.preview_canvas.create_image(0, 0, anchor=tk.NW, image=self.preview_image_tk)

    # ---------------------------------------------------------
    # IMPORT
    # ---------------------------------------------------------

    def import_texture(self):
        entry = self.get_selected_entry()
        if not entry:
            error_popup("No selection", "Select a texture first")
            return

        path = filedialog.askopenfilename(
            title="Select texture",
            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.bmp;*.tga")]
        )
        if not path:
            return

        try:
            self.push_undo_state()
            img = Image.open(path).convert("RGBA").copy()
            img = img.resize(TEXTURE_SIZE, Image.NEAREST)
            self.selected_textures[entry["id"]] = img
            self.show_preview(img, is_custom=True)
        except Exception as e:
            error_popup("Error", str(e))

    # ---------------------------------------------------------
    # SPLASHES EDITOR
    # ---------------------------------------------------------

    def open_splashes_editor(self):
        if not self.settings.get("extension_splashes", False):
            error_popup("Splashes disabled", "Enable Splashes.json support in Settings first.")
            return

        win = tk.Toplevel(self.root)
        win.title("Splashes Editor")
        win.transient(self.root)
        win.grab_set()
        win.resizable(False, False)

        frame = tk.Frame(win, bg="#222222")
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        tk.Label(frame, text="Custom Splashes (only these will be exported):",
                 bg="#222222", fg="white").pack(anchor="w")

        listbox = tk.Listbox(frame, width=60, height=10)
        listbox.pack(pady=5, fill="both", expand=True)

        for s in self.custom_splashes:
            listbox.insert(tk.END, s)

        entry = tk.Entry(frame, width=50)
        entry.pack(pady=5, fill="x")

        btn_row = tk.Frame(frame, bg="#222222")
        btn_row.pack(fill="x", pady=5)

        def add_splash():
            text = entry.get().strip()
            if not text:
                return
            listbox.insert(tk.END, text)
            entry.delete(0, tk.END)

        def remove_splash():
            sel = listbox.curselection()
            if not sel:
                return
            listbox.delete(sel[0])

        def save_splashes():
            self.push_undo_state()
            self.custom_splashes = [listbox.get(i) for i in range(listbox.size())]
            win.destroy()

        tk.Button(btn_row, text="Add", command=add_splash).pack(side="left", padx=4)
        tk.Button(btn_row, text="Remove", command=remove_splash).pack(side="left", padx=4)
        tk.Button(btn_row, text="Save & Close", command=save_splashes).pack(side="right", padx=4)

        win.update_idletasks()
        w = win.winfo_width()
        h = win.winfo_height()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        win.geometry(f"+{x}+{y}")

    # ---------------------------------------------------------
    # SOUNDS EDITOR (WITH SEARCH)
    # ---------------------------------------------------------

    def open_sounds_editor(self):
        if not self.settings.get("extension_sounds", False):
            error_popup("Sounds disabled", "Enable Custom Sounds support in Settings first.")
            return

        if not self.sound_entries:
            error_popup("No sound definitions", "No sound_definitions/music_definitions found to edit.")
            return

        win = tk.Toplevel(self.root)
        win.title("Sounds Editor")
        win.transient(self.root)
        win.grab_set()
        win.resizable(False, False)

        frame = tk.Frame(win, bg="#222222")
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        tk.Label(frame, text="Sound Events (search and assign custom .mp3):",
                 bg="#222222", fg="white").pack(anchor="w")

        search_var = tk.StringVar()
        search_entry = tk.Entry(frame, textvariable=search_var)
        search_entry.pack(fill="x", pady=4)

        listbox = tk.Listbox(frame, width=80, height=15)
        listbox.pack(pady=5, fill="both", expand=True)

        index_to_id = {}

        def refresh_list(*args):
            listbox.delete(0, tk.END)
            index_to_id.clear()
            query = search_var.get().lower().strip()
            idx = 0
            for s in self.sound_entries:
                event_name = s["event_name"]
                ref = s["original_ref"]
                if query:
                    if query not in event_name.lower() and query not in os.path.basename(ref).lower():
                        continue
                display = f"{event_name}  ->  {ref}"
                listbox.insert(tk.END, display)
                index_to_id[idx] = s["id"]
                idx += 1

        search_var.trace_add("write", refresh_list)
        refresh_list()

        status_var = tk.StringVar(value="No sound selected.")
        status_label = tk.Label(frame, textvariable=status_var, bg="#222222", fg="white")
        status_label.pack(fill="x", pady=4)

        btn_row = tk.Frame(frame, bg="#222222")
        btn_row.pack(fill="x", pady=5)

        def assign_sound():
            sel = listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            sid = index_to_id.get(idx)
            if sid is None:
                return

            path = filedialog.askopenfilename(
                title="Select custom sound (.mp3)",
                filetypes=[("MP3 files", "*.mp3")]
            )
            if not path:
                return

            self.push_undo_state()
            self.selected_sounds[sid] = path
            status_var.set(f"Assigned custom sound to: {self._sound_entry_label(sid)}")

        def clear_sound():
            sel = listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            sid = index_to_id.get(idx)
            if sid is None:
                return
            if sid in self.selected_sounds:
                self.push_undo_state()
                del self.selected_sounds[sid]
                status_var.set(f"Cleared custom sound for: {self._sound_entry_label(sid)}")

        tk.Button(btn_row, text="Assign .mp3", command=assign_sound).pack(side="left", padx=4)
        tk.Button(btn_row, text="Clear", command=clear_sound).pack(side="left", padx=4)
        tk.Button(btn_row, text="Close", command=win.destroy).pack(side="right", padx=4)

        win.update_idletasks()
        w = win.winfo_width()
        h = win.winfo_height()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        win.geometry(f"+{x}+{y}")

    def _sound_entry_label(self, sid):
        for s in self.sound_entries:
            if s["id"] == sid:
                return f"{s['event_name']} -> {s['original_ref']}"
        return str(sid)

    # ---------------------------------------------------------
    # EXPORT + EXTENSIONS
    # ---------------------------------------------------------

    def export_pack(self):
        if not self.selected_textures:
            error_popup("Nothing to export", "No modified textures")
            return

        name = simpledialog.askstring("Pack Name", "Enter pack name:")
        if not name:
            return

        description = simpledialog.askstring("Pack Description", "Enter pack description (optional):")
        if description is None:
            description = name

        icon_path = filedialog.askopenfilename(
            title="Select pack icon (optional, 256x256 recommended)",
            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.bmp")]
        )

        pack_dir = os.path.join(EXPORT_BASE_DIR, name)
        if os.path.isdir(pack_dir):
            shutil.rmtree(pack_dir)
        os.makedirs(pack_dir, exist_ok=True)

        json_map = {}

        for e in self.entries:
            if e["id"] not in self.selected_textures:
                continue

            img = self.selected_textures[e["id"]]
            base, _ = os.path.splitext(e["rel_path"])
            out_rel = base + ".png"
            out_full = os.path.join(pack_dir, out_rel)

            os.makedirs(os.path.dirname(out_full), exist_ok=True)
            img.save(out_full, "PNG")

            for ref in e["json_refs"]:
                json_map.setdefault(ref["json_path"], []).append(ref)

        for json_path, refs in json_map.items():
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    text = f.read()
            except Exception:
                continue

            for ref in refs:
                orig = ref["original_ref"]
                base, ext = os.path.splitext(orig)
                if ext.lower() == ".tga":
                    text = text.replace(orig, base + ".png")

            rel_json = os.path.relpath(json_path, RESOURCE_PACK_DIR)
            out_json = os.path.join(pack_dir, rel_json)
            os.makedirs(os.path.dirname(out_json), exist_ok=True)

            with open(out_json, "w", encoding="utf-8") as f:
                f.write(text)

        if self.settings.get("extension_splashes", False):
            if self.custom_splashes:
                try:
                    out_splashes = os.path.join(pack_dir, "splashes.json")
                    with open(out_splashes, "w", encoding="utf-8") as f:
                        json.dump(self.custom_splashes, f, indent=4, ensure_ascii=False)
                except Exception:
                    pass

        if self.settings.get("extension_sounds", False) and self.selected_sounds:
            id_to_entry = {s["id"]: s for s in self.sound_entries}
            json_files = {}

            for sid in self.selected_sounds.keys():
                entry = id_to_entry.get(sid)
                if not entry:
                    continue
                jpath = entry["json_path"]
                if jpath not in json_files:
                    try:
                        with open(jpath, "r", encoding="utf-8") as f:
                            json_files[jpath] = json.load(f)
                    except Exception:
                        json_files[jpath] = None

            for sid, mp3_path in self.selected_sounds.items():
                entry = id_to_entry.get(sid)
                if not entry:
                    continue
                jpath = entry["json_path"]
                root_key = entry["root_key"]
                event_name = entry["event_name"]
                original_ref = entry["original_ref"]

                data = json_files.get(jpath)
                if not isinstance(data, dict):
                    continue

                defs = data.get(root_key)
                if not isinstance(defs, dict):
                    continue

                ev = defs.get(event_name)
                if not isinstance(ev, dict):
                    continue

                sounds = ev.get("sounds")
                if isinstance(sounds, list):
                    new_list = []
                    for s in sounds:
                        if isinstance(s, str):
                            if s == original_ref:
                                new_list.append(original_ref + ".mp3")
                            else:
                                new_list.append(s)
                        elif isinstance(s, dict):
                            name = s.get("name")
                            if isinstance(name, str) and name == original_ref:
                                s = dict(s)
                                s["name"] = original_ref + ".mp3"
                            new_list.append(s)
                    ev["sounds"] = new_list

            for jpath, data in json_files.items():
                if not isinstance(data, dict):
                    continue
                rel_json = os.path.relpath(jpath, RESOURCE_PACK_DIR)
                out_json = os.path.join(pack_dir, rel_json)
                os.makedirs(os.path.dirname(out_json), exist_ok=True)
                try:
                    with open(out_json, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=4, ensure_ascii=False)
                except Exception:
                    pass

            for sid, mp3_path in self.selected_sounds.items():
                entry = id_to_entry.get(sid)
                if not entry:
                    continue
                original_ref = entry["original_ref"]
                new_rel = original_ref + ".mp3"
                dst_full = os.path.join(pack_dir, new_rel)
                os.makedirs(os.path.dirname(dst_full), exist_ok=True)
                try:
                    shutil.copy2(mp3_path, dst_full)
                except Exception:
                    pass

        if icon_path:
            try:
                icon_img = Image.open(icon_path).convert("RGBA")
                icon_img = icon_img.resize((256, 256), Image.LANCZOS)
                icon_img.save(os.path.join(pack_dir, "pack_icon.png"), "PNG")
            except Exception:
                pass

        manifest = {
            "format_version": 2,
            "header": {
                "name": name,
                "description": description,
                "uuid": str(uuid.uuid4()),
                "version": [1, 0, 0],
                "min_engine_version": [1, 13, 0]
            },
            "modules": [
                {
                    "type": "resources",
                    "uuid": str(uuid.uuid4()),
                    "version": [1, 0, 0]
                }
            ]
        }

        with open(os.path.join(pack_dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=4)

        os.makedirs(EXPORT_BASE_DIR, exist_ok=True)
        mcpack = os.path.join(EXPORT_BASE_DIR, name + ".mcpack")
        with zipfile.ZipFile(mcpack, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(pack_dir):
                for file in files:
                    full = os.path.join(root, file)
                    rel = os.path.relpath(full, pack_dir)
                    z.write(full, rel)

        messagebox.showinfo("Done", f"Exported to:\n{pack_dir}\n\nMCpack:\n{mcpack}")

# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():
    init_audio()
    root = tk.Tk()
    app = TexturePackApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
