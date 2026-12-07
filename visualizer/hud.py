#!/usr/bin/env python3
"""Native always-on-top Windows HUD for the 38-key TOTEM + Ækeynox Ergo-L config."""

from __future__ import annotations

import ctypes
import math
import re
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from typing import Any

VIS_DIR = Path(__file__).resolve().parent
if str(VIS_DIR) not in sys.path:
    sys.path.insert(0, str(VIS_DIR))

import serve  # noqa: E402

try:
    import winreg
except ImportError:
    winreg = None  # type: ignore[assignment]

SEARCH_PRIORITY = [0, 2, 4, 8, 9, 7, 1, 3, 5, 6]

# PS/2 Set-1 scan codes for layout-dependent US-HID keys
SCAN_CODES: dict[str, int] = {
    "KeyQ": 0x10, "KeyW": 0x11, "KeyE": 0x12, "KeyR": 0x13, "KeyT": 0x14,
    "KeyY": 0x15, "KeyU": 0x16, "KeyI": 0x17, "KeyO": 0x18, "KeyP": 0x19,
    "KeyA": 0x1E, "KeyS": 0x1F, "KeyD": 0x20, "KeyF": 0x21, "KeyG": 0x22,
    "KeyH": 0x23, "KeyJ": 0x24, "KeyK": 0x25, "KeyL": 0x26, "Semicolon": 0x27,
    "KeyZ": 0x2C, "KeyX": 0x2D, "KeyC": 0x2E, "KeyV": 0x2F, "KeyB": 0x30,
    "KeyN": 0x31, "KeyM": 0x32,
    "Digit1": 0x02, "Digit2": 0x03, "Digit3": 0x04, "Digit4": 0x05, "Digit5": 0x06,
    "Digit6": 0x07, "Digit7": 0x08, "Digit8": 0x09, "Digit9": 0x0A, "Digit0": 0x0B,
    "Minus": 0x0C, "Equal": 0x0D, "BracketLeft": 0x1A, "BracketRight": 0x1B,
    "Quote": 0x28, "Backquote": 0x29, "Backslash": 0x2B,
    "Comma": 0x33, "Period": 0x34, "Slash": 0x35, "IntlBackslash": 0x56,
}

FIXED_VKS: dict[str, int] = {
    "Space": 0x20, "Tab": 0x09, "Enter": 0x0D, "Backspace": 0x08, "Escape": 0x1B,
    "Delete": 0x2E, "Insert": 0x2D, "Home": 0x24, "End": 0x23,
    "PageUp": 0x21, "PageDown": 0x22,
    "ArrowLeft": 0x25, "ArrowUp": 0x26, "ArrowRight": 0x27, "ArrowDown": 0x28,
    "CapsLock": 0x14, "ScrollLock": 0x91, "PrintScreen": 0x2C,
    "ShiftLeft": 0xA0, "ShiftRight": 0xA1, "ControlLeft": 0xA2,
    "AltLeft": 0xA4, "AltRight": 0xA5, "MetaLeft": 0x5B,
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
}


def build_vk_map() -> dict[str, int]:
    """Map KeyboardEvent.code strings to Windows VK codes for the active layout."""
    mapping = dict(FIXED_VKS)
    if sys.platform == "win32":
        u32 = ctypes.windll.user32
        hkl = u32.GetKeyboardLayout(0)
        for code, sc in SCAN_CODES.items():
            vk = u32.MapVirtualKeyExW(sc, 3, hkl)  # MAPVK_VSC_TO_VK_EX
            if vk:
                mapping[code] = vk
    return mapping


def list_serial_ports() -> list[str]:
    """List Windows COM ports without external dependencies."""
    if sys.platform != "win32" or winreg is None:
        return []
    ports: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
            idx = 0
            while True:
                try:
                    _, val, _ = winreg.EnumValue(key, idx)
                    ports.append(str(val))
                    idx += 1
                except OSError:
                    break
    except OSError:
        pass
    return sorted(ports)


class WinSerialReader:
    """Minimal non-blocking Win32 COM port line reader via ctypes."""

    GENERIC_READ = 0x80000000
    OPEN_EXISTING = 3
    INVALID_HANDLE = wintypes.HANDLE(-1).value

    class COMMTIMEOUTS(ctypes.Structure):
        _fields_ = [
            ("ReadIntervalTimeout", wintypes.DWORD),
            ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
            ("ReadTotalTimeoutConstant", wintypes.DWORD),
            ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
            ("WriteTotalTimeoutConstant", wintypes.DWORD),
        ]

    def __init__(self, port_name: str, on_line: Any, on_error: Any) -> None:
        self.port_name = port_name
        self.on_line = on_line
        self.on_error = on_error
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._handle: Any = None

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._handle and self._handle != self.INVALID_HANDLE:
            ctypes.windll.kernel32.CloseHandle(self._handle)
            self._handle = None

    def _run(self) -> None:
        k32 = ctypes.windll.kernel32
        path = rf"\\.\{self.port_name}"
        handle = k32.CreateFileW(path, self.GENERIC_READ, 0, None, self.OPEN_EXISTING, 0, None)
        if handle == self.INVALID_HANDLE:
            self.on_error(f"Cannot open {self.port_name}")
            return
        self._handle = handle
        timeouts = self.COMMTIMEOUTS(50, 0, 50, 0, 0)
        k32.SetCommTimeouts(handle, ctypes.byref(timeouts))
        buf = ctypes.create_string_buffer(512)
        read_bytes = wintypes.DWORD()
        acc = ""
        try:
            while not self._stop.is_set():
                ok = k32.ReadFile(handle, buf, 512, ctypes.byref(read_bytes), None)
                if not ok:
                    break
                if read_bytes.value > 0:
                    acc += buf.raw[: read_bytes.value].decode("utf-8", errors="ignore")
                    while "\n" in acc:
                        line, acc = acc.split("\n", 1)
                        self.on_line(line.strip())
                else:
                    time.sleep(0.01)
        except Exception as exc:
            self.on_error(str(exc))
        finally:
            self.stop()


SHORT_LABELS: dict[str, str] = {
    "1-Shot Shift": "⇧ 1Sh",
    "CapsWord": "CapsW",
    "Shift+AltGr": "Sh+AGr",
    "Shift+Space": "Sh+Spc",
    "1-Shot Symbols": "1Sym",
    "1-Shot NavNum": "1Nav",
    "1-Shot AltGr": "1AGr",
    "1-Shot 1dkShift": "1dkSh",
    "1-Shot Win": "1Win",
    "1-Shot Ctrl": "1Ctrl",
    "1-Shot Alt": "1Alt",
    "MO FnMedia": "FnMed",
    "MO 1dkShift": "1dkSh",
    "TO NumLock": "NumLk",
    "TO Base": "Base",
    "¨ (dead)": "¨ (dk)",
    "LShift": "LShft",
    "RShift": "RShft",
    "Symbols": "Sym",
}


def compact_label(text: str) -> str:
    return SHORT_LABELS.get(text, text)


def rotate_point(x: float, y: float, rx: float, ry: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    dx, dy = x - rx, y - ry
    return rx + dx * c - dy * s, ry + dx * s + dy * c


class TotemHUD:
    BG = "#0f1117"
    PANEL = "#171a23"
    PANEL_ALT = "#1d212d"
    BORDER = "#2c3345"
    KEY_BG = "#1e2330"
    KEY_PRESSED = "#233b66"
    KEY_PRESSED_BORDER = "#82b8ff"
    TEXT = "#e6e9f2"
    MUTED = "#8d96ad"
    HOLD = "#f5b963"
    SHIFT = "#c59cff"
    WARN = "#ff6b7a"
    OK = "#4cd98c"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.profile = serve.parse_profile()
        self.vk_map = build_vk_map()
        self.active_layer = 0
        self.auto_layer = True
        self.topmost = tk.BooleanVar(value=True)
        self.dim_alpha = tk.BooleanVar(value=False)
        self.auto_var = tk.BooleanVar(value=True)
        self.shift_active = False
        self.shift_side: str | None = None
        self.pressed_until: dict[int, float] = {}
        self.zmk_active_layers: set[int] = {0}
        self.serial_reader: WinSerialReader | None = None
        self.live_layer_connected = False

        self.root.title("TOTEM HUD — Ækeynox Ergo-L")
        self.root.configure(bg=self.BG)
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)

        self._build_ui()
        self._clear_initial_vk_latches()
        self._render_keys()
        self._poll_keyboard()

    def _build_ui(self) -> None:
        top = tk.Frame(self.root, bg=self.PANEL, padx=8, pady=6)
        top.pack(fill="x")

        self.layer_btns: dict[int, tk.Button] = {}
        layers_row = tk.Frame(top, bg=self.PANEL)
        layers_row.pack(side="left")
        for layer in self.profile["layers"]:
            idx = layer["index"]
            btn = tk.Button(
                layers_row,
                text=f"{idx} {layer['name']}",
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                bd=0,
                padx=6,
                pady=3,
                cursor="hand2",
                command=lambda i=idx: self._select_layer(i),
            )
            btn.pack(side="left", padx=2)
            self.layer_btns[idx] = btn

        controls = tk.Frame(top, bg=self.PANEL)
        controls.pack(side="right")

        tk.Checkbutton(
            controls, text="Auto", variable=self.auto_var,
            command=lambda: setattr(self, "auto_layer", self.auto_var.get()),
            bg=self.PANEL, fg=self.MUTED, selectcolor=self.PANEL_ALT,
            activebackground=self.PANEL, activeforeground=self.TEXT, font=("Segoe UI", 8),
        ).pack(side="left", padx=4)

        tk.Checkbutton(
            controls, text="On Top", variable=self.topmost,
            command=lambda: self.root.attributes("-topmost", self.topmost.get()),
            bg=self.PANEL, fg=self.MUTED, selectcolor=self.PANEL_ALT,
            activebackground=self.PANEL, activeforeground=self.TEXT, font=("Segoe UI", 8),
        ).pack(side="left", padx=4)

        tk.Checkbutton(
            controls, text="85%", variable=self.dim_alpha,
            command=lambda: self.root.attributes("-alpha", 0.85 if self.dim_alpha.get() else 1.0),
            bg=self.PANEL, fg=self.MUTED, selectcolor=self.PANEL_ALT,
            activebackground=self.PANEL, activeforeground=self.TEXT, font=("Segoe UI", 8),
        ).pack(side="left", padx=4)

        # Status & optional ZMK log COM connector
        bar = tk.Frame(self.root, bg=self.BG, padx=8, pady=4)
        bar.pack(fill="x")

        self.mod_labels: dict[str, tk.Label] = {}
        for name in ("Shift", "Ctrl", "Alt", "AltGr", "Win", "CAPS"):
            lbl = tk.Label(
                bar, text=name, font=("Segoe UI", 8, "bold"),
                bg=self.PANEL_ALT, fg=self.MUTED, padx=7, pady=2,
            )
            lbl.pack(side="left", padx=2)
            self.mod_labels[name] = lbl

        self.status_lbl = tk.Label(
            bar, text="Ready — type anywhere", font=("Segoe UI", 8),
            bg=self.BG, fg=self.MUTED, padx=8,
        )
        self.status_lbl.pack(side="left")

        com_box = tk.Frame(bar, bg=self.BG)
        com_box.pack(side="right")
        ports = list_serial_ports() or ["COM3"]
        # Prefer USB CDC ports (typically COM3+) over legacy motherboard COM1
        default_port = next((p for p in reversed(ports) if p != "COM1"), ports[0])
        self.port_var = tk.StringVar(value=default_port)
        self.port_menu = tk.OptionMenu(com_box, self.port_var, *ports)
        self.port_menu.config(
            bg=self.PANEL_ALT, fg=self.TEXT, highlightthickness=0, bd=0, font=("Segoe UI", 8)
        )
        self.port_menu.pack(side="left", padx=2)

        self.com_btn = tk.Button(
            com_box, text="Live Layer COM", font=("Segoe UI", 8),
            bg=self.PANEL_ALT, fg=self.TEXT, relief="flat", padx=7, pady=2,
            command=self._toggle_serial,
        )
        self.com_btn.pack(side="left", padx=2)

        self.canvas = tk.Canvas(self.root, bg=self.BG, highlightthickness=0)
        self.canvas.pack(padx=10, pady=(2, 10))
        self._compute_geometry()
        self._style_layer_tabs()

    def _compute_geometry(self) -> None:
        unit = 56
        gap = 4
        keys = self.profile["physicalLayout"]
        min_x = min_y = float("inf")
        max_x = max_y = float("-inf")
        self.key_polys: list[dict[str, Any]] = []

        for k in keys:
            x = (k["x"] / 100.0) * unit
            y = (k["y"] / 100.0) * unit
            w = (k["w"] / 100.0) * unit - gap
            h = (k["h"] / 100.0) * unit - gap
            rx = (k["rx"] / 100.0) * unit
            ry = (k["ry"] / 100.0) * unit
            rot = k["rot"]
            corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            if rot != 0:
                corners = [rotate_point(px, py, rx, ry, rot) for px, py in corners]
            for px, py in corners:
                min_x, min_y = min(min_x, px), min(min_y, py)
                max_x, max_y = max(max_x, px), max(max_y, py)
            cx = sum(p[0] for p in corners) / 4.0
            cy = sum(p[1] for p in corners) / 4.0
            self.key_polys.append({"index": k["index"], "corners": corners, "cx": cx, "cy": cy})

        pad = 10
        self.offset_x = pad - min_x
        self.offset_y = pad - min_y
        self.canvas.config(width=int(max_x - min_x + pad * 2), height=int(max_y - min_y + pad * 2))

    def _select_layer(self, idx: int) -> None:
        self.active_layer = idx
        self._style_layer_tabs()
        self._render_keys()

    def _style_layer_tabs(self) -> None:
        for idx, btn in self.layer_btns.items():
            active = idx == self.active_layer
            btn.config(
                bg="#6aa9ff" if active else self.PANEL_ALT,
                fg="#0a0d14" if active else self.MUTED,
            )

    def _render_keys(self) -> None:
        self.canvas.delete("all")
        now = time.monotonic()
        bindings = self.profile["layers"][self.active_layer]["bindings"]

        for kp in self.key_polys:
            idx = kp["index"]
            b = bindings[idx]
            kind = b["kind"]
            tap = b.get("tap", {})
            base_txt = tap.get("label", "")
            raw_shift = tap.get("rshift") if (self.shift_side == "right" and tap.get("rshift")) else tap.get("shift", "")
            # Omit redundant uppercase letter hint (a -> A) unless Shift is actively held
            if not self.shift_active and len(base_txt) == 1 and raw_shift == base_txt.upper() and base_txt.isalpha():
                raw_shift = ""

            show_shifted = self.shift_active and bool(raw_shift)
            main_txt = compact_label(raw_shift if show_shifted else base_txt)
            corner_txt = compact_label(base_txt if show_shifted else raw_shift)
            hold_txt = compact_label(b.get("hold", {}).get("label", ""))

            is_pressed = self.pressed_until.get(idx, 0.0) > now
            fill = self.KEY_PRESSED if is_pressed else (self.BG if kind == "none" else self.KEY_BG)
            outline = self.KEY_PRESSED_BORDER if is_pressed else (self.BORDER if kind != "trans" else "#232836")

            pts: list[float] = []
            for px, py in kp["corners"]:
                pts.extend([px + self.offset_x, py + self.offset_y])
            self.canvas.create_polygon(pts, fill=fill, outline=outline, width=1.5)

            cx = kp["cx"] + self.offset_x
            cy = kp["cy"] + self.offset_y
            text_alpha_dim = kind in ("trans", "none")

            if corner_txt:
                self.canvas.create_text(
                    cx, cy - 16, text=corner_txt[:8], anchor="center",
                    fill=self.MUTED if show_shifted else self.SHIFT, font=("Segoe UI", 7, "bold"),
                )
            if main_txt:
                fsize = 10 if len(main_txt) <= 2 else (9 if len(main_txt) <= 5 else 8)
                mcolor = self.MUTED if text_alpha_dim else (self.SHIFT if show_shifted else self.TEXT)
                main_y = cy
                if hold_txt and not corner_txt:
                    main_y = cy - 4
                elif corner_txt and not hold_txt:
                    main_y = cy + 4
                self.canvas.create_text(
                    cx, main_y, text=main_txt[:9], fill=mcolor, font=("Segoe UI", fsize, "bold"),
                )
            if hold_txt:
                self.canvas.create_text(
                    cx, cy + 16, text=hold_txt[:8], fill=self.HOLD, font=("Segoe UI", 7, "bold"),
                )

    def _clear_initial_vk_latches(self) -> None:
        if sys.platform != "win32":
            return
        u32 = ctypes.windll.user32
        for vk in set(self.vk_map.values()):
            u32.GetAsyncKeyState(vk)

    def _binding_matches_vk(self, binding: dict[str, Any], active_vks: set[int], altgr: bool) -> bool:
        if binding["kind"] in ("trans", "none"):
            return False
        tap = binding.get("tap", {})
        code = tap.get("code")
        if code and code in self.vk_map:
            vk = self.vk_map[code]
            if vk in active_vks:
                mods = set(tap.get("mods", []))
                need_altgr = "RA" in mods
                need_shift = bool(mods & {"LS", "RS"})
                if need_altgr == altgr and (not need_shift or self.shift_active):
                    return True
        scode = tap.get("shiftCode")
        if scode and scode in self.vk_map and self.shift_active and not altgr:
            if self.vk_map[scode] in active_vks:
                return True
        return False

    def _poll_keyboard(self) -> None:
        if sys.platform == "win32":
            u32 = ctypes.windll.user32
            lshift = bool(u32.GetAsyncKeyState(0xA0) & 0x8000)
            rshift = bool(u32.GetAsyncKeyState(0xA1) & 0x8000)
            lctrl = bool(u32.GetAsyncKeyState(0xA2) & 0x8000)
            rctrl = bool(u32.GetAsyncKeyState(0xA3) & 0x8000)
            lalt = bool(u32.GetAsyncKeyState(0xA4) & 0x8000)
            ralt = bool(u32.GetAsyncKeyState(0xA5) & 0x8000)
            lwin = bool(u32.GetAsyncKeyState(0x5B) & 0x8000)
            caps = bool(u32.GetKeyState(0x14) & 1)

            self.shift_active = lshift or rshift
            self.shift_side = "right" if rshift and not lshift else ("left" if lshift else None)
            altgr = ralt or (lctrl and lalt)

            mod_state = {
                "Shift": self.shift_active,
                "Ctrl": (lctrl or rctrl) and not altgr,
                "Alt": lalt and not altgr,
                "AltGr": altgr,
                "Win": lwin,
                "CAPS": caps,
            }
            for name, on in mod_state.items():
                if name == "CAPS":
                    self.mod_labels[name].config(
                        bg=self.WARN if on else self.PANEL_ALT,
                        fg="#0a0d14" if on else self.MUTED,
                    )
                else:
                    self.mod_labels[name].config(
                        bg=self.HOLD if on else self.PANEL_ALT,
                        fg="#0a0d14" if on else self.MUTED,
                    )

            active_vks: set[int] = set()
            for vk in set(self.vk_map.values()):
                st = u32.GetAsyncKeyState(vk)
                if (st & 0x8000) or (st & 0x0001):
                    active_vks.add(vk)

            # Ignore raw modifier VKs when searching non-modifier keys unless pressed alone
            non_mod_vks = active_vks - {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x10, 0x11, 0x12}
            search_vks = non_mod_vks if non_mod_vks else active_vks

            if search_vks:
                now = time.monotonic()
                order = [self.active_layer] + [
                    i for i in SEARCH_PRIORITY if i != self.active_layer and i < len(self.profile["layers"])
                ]
                for li in order:
                    hits = [
                        pos
                        for pos, b in enumerate(self.profile["layers"][li]["bindings"])
                        if self._binding_matches_vk(b, search_vks, altgr)
                    ]
                    if hits:
                        if self.auto_layer and not self.live_layer_connected and li != self.active_layer:
                            self.active_layer = li
                            self._style_layer_tabs()
                        if li == self.active_layer:
                            for pos in hits:
                                self.pressed_until[pos] = now + 0.16
                            lbl = self.profile["layers"][li]["bindings"][hits[0]]["tap"].get("label", "")
                            self.status_lbl.config(
                                text=f"{self.profile['layers'][li]['name']} #{','.join(map(str, hits))} ({lbl})"
                            )
                        break

        self._render_keys()
        self.root.after(30, self._poll_keyboard)

    def _toggle_serial(self) -> None:
        if self.serial_reader is not None:
            self.serial_reader.stop()
            self.serial_reader = None
            self.live_layer_connected = False
            self.com_btn.config(text="Live Layer COM", bg=self.PANEL_ALT, fg=self.TEXT)
            self.status_lbl.config(text="COM disconnected")
            return

        port = self.port_var.get()
        self.zmk_active_layers = {0}
        self.serial_reader = WinSerialReader(
            port,
            on_line=lambda line: self.root.after(0, self._on_zmk_log_line, line),
            on_error=lambda err: self.root.after(0, self._on_zmk_log_error, err),
        )
        self.serial_reader.start()
        self.live_layer_connected = True
        self.com_btn.config(text=f"Live: {port}", bg=self.OK, fg="#0a0d14")
        self.status_lbl.config(text=f"Listening for ZMK layer_changed on {port}")

    def _on_zmk_log_line(self, line: str) -> None:
        m = re.search(r"layer_changed:\s*layer\s+(\d+)\s+state\s+(\d+)", line)
        if not m:
            return
        lid, state = int(m.group(1)), int(m.group(2))
        if state:
            self.zmk_active_layers.add(lid)
        else:
            self.zmk_active_layers.discard(lid)
        top_layer = max(self.zmk_active_layers) if self.zmk_active_layers else 0
        if self.auto_layer and top_layer < len(self.profile["layers"]) and top_layer != self.active_layer:
            self._select_layer(top_layer)

    def _on_zmk_log_error(self, err: str) -> None:
        self.live_layer_connected = False
        self.serial_reader = None
        self.com_btn.config(text="Live Layer COM", bg=self.PANEL_ALT, fg=self.TEXT)
        self.status_lbl.config(text=f"COM error: {err}")


def main() -> None:
    root = tk.Tk()
    TotemHUD(root)
    root.mainloop()


if __name__ == "__main__":
    main()
