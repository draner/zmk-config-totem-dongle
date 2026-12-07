#!/usr/bin/env python3
"""Parse the local ZMK Totem + Ækeynox config and serve the visualizer app."""

from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import socketserver
import threading
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
VIS_DIR = Path(__file__).resolve().parent
CACHE_DIR = VIS_DIR / ".cache" / "aekeynox" / "include"

AEKEYNOX_RAW_BASE = (
    "https://raw.githubusercontent.com/OneDeadKey/zmk-config-aekeynox/main/include/"
)

# Standard ZMK US-HID keycode -> French AZERTY Windows output & browser KeyboardEvent.code
# (ZMK sends US-HID scancodes; Windows French AZERTY translates them.)
AZERTY_KEY_MAP: dict[str, dict[str, str]] = {
    # Letters (US HID -> French AZERTY)
    "Q": {"tap": "a", "shift": "A", "code": "KeyQ"},
    "W": {"tap": "z", "shift": "Z", "code": "KeyW"},
    "E": {"tap": "e", "shift": "E", "altgr": "€", "code": "KeyE"},
    "R": {"tap": "r", "shift": "R", "code": "KeyR"},
    "T": {"tap": "t", "shift": "T", "code": "KeyT"},
    "Y": {"tap": "y", "shift": "Y", "code": "KeyY"},
    "U": {"tap": "u", "shift": "U", "code": "KeyU"},
    "I": {"tap": "i", "shift": "I", "code": "KeyI"},
    "O": {"tap": "o", "shift": "O", "code": "KeyO"},
    "P": {"tap": "p", "shift": "P", "code": "KeyP"},
    "A": {"tap": "q", "shift": "Q", "code": "KeyA"},
    "S": {"tap": "s", "shift": "S", "code": "KeyS"},
    "D": {"tap": "d", "shift": "D", "code": "KeyD"},
    "F": {"tap": "f", "shift": "F", "code": "KeyF"},
    "G": {"tap": "g", "shift": "G", "code": "KeyG"},
    "H": {"tap": "h", "shift": "H", "code": "KeyH"},
    "J": {"tap": "j", "shift": "J", "code": "KeyJ"},
    "K": {"tap": "k", "shift": "K", "code": "KeyK"},
    "L": {"tap": "l", "shift": "L", "code": "KeyL"},
    "SEMI": {"tap": "m", "shift": "M", "code": "Semicolon"},
    "Z": {"tap": "w", "shift": "W", "code": "KeyZ"},
    "X": {"tap": "x", "shift": "X", "code": "KeyX"},
    "C": {"tap": "c", "shift": "C", "code": "KeyC"},
    "V": {"tap": "v", "shift": "V", "code": "KeyV"},
    "B": {"tap": "b", "shift": "B", "code": "KeyB"},
    "N": {"tap": "n", "shift": "N", "code": "KeyN"},
    "M": {"tap": ",", "shift": "?", "code": "KeyM"},
    # Number row (US HID -> French AZERTY)
    "N1": {"tap": "&", "shift": "1", "code": "Digit1"},
    "N2": {"tap": "é", "shift": "2", "altgr": "~", "code": "Digit2"},
    "N3": {"tap": "\"", "shift": "3", "altgr": "#", "code": "Digit3"},
    "N4": {"tap": "'", "shift": "4", "altgr": "{", "code": "Digit4"},
    "N5": {"tap": "(", "shift": "5", "altgr": "[", "code": "Digit5"},
    "N6": {"tap": "-", "shift": "6", "altgr": "|", "code": "Digit6"},
    "N7": {"tap": "è", "shift": "7", "altgr": "`", "code": "Digit7"},
    "N8": {"tap": "_", "shift": "8", "altgr": "\\", "code": "Digit8"},
    "N9": {"tap": "ç", "shift": "9", "altgr": "^", "code": "Digit9"},
    "N0": {"tap": "à", "shift": "0", "altgr": "@", "code": "Digit0"},
    # Punctuation & dead keys (US HID -> French AZERTY)
    "MINUS": {"tap": ")", "shift": "°", "altgr": "]", "code": "Minus"},
    "EQUAL": {"tap": "=", "shift": "+", "altgr": "}", "code": "Equal"},
    "PLUS": {"tap": "+", "shift": "+", "code": "Equal"},
    "LBKT": {"tap": "^ (dead)", "shift": "¨ (dead)", "code": "BracketLeft"},
    "LBRC": {"tap": "¨ (dead)", "shift": "¨ (dead)", "code": "BracketLeft"},
    "RBKT": {"tap": "$", "shift": "£", "altgr": "¤", "code": "BracketRight"},
    "BSLH": {"tap": "*", "shift": "µ", "code": "Backslash"},
    "NUHS": {"tap": "*", "shift": "µ", "code": "Backslash"},
    "SQT": {"tap": "ù", "shift": "%", "code": "Quote"},
    "GRAVE": {"tap": "²", "shift": "²", "code": "Backquote"},
    "COMMA": {"tap": ";", "shift": ".", "code": "Comma"},
    "DOT": {"tap": ":", "shift": "/", "code": "Period"},
    "FSLH": {"tap": "!", "shift": "§", "code": "Slash"},
    "NUBS": {"tap": "<", "shift": ">", "code": "IntlBackslash"},
    "PIPE2": {"tap": ">", "shift": ">", "code": "IntlBackslash"},
    "UNDER": {"tap": "°", "shift": "°", "code": "Minus"},
    "PIPE": {"tap": "µ", "shift": "µ", "code": "Backslash"},
    # Non-alpha / control keys
    "SPACE": {"tap": "Space", "code": "Space"},
    "TAB": {"tap": "Tab", "code": "Tab"},
    "ENTER": {"tap": "Enter", "code": "Enter"},
    "RET": {"tap": "Enter", "code": "Enter"},
    "BACKSPACE": {"tap": "Bksp", "code": "Backspace"},
    "BSPC": {"tap": "Bksp", "code": "Backspace"},
    "ESCAPE": {"tap": "Esc", "code": "Escape"},
    "ESC": {"tap": "Esc", "code": "Escape"},
    "DEL": {"tap": "Del", "code": "Delete"},
    "DELETE": {"tap": "Del", "code": "Delete"},
    "INS": {"tap": "Ins", "code": "Insert"},
    "HOME": {"tap": "Home", "code": "Home"},
    "END": {"tap": "End", "code": "End"},
    "PG_UP": {"tap": "PgUp", "code": "PageUp"},
    "PG_DN": {"tap": "PgDn", "code": "PageDown"},
    "LEFT": {"tap": "←", "code": "ArrowLeft"},
    "DOWN": {"tap": "↓", "shift": "↓", "code": "ArrowDown"},
    "UP": {"tap": "↑", "code": "ArrowUp"},
    "RIGHT": {"tap": "→", "code": "ArrowRight"},
    "CAPSLOCK": {"tap": "Caps", "code": "CapsLock"},
    "CAPS": {"tap": "Caps", "code": "CapsLock"},
    "SLCK": {"tap": "ScrLk", "code": "ScrollLock"},
    "PSCRN": {"tap": "PrtSc", "code": "PrintScreen"},
    "LSHIFT": {"tap": "LShift", "code": "ShiftLeft"},
    "LSHFT": {"tap": "LShift", "code": "ShiftLeft"},
    "RSHIFT": {"tap": "RShift", "code": "ShiftRight"},
    "RSHFT": {"tap": "RShift", "code": "ShiftRight"},
    "LCTRL": {"tap": "LCtrl", "code": "ControlLeft"},
    "LCTL": {"tap": "LCtrl", "code": "ControlLeft"},
    "LALT": {"tap": "LAlt", "code": "AltLeft"},
    "RALT": {"tap": "AltGr", "code": "AltRight"},
    "LGUI": {"tap": "Win", "code": "MetaLeft"},
    # Function & media keys
    **{f"F{i}": {"tap": f"F{i}", "code": f"F{i}"} for i in range(1, 13)},
    "C_NEXT": {"tap": "Next", "code": "MediaTrackNext"},
    "C_PREV": {"tap": "Prev", "code": "MediaTrackPrevious"},
    "C_PP": {"tap": "Play", "code": "MediaPlayPause"},
    "C_MUTE": {"tap": "Mute", "code": "AudioVolumeMute"},
    "C_VOL_UP": {"tap": "Vol+", "code": "AudioVolumeUp"},
    "C_VOL_DN": {"tap": "Vol-", "code": "AudioVolumeDown"},
    "C_BRI_UP": {"tap": "Bri+"},
    "C_BRI_DN": {"tap": "Bri-"},
    "C_AL_LOCK": {"tap": "Lock"},
}

MOD_LABELS = {
    "LGUI": "Win",
    "RGUI": "RWin",
    "LCTL": "Ctrl",
    "LCTRL": "Ctrl",
    "RCTL": "RCtrl",
    "LALT": "Alt",
    "RALT": "AltGr",
    "LSHFT": "Shift",
    "LSHIFT": "Shift",
    "LSFT": "Shift",
    "RSHFT": "RShift",
    "RSHIFT": "RShift",
    "RSFT": "RShift",
    "LS": "Shift",
    "RS": "RShift",
    "LC": "Ctrl",
    "LA": "Alt",
    "LG": "Win",
    "RA": "AltGr",
}

DIGRAPH_LABELS = {
    ("RA(N7)", "SPACE"): ("`", "Backtick (dead grave + Space)"),
    ("RA(N2)", "SPACE"): ("~", "Tilde (dead tilde + Space)"),
    ("LBKT", "Q"): ("â", "a circumflex"),
    ("LBKT", "LS(Q)"): ("Â", "A circumflex"),
    ("LBKT", "RS(Q)"): ("Â", "A circumflex"),
    ("LBKT", "E"): ("ê", "e circumflex"),
    ("LBKT", "LS(E)"): ("Ê", "E circumflex"),
    ("LBKT", "RS(E)"): ("Ê", "E circumflex"),
    ("LBKT", "I"): ("î", "i circumflex"),
    ("LBKT", "LS(I)"): ("Î", "I circumflex"),
    ("LBKT", "RS(I)"): ("Î", "I circumflex"),
    ("LBKT", "O"): ("ô", "o circumflex"),
    ("LBKT", "LS(O)"): ("Ô", "O circumflex"),
    ("LBKT", "RS(O)"): ("Ô", "O circumflex"),
    ("LBKT", "U"): ("û", "u circumflex"),
    ("LBKT", "LS(U)"): ("Û", "U circumflex"),
    ("LBKT", "RS(U)"): ("Û", "U circumflex"),
    ("LBRC", "I"): ("ï", "i diaeresis"),
    ("LBRC", "LS(I)"): ("Ï", "I diaeresis"),
    ("LBRC", "RS(I)"): ("Ï", "I diaeresis"),
    ("RA(N7)", "LS(Q)"): ("À", "A grave"),
    ("RA(N7)", "LS(E)"): ("È", "E grave"),
    ("RA(N7)", "LS(U)"): ("Ù", "U grave"),
    ("RA(N2)", "N"): ("ñ", "n tilde"),
    ("RA(N2)", "LS(N)"): ("Ñ", "N tilde"),
    ("RA(N2)", "RS(N)"): ("Ñ", "N tilde"),
    ("O", "E"): ("œ", "Digraph fallback: o+e (enable CP1252 for œ)"),
    ("LS(O)", "LS(E)"): ("Œ", "Digraph fallback: O+E (enable CP1252 for Œ)"),
    ("Q", "E"): ("æ", "Digraph fallback: a+e (enable CP1252 for æ)"),
    ("LS(Q)", "LS(E)"): ("Æ", "Digraph fallback: A+E (enable CP1252 for Æ)"),
    ("S", "S"): ("ß", "Digraph fallback: s+s (enable CP1252 for ß)"),
    ("N6", "N6"): ("– / —", "Digraph fallback: -- (enable CP1252 for dash)"),
}


def ensure_aekeynox_cached(force: bool = False) -> None:
    """Download needed Ækeynox include files into visualizer/.cache/aekeynox if missing."""
    rel_paths = [
        "aekeynox/selenium.keymap",
        "aekeynox/defaults.h",
        "aekeynox/bindings.h",
        "aekeynox/aliases.h",
        "aekeynox/outer_keys.h",
        "aekeynox/hold_taps.dtsi",
        "aekeynox/mappings.dtsi",
        "aekeynox/aliases/azerty.h",
        "aekeynox/aliases/dead_keys.h",
        "aekeynox/emulations/ergol.dtsi",
        "aekeynox/emulations/nbsp.dtsi",
        "aekeynox/emulations/ergol_num.dtsi",
    ]
    for rel in rel_paths:
        dest = CACHE_DIR / rel
        if dest.exists() and not force:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = AEKEYNOX_RAW_BASE + rel
        urllib.request.urlretrieve(url, dest)


def strip_comments(text: str) -> str:
    """Remove C/DTS // and /* */ comments while preserving line count/newlines."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end == -1:
                break
            out.append("\n" * text[i : end + 2].count("\n"))
            i = end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def join_continuations(text: str) -> list[str]:
    """Join backslash-continued lines cleanly."""
    lines: list[str] = []
    buf = ""
    for raw in text.splitlines():
        stripped = raw.rstrip()
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
        else:
            lines.append(buf + raw)
            buf = ""
    if buf:
        lines.append(buf)
    return lines


class MiniCPP:
    """Minimal C preprocessor supporting macros, conditionals, token-pasting, and local includes."""

    def __init__(self, include_dirs: list[Path]) -> None:
        self.include_dirs = include_dirs
        self.macros: dict[str, tuple[list[str] | None, str]] = {}

    def _resolve_include(self, target: str, current_dir: Path, is_system: bool) -> Path | None:
        if not is_system:
            cand = current_dir / target
            if cand.exists():
                return cand
        for d in self.include_dirs:
            cand = d / target
            if cand.exists():
                return cand
        return None

    def _eval_cond(self, expr: str) -> bool:
        expr = expr.strip()

        def repl_defined(m: re.Match[str]) -> str:
            name = m.group(1) or m.group(2)
            return "1" if name in self.macros else "0"

        expr = re.sub(r"\bdefined\s*\(\s*(\w+)\s*\)|\bdefined\s+(\w+)", repl_defined, expr)
        # Replace remaining macro names with their numeric value or 0
        def repl_ident(m: re.Match[str]) -> str:
            ident = m.group(0)
            if ident in ("and", "or", "not"):
                return ident
            val = self.macros.get(ident)
            if val is None:
                return "0"
            body = val[1].strip()
            return body if re.fullmatch(r"-?\d+", body) else "1"

        expr = expr.replace("&&", " and ").replace("||", " or ")
        expr = re.sub(r"!(?!=)", " not ", expr)
        expr = re.sub(r"\b[A-Za-z_]\w*\b", repl_ident, expr)
        try:
            return bool(eval(expr, {"__builtins__": {}}, {}))
        except Exception:
            return False

    @staticmethod
    def _split_args(arg_str: str) -> list[str]:
        args: list[str] = []
        depth = 0
        cur: list[str] = []
        for ch in arg_str:
            if ch == "(":
                depth += 1
                cur.append(ch)
            elif ch == ")":
                depth -= 1
                cur.append(ch)
            elif ch == "," and depth == 0:
                args.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        if cur or args:
            args.append("".join(cur).strip())
        return args

    def expand(self, text: str, depth: int = 0) -> str:
        if depth > 25:
            return text
        out: list[str] = []
        i = 0
        n = len(text)
        in_str = False
        while i < n:
            ch = text[i]
            if in_str:
                out.append(ch)
                if ch == '"':
                    in_str = False
                i += 1
                continue
            if ch == '"':
                in_str = True
                out.append(ch)
                i += 1
                continue
            if ch.isalpha() or ch == "_":
                j = i + 1
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                ident = text[i:j]
                # Special Zephyr OS_SELECT helper: COND_CODE_1(IS_EMPTY(x), (a), (b))
                if ident == "COND_CODE_1":
                    k = j
                    while k < n and text[k].isspace():
                        k += 1
                    if k < n and text[k] == "(":
                        end = self._find_paren(text, k)
                        if end != -1:
                            args = self._split_args(text[k + 1 : end])
                            if len(args) == 3:
                                cond = self.expand(args[0], depth + 1).strip()
                                branch = args[1] if cond == "1" else args[2]
                                branch = branch.strip()
                                if branch.startswith("(") and branch.endswith(")"):
                                    branch = branch[1:-1]
                                out.append(self.expand(branch, depth + 1))
                                i = end + 1
                                continue
                if ident == "IS_EMPTY":
                    k = j
                    while k < n and text[k].isspace():
                        k += 1
                    if k < n and text[k] == "(":
                        end = self._find_paren(text, k)
                        if end != -1:
                            inner = text[k + 1 : end].strip()
                            out.append("1" if inner == "" else "0")
                            i = end + 1
                            continue
                macro = self.macros.get(ident)
                if macro is not None:
                    params, body = macro
                    if params is None:
                        out.append(self.expand(body, depth + 1))
                        i = j
                        continue
                    k = j
                    while k < n and text[k].isspace():
                        k += 1
                    if k < n and text[k] == "(":
                        end = self._find_paren(text, k)
                        if end != -1:
                            raw_args = self._split_args(text[k + 1 : end])
                            if len(raw_args) == len(params):
                                sub = body
                                # Handle ## token pasting first
                                for pname, aval in zip(params, raw_args):
                                    sub = re.sub(rf"\b{re.escape(pname)}\s*##\s*", aval, sub)
                                    sub = re.sub(rf"\s*##\s*\b{re.escape(pname)}\b", aval, sub)
                                for pname, aval in zip(params, raw_args):
                                    exp_arg = self.expand(aval, depth + 1)
                                    sub = re.sub(rf"\b{re.escape(pname)}\b", lambda _: exp_arg, sub)
                                out.append(self.expand(sub, depth + 1))
                                i = end + 1
                                continue
                out.append(ident)
                i = j
            else:
                out.append(ch)
                i += 1
        return "".join(out)

    @staticmethod
    def _find_paren(text: str, start: int) -> int:
        depth = 0
        for idx in range(start, len(text)):
            if text[idx] == "(":
                depth += 1
            elif text[idx] == ")":
                depth -= 1
                if depth == 0:
                    return idx
        return -1

    def process_file(self, path: Path) -> str:
        raw = strip_comments(path.read_text(encoding="utf-8"))
        lines = join_continuations(raw)
        stack: list[tuple[bool, bool]] = []  # (currently_active, branch_taken)
        out: list[str] = []
        pending_buf: list[str] = []
        paren_depth = 0

        def is_active() -> bool:
            return all(a for a, _ in stack)

        def flush_pending() -> None:
            nonlocal pending_buf, paren_depth
            if pending_buf:
                out.append(self.expand("\n".join(pending_buf)))
                pending_buf = []
                paren_depth = 0

        for line in lines:
            s = line.lstrip()
            if s.startswith("#"):
                flush_pending()
                directive = s[1:].strip()
                if directive.startswith("ifdef "):
                    cond = directive[6:].strip() in self.macros
                    parent = is_active()
                    stack.append((parent and cond, cond))
                elif directive.startswith("ifndef "):
                    cond = directive[7:].strip() not in self.macros
                    parent = is_active()
                    stack.append((parent and cond, cond))
                elif directive.startswith("if "):
                    parent = is_active()
                    cond = self._eval_cond(directive[3:]) if parent else False
                    stack.append((parent and cond, cond))
                elif directive.startswith("elif "):
                    if stack:
                        _, taken = stack.pop()
                        parent = is_active()
                        cond = (not taken) and parent and self._eval_cond(directive[5:])
                        stack.append((cond, taken or cond))
                elif directive.startswith("elifdef "):
                    if stack:
                        _, taken = stack.pop()
                        parent = is_active()
                        cond = (not taken) and parent and (directive[8:].strip() in self.macros)
                        stack.append((cond, taken or cond))
                elif directive.startswith("else"):
                    if stack:
                        _, taken = stack.pop()
                        parent = is_active()
                        cond = (not taken) and parent
                        stack.append((cond, True))
                elif directive.startswith("endif"):
                    if stack:
                        stack.pop()
                elif not is_active():
                    continue
                elif directive.startswith("define "):
                    rest = directive[7:].strip()
                    m = re.match(r"^([A-Za-z_]\w*)\(([^)]*)\)\s*(.*)$", rest)
                    if m:
                        params = [p.strip() for p in m.group(2).split(",") if p.strip()]
                        self.macros[m.group(1)] = (params, m.group(3).strip())
                    else:
                        m2 = re.match(r"^([A-Za-z_]\w*)(?:\s+(.*))?$", rest)
                        if m2:
                            self.macros[m2.group(1)] = (None, (m2.group(2) or "").strip())
                elif directive.startswith("undef "):
                    self.macros.pop(directive[6:].strip(), None)
                elif directive.startswith("include "):
                    inc = directive[8:].strip()
                    m = re.match(r'^([<"])([^>"]+)[>"]', inc)
                    if m:
                        target_path = self._resolve_include(
                            m.group(2), path.parent, m.group(1) == "<"
                        )
                        if target_path is not None:
                            out.append(self.process_file(target_path))
                continue

            if is_active():
                pending_buf.append(line)
                in_str = False
                for ch in line:
                    if ch == '"':
                        in_str = not in_str
                    elif not in_str:
                        if ch == "(":
                            paren_depth += 1
                        elif ch == ")" and paren_depth > 0:
                            paren_depth -= 1
                if paren_depth == 0:
                    flush_pending()
        flush_pending()
        return "\n".join(out)


def parse_physical_layout(dtsi_path: Path) -> list[dict[str, Any]]:
    """Extract 38 key physical attributes from totem-layouts.dtsi."""
    text = strip_comments(dtsi_path.read_text(encoding="utf-8"))
    num_pat = r"\(?(-?\d+)\)?"
    pattern = re.compile(
        r"<&key_physical_attrs\s+"
        + r"\s+".join([num_pat] * 7)
        + r">"
    )
    keys = []
    for idx, m in enumerate(pattern.finditer(text)):
        w, h, x, y, rot, rx, ry = (int(g) for g in m.groups())
        keys.append(
            {
                "index": idx,
                "w": w,
                "h": h,
                "x": x,
                "y": y,
                "rot": rot / 100.0,
                "rx": rx,
                "ry": ry,
            }
        )
    return keys


def split_tokens_parens(text: str) -> list[str]:
    """Split text on whitespace outside parentheses."""
    tokens: list[str] = []
    cur_tok: list[str] = []
    depth = 0
    for ch in text.replace("\n", " "):
        if ch == "(":
            depth += 1
            cur_tok.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            cur_tok.append(ch)
        elif ch.isspace() and depth == 0:
            if cur_tok:
                tokens.append("".join(cur_tok))
                cur_tok = []
        else:
            cur_tok.append(ch)
    if cur_tok:
        tokens.append("".join(cur_tok))
    return tokens


def split_bindings(block: str) -> list[str]:
    """Split a ZMK < ... > bindings block into individual '&...' bindings."""
    tokens = split_tokens_parens(block)
    items: list[str] = []
    cur: list[str] = []
    for tok in tokens:
        if tok.startswith("&"):
            if cur:
                items.append(" ".join(cur))
            cur = [tok]
        else:
            cur.append(tok)
    if cur:
        items.append(" ".join(cur))
    return items


def eval_int(expr: str) -> int:
    """Safely evaluate integer expressions like '(2)' or '(8 + 1)'."""
    s = expr.strip()
    if re.fullmatch(r"[\d\s+\-*/()]+", s):
        return int(eval(s, {"__builtins__": {}}, {}))
    raise ValueError(f"Non-integer expression: {expr}")


def unwrap_kp(arg: str) -> tuple[list[str], str]:
    """Extract modifier wrappers like LS(RA(N4)) -> (['LS', 'RA'], 'N4')."""
    mods: list[str] = []
    s = arg.strip()
    while s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
    while True:
        m = re.fullmatch(r"(LS|RS|LC|RC|LA|RA|LG|RG)\((.+)\)", s)
        if not m:
            break
        mods.append(m.group(1))
        s = m.group(2).strip()
        while s.startswith("(") and s.endswith(")"):
            s = s[1:-1].strip()
    return mods, s


def describe_kp(arg: str, layer_names: dict[int, str]) -> dict[str, Any]:
    mods, base = unwrap_kp(arg)
    info = AZERTY_KEY_MAP.get(base, {"tap": base})
    tap = info["tap"]
    shift_out = info.get("shift")
    code = info.get("code")
    note = ""

    if not mods:
        return {"label": tap, "shift": shift_out, "code": code, "mods": [], "output": tap}

    mod_set = set(mods)
    if mod_set == {"LS"} or mod_set == {"RS"}:
        out = info.get("shift", f"Shift+{tap}")
        return {"label": out, "code": code, "mods": mods, "output": out}
    if mod_set == {"RA"}:
        out = info.get("altgr", f"AltGr+{tap}")
        return {"label": out, "code": code, "mods": mods, "output": out}

    readable = "+".join(MOD_LABELS.get(m, m) for m in mods) + "+" + tap
    return {"label": readable, "code": code, "mods": mods, "output": None, "note": note}


def describe_binding(
    raw: str,
    behaviors: dict[str, tuple[str, list[str]]],
    layer_names: dict[int, str],
) -> dict[str, Any]:
    parts = split_tokens_parens(raw)
    beh = parts[0][1:] if parts[0].startswith("&") else parts[0]
    args = parts[1:]

    if beh == "trans":
        return {"raw": raw, "kind": "trans", "tap": {"label": "▽"}}
    if beh == "none":
        return {"raw": raw, "kind": "none", "tap": {"label": ""}}
    if beh == "kp" and args:
        return {"raw": raw, "kind": "key", "tap": describe_kp(args[0], layer_names)}
    if beh == "hrm" and len(args) >= 2:
        mod_label = MOD_LABELS.get(args[0], args[0])
        tap = describe_kp(args[1], layer_names)
        return {
            "raw": raw,
            "kind": "hrm",
            "tap": tap,
            "hold": {"type": "mod", "mod": args[0], "label": mod_label},
        }
    if beh in ("lt", "sc", "mt") and len(args) >= 2:
        if beh == "mt":
            mod_label = MOD_LABELS.get(args[0], args[0])
            tap = describe_kp(args[1], layer_names)
            return {
                "raw": raw,
                "kind": "hrm",
                "tap": tap,
                "hold": {"type": "mod", "mod": args[0], "label": mod_label},
            }
        lidx = eval_int(args[0])
        lname = layer_names.get(lidx, f"L{lidx}")
        tap = describe_kp(args[1], layer_names)
        return {
            "raw": raw,
            "kind": "lt",
            "tap": tap,
            "hold": {"type": "layer", "layerIndex": lidx, "label": lname},
        }
    if beh == "ltsp" and args:
        lidx = eval_int(args[0])
        lname = layer_names.get(lidx, f"L{lidx}")
        return {
            "raw": raw,
            "kind": "lt",
            "tap": {"label": "Space", "shift": "NBSP", "code": "Space", "mods": [], "output": "Space"},
            "hold": {"type": "layer", "layerIndex": lidx, "label": lname},
        }
    if beh in ("mo", "to", "sl") and args:
        lidx = eval_int(args[0])
        lname = layer_names.get(lidx, f"L{lidx}")
        return {
            "raw": raw,
            "kind": "layer",
            "tap": {"label": f"{beh.upper()} {lname}"},
            "hold": {"type": "layer", "layerIndex": lidx, "label": lname},
        }
    if beh == "osl" and args:
        lidx = eval_int(args[0])
        lname = layer_names.get(lidx, f"L{lidx}")
        return {
            "raw": raw,
            "kind": "layer",
            "tap": {"label": f"1-Shot {lname}"},
            "hold": {"type": "layer", "layerIndex": lidx, "label": lname},
        }
    if beh == "bsl" and len(args) >= 2:
        lidx = eval_int(args[0])
        lname = layer_names.get(lidx, f"L{lidx}")
        return {
            "raw": raw,
            "kind": "layer",
            "tap": {"label": f"1-Shot {lname}"},
            "hold": {"type": "layer", "layerIndex": lidx, "label": lname},
        }
    if beh in ("lbsk", "bsk") and len(args) >= 2:
        mod_arg = args[0].strip("()")
        mod_label = MOD_LABELS.get(mod_arg, mod_arg)
        return {
            "raw": raw,
            "kind": "hrm",
            "tap": {"label": f"1-Shot {mod_label}"},
            "hold": {"type": "mod", "mod": mod_arg, "label": mod_label},
        }
    if beh == "shift_caps":
        return {
            "raw": raw,
            "kind": "mod_morph",
            "tap": {"label": "1-Shot Shift", "shift": "CapsWord", "code": "ShiftLeft", "output": "Shift"},
            "hold": {"type": "mod", "mod": "LSHIFT", "label": "Shift"},
        }
    if beh == "sym_shift_altgr":
        return {
            "raw": raw,
            "kind": "layer",
            "tap": {"label": "Sym", "shift": "Shift+AltGr"},
            "hold": {"type": "layer", "layerIndex": 2, "label": layer_names.get(2, "Symbols")},
        }
    if beh == "nbspace":
        return {
            "raw": raw,
            "kind": "key",
            "tap": {"label": "Space", "shift": "NBSP", "code": "Space", "output": "Space"},
        }
    if beh == "digraph" and len(args) >= 2:
        lbl, note = DIGRAPH_LABELS.get((args[0], args[1]), (f"{args[0]}+{args[1]}", ""))
        return {
            "raw": raw,
            "kind": "macro",
            "tap": {"label": lbl, "output": lbl if len(lbl) == 1 else None, "note": note},
        }
    if beh in ("alt01xx", "alt02xx") and len(args) >= 2:
        m1 = re.fullmatch(r"KP_N(\d)", args[0])
        m2 = re.fullmatch(r"KP_N(\d)", args[1])
        if m1 and m2:
            base = 100 if beh == "alt01xx" else 200
            code_num = base + int(m1.group(1)) * 10 + int(m2.group(1))
            ch = "NBSP" if code_num == 160 else bytes([code_num]).decode("cp1252", errors="replace")
            return {
                "raw": raw,
                "kind": "macro",
                "tap": {
                    "label": ch,
                    "output": ch if len(ch) == 1 else None,
                    "note": f"Windows Alt+0{code_num} (requires NumLock ON)",
                },
            }
    if beh == "ellipsis":
        return {"raw": raw, "kind": "macro", "tap": {"label": "…", "note": "Three dots (...)"}}
    if beh == "msc" and args:
        arrows = {"SCRL_LEFT": "Scr←", "SCRL_DOWN": "Scr↓", "SCRL_UP": "Scr↑", "SCRL_RIGHT": "Scr→"}
        return {"raw": raw, "kind": "key", "tap": {"label": arrows.get(args[0], args[0])}}
    if beh in ("vim_prev", "vim_next"):
        lbl = "Alt+←" if beh == "vim_prev" else "Alt+→"
        return {"raw": raw, "kind": "mod_morph", "tap": {"label": lbl}}
    if beh == "bt" and args:
        return {"raw": raw, "kind": "system", "tap": {"label": "BT " + " ".join(args)}}
    if beh == "bt_sel1_clr":
        return {"raw": raw, "kind": "system", "tap": {"label": "BT 1", "shift": "BT Clr"}}
    if beh in ("sys_reset", "bootloader", "studio_unlock"):
        nice = {"sys_reset": "Reset", "bootloader": "Boot", "studio_unlock": "Unlock"}[beh]
        return {"raw": raw, "kind": "system", "tap": {"label": nice}}

    # Resolve TWO_LEVEL_KEY / THREE_LEVEL_KEY mod-morphs parsed from DTS
    if beh in behaviors:
        btype, sub = behaviors[beh]
        if btype == "two_level" and len(sub) == 2:
            t = describe_binding(sub[0], behaviors, layer_names)["tap"]
            s = describe_binding(sub[1], behaviors, layer_names)["tap"]
            return {
                "raw": raw,
                "kind": "mod_morph",
                "tap": {
                    "label": t["label"],
                    "shift": s["label"],
                    "code": t.get("code"),
                    "mods": t.get("mods", []),
                    "output": t.get("output"),
                    "shiftCode": s.get("code"),
                    "shiftMods": s.get("mods", []),
                    "shiftOutput": s.get("output"),
                },
            }
        if btype == "three_level" and len(sub) == 3:
            t = describe_binding(sub[0], behaviors, layer_names)["tap"]
            ls = describe_binding(sub[1], behaviors, layer_names)["tap"]
            rs = describe_binding(sub[2], behaviors, layer_names)["tap"]
            return {
                "raw": raw,
                "kind": "mod_morph",
                "tap": {
                    "label": t["label"],
                    "shift": ls["label"],
                    "rshift": rs["label"],
                    "code": t.get("code"),
                    "mods": t.get("mods", []),
                    "output": t.get("output"),
                    "shiftCode": ls.get("code"),
                    "shiftMods": ls.get("mods", []),
                    "shiftOutput": ls.get("output"),
                    "note": f"Base: {t['label']} | LShift: {ls['label']} | RShift: {rs['label']}",
                },
            }

    return {"raw": raw, "kind": "unknown", "tap": {"label": raw}}


def iter_dts_blocks(text: str, header_re: str) -> list[tuple[re.Match[str], str]]:
    """Find `header { ... };` blocks using brace depth instead of fragile regexes."""
    results: list[tuple[re.Match[str], str]] = []
    pos = 0
    pat = re.compile(header_re)
    while pos < len(text):
        m = pat.search(text, pos)
        if not m:
            break
        brace_start = text.find("{", m.end() - 1)
        if brace_start == -1:
            break
        depth = 0
        in_str = False
        i = brace_start
        end = -1
        while i < len(text):
            ch = text[i]
            if in_str:
                if ch == "\\" and i + 1 < len(text):
                    i += 2
                    continue
                if ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
            i += 1
        if end == -1:
            break
        results.append((m, text[brace_start + 1 : end]))
        pos = end + 1
    return results


def parse_profile(refresh_cache: bool = False) -> dict[str, Any]:
    ensure_aekeynox_cached(force=refresh_cache)
    cpp = MiniCPP([CACHE_DIR, ROOT_DIR / "config"])
    preprocessed = cpp.process_file(ROOT_DIR / "config" / "totem.keymap")

    # Parse TWO_LEVEL_KEY / THREE_LEVEL_KEY behaviors produced in DTS
    behaviors: dict[str, tuple[str, list[str]]] = {}
    right_bindings: dict[str, list[str]] = {}
    for _, beh_body in iter_dts_blocks(preprocessed, r"\bbehaviors\s*\{"):
        for m, body in iter_dts_blocks(beh_body, r"(?:(\w+)\s*:\s*)?(\w+)\s*\{"):
            name = m.group(1) or m.group(2)
            if 'compatible = "zmk,behavior-mod-morph"' not in body and 'compatible="zmk,behavior-mod-morph"' not in body:
                continue
            bd = re.search(r"bindings\s*=\s*(.+?);", body, re.S)
            if not bd:
                continue
            items = [x.strip().strip("<>").strip() for x in bd.group(1).split(",")]
            if name.endswith("_right") and len(items) == 2:
                right_bindings[name] = items
            elif len(items) == 2:
                if items[0].startswith("&") and items[0][1:] in right_bindings:
                    r_items = right_bindings[items[0][1:]]
                    behaviors[name] = ("three_level", [r_items[0], items[1], r_items[1]])
                elif items[0].startswith("&") and items[0][1:].endswith("_right"):
                    behaviors[name] = ("three_level_pending", items)
                else:
                    behaviors[name] = ("two_level", items)
    for name, (btype, items) in list(behaviors.items()):
        if btype == "three_level_pending":
            rname = items[0][1:]
            if rname in right_bindings:
                r_items = right_bindings[rname]
                behaviors[name] = ("three_level", [r_items[0], items[1], r_items[1]])

    # Parse layers in keymap blocks (preserving declaration order + &override blocks)
    layers_by_label: dict[str, dict[str, Any]] = {}
    layer_order: list[str] = []

    for _, km_body in iter_dts_blocks(preprocessed, r"\bkeymap\s*\{"):
        for lm, body in iter_dts_blocks(km_body, r"(?:(\w+)\s*:\s*)?(\w+)\s*\{"):
            label = lm.group(1) or lm.group(2)
            dn = re.search(r'display-name\s*=\s*"([^"]+)"', body)
            bd = re.search(r"bindings\s*=\s*<([^>]+)>", body, re.S)
            if bd:
                if label not in layers_by_label:
                    layer_order.append(label)
                layers_by_label[label] = {
                    "id": label,
                    "name": dn.group(1) if dn else label,
                    "rawBindings": split_bindings(bd.group(1)),
                }

    # Apply &layer_label { ... }; overrides
    for om, body in iter_dts_blocks(preprocessed, r"&(\w+)\s*\{"):
        label = om.group(1)
        if label in layers_by_label:
            dn = re.search(r'display-name\s*=\s*"([^"]+)"', body)
            bd = re.search(r"bindings\s*=\s*<([^>]+)>", body, re.S)
            if dn:
                layers_by_label[label]["name"] = dn.group(1)
            if bd:
                layers_by_label[label]["rawBindings"] = split_bindings(bd.group(1))

    layer_names = {idx: layers_by_label[lbl]["name"] for idx, lbl in enumerate(layer_order)}

    # Special display adjustments for Ergo-L 1dk & 1dkShift (which use 1dk label on apos)
    if "apos" in behaviors and behaviors["apos"][0] == "three_level":
        # Override apos tap/rshift labels cleanly so UI shows ★ (1dk)
        behaviors["apos_pretty"] = behaviors["apos"]

    layers: list[dict[str, Any]] = []
    for idx, lbl in enumerate(layer_order):
        entry = layers_by_label[lbl]
        bindings = [describe_binding(b, behaviors, layer_names) for b in entry["rawBindings"]]
        # Make &apos label crisp (★ 1dk)
        for b in bindings:
            if b["raw"] == "&apos":
                b["tap"]["label"] = "★ 1dk"
                b["tap"]["shift"] = "!"
                b["tap"]["rshift"] = "1dkShift"
        layers.append({"index": idx, "id": lbl, "name": entry["name"], "bindings": bindings})

    # Parse combos
    combos: list[dict[str, Any]] = []
    for cm in re.finditer(r"(combo_\w+)\s*\{([^}]+)\}", preprocessed, re.S):
        cname, cbody = cm.group(1), cm.group(2)
        pos_m = re.search(r"key-positions\s*=\s*<([^>]+)>", cbody)
        bind_m = re.search(r"bindings\s*=\s*<([^>]+)>", cbody)
        to_m = re.search(r"timeout-ms\s*=\s*<(\d+)>", cbody)
        if pos_m and bind_m:
            positions = [int(x) for x in pos_m.group(1).split()]
            desc = describe_binding(bind_m.group(1).strip(), behaviors, layer_names)
            combos.append(
                {
                    "id": cname,
                    "positions": positions,
                    "timeoutMs": int(to_m.group(1)) if to_m else 50,
                    "binding": desc,
                }
            )

    physical = parse_physical_layout(
        ROOT_DIR / "config" / "boards" / "shields" / "totem" / "totem-layouts.dtsi"
    )

    settings = {
        "hostLayout": "AZERTY" if "KB_LAYOUT_AZERTY" in cpp.macros else "OTHER",
        "os": "macOS" if "MACOS" in cpp.macros else ("Linux" if "LINUX" in cpp.macros else "Windows"),
        "emulation": "Ergo-L" if "KB_EMULATION_ERGOL" in cpp.macros else "None",
        "holdTapMode": "Home Row Mods" if "HT_HOME_ROW_MODS" in cpp.macros else "Other",
        "tappingTermMs": int(cpp.macros["TAPPING_TERM"][1]) if "TAPPING_TERM" in cpp.macros else 200,
        "quickTapMs": int(cpp.macros["QUICK_TAP"][1]) if "QUICK_TAP" in cpp.macros else 150,
        "cp1252AltCodes": "ENABLE_CP1252_ALT_CODES" in cpp.macros,
    }

    return {
        "keyboard": "TOTEM (38 keys + nice!nano dongle)",
        "settings": settings,
        "physicalLayout": physical,
        "layers": layers,
        "combos": combos,
    }


def make_handler() -> type[http.server.SimpleHTTPRequestHandler]:
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(VIS_DIR), **kwargs)

        def do_GET(self) -> None:
            if self.path.split("?")[0] == "/profile.json":
                payload = json.dumps(parse_profile(), ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            super().do_GET()

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Totem Ækeynox Visualizer & Validator")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--refresh", action="store_true", help="Re-fetch Ækeynox headers from GitHub")
    parser.add_argument("--export-only", action="store_true", help="Write visualizer/profile.json and exit")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    profile = parse_profile(refresh_cache=args.refresh)
    out_file = VIS_DIR / "profile.json"
    out_file.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Synced {len(profile['layers'])} layers, {len(profile['physicalLayout'])} keys, {len(profile['combos'])} combos.")

    if args.export_only:
        return

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", args.port), make_handler()) as httpd:
        url = f"http://127.0.0.1:{args.port}/"
        print(f"Serving Totem Visualizer at {url} (Ctrl+C to stop)")
        if not args.no_open:
            threading.Timer(0.4, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
