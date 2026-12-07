# zmk-config-totem-dongle

ZMK firmware configuration for a **38-key TOTEM** split wireless keyboard with a **nice!nano dongle + OLED display**, configured with the latest **Ækeynox / Selenium** defaults emulating **Ergo-L** on a **Windows French AZERTY** host.

> **Windows setup:** Keep your Windows keyboard input language set to **French (AZERTY)** and keep **NumLock ON** (required by `ENABLE_CP1252_ALT_CODES` for `É`, `Ç`, `œ`, `æ`, `ß`, `«`, `»`, `–`, `—`, `…`, `•`).

---

## Where to Learn & Official Documentation

- **Ergo-L Layout & Typing Tutor:** [ergol.org](https://ergol.org/) — interactive typing lessons, finger placement, and the `★ 1dk` dead key.
- **Selenium Layer System:** [onedeadkey.github.io/selenium](https://onedeadkey.github.io/selenium) — visual guide to the `Base`, `Symbols`, `NavNum`, `FnMedia` layers and hold-tap progression (**EZ** → **TT** → **HRM**).
- **Ækeynox Configuration Guide:** [OneDeadKey/zmk-config-aekeynox](https://github.com/OneDeadKey/zmk-config-aekeynox/blob/main/include/aekeynox/README.md) — options reference for [`config/aekeynox_settings.h`](config/aekeynox_settings.h).

---

## Hardware & Firmware Architecture

Defined in [`build.yaml`](build.yaml), [`config/west.yml`](config/west.yml), and [`config/boards/shields/totem/totem_dongle.conf`](config/boards/shields/totem/totem_dongle.conf):

| Component | Board | Shield / Snippet | Notes |
| --- | --- | --- | --- |
| Left Half | `xiao_ble//zmk` | `totem_left` | Peripheral (`CONFIG_ZMK_SLEEP=y`, 15 min idle) |
| Right Half | `xiao_ble//zmk` | `totem_right` | Peripheral (`CONFIG_ZMK_SLEEP=y`, 15 min idle) |
| Dongle | `nice_nano//zmk` | `totem_dongle dongle_display` + `studio-rpc-usb-uart` | Central (`CONFIG_ZMK_SLEEP=n`, `CONFIG_ZMK_POINTING=y`, `CONFIG_ZMK_STUDIO=y`), SH1106 OLED |
| Reset UF2s | `xiao_ble//zmk`, `nice_nano//zmk` | `settings_reset` | Pairing/reset utility firmware |

- **ZMK Modules (`config/west.yml`):** Uses `Nuclear-Squid/zmk` (`aekeynox`), `zmk-behavior-dead-key`, `zmk-behavior-mod-hold`, `englmaxi/zmk-dongle-display`, and `OneDeadKey/zmk-config-aekeynox`.
- **Active Keymap:** [`config/totem.keymap`](config/totem.keymap) uses upstream Ækeynox's standard 38-key Totem binding order (`LOUT3`/`ROUT3` on outer row 3, `LT1 LT2 LT3 | RT3 RT2 RT1` on thumbs).

---

## Active Settings (`config/aekeynox_settings.h`)

- **Host OS & Layout:** Windows + `KB_LAYOUT_AZERTY` + `ENABLE_CP1252_ALT_CODES`
- **Emulation:** `KB_EMULATION_ERGOL` (Ergo-L)
- **Hold-Taps:** `HT_HOME_ROW_MODS` (`TAPPING_TERM = 300 ms`, `SHORT_TAPPING_TERM = 150 ms`, `QUICK_TAP = 200 ms`)
  - *Tip while learning:* if Home Row Mods trigger accidentally while typing fast, switch `HT_HOME_ROW_MODS` to `HT_THUMB_TAPS` or `HT_NONE` in [`config/aekeynox_settings.h`](config/aekeynox_settings.h).

---

## Combos

| Combo | Key Positions | Physical Keys | Timeout | Action |
| --- | --- | --- | --- | --- |
| `combo_esc` | `0 + 1` | Top-left pinky + ring (`q + c`) | 50 ms | `Esc` |
| `combo_studio_unlock` | `34 + 35` | Left inner thumb + right inner thumb (`Tab + Enter`) | 50 ms | `&studio_unlock` |

---

## Keymap Reference (Latest 10-Layer Ækeynox Profile)

### Layer 0 — `Base` (Ergo-L + Home Row Mods)

```text
          q       c       o       p       w           j       m       d     ★1dk/!    y
          a     s/Win  e/Ctrl  n/Alt     f           l     r/Alt  t/Ctrl  i/Win     u
  LShft   z       x      -/?      v       b          ./:      h       g      ,/;      k     RShft
                      1-Shft   Bksp    Tab         Enter   Space    Sym
                      (CapsW) (NavNum)(FnMed)     (FnMed) (NavNum)(Sh+AltGr)
```

- **`★ 1dk` (key `8`):** Tap for 1-shot `1dk` layer; `LShift + ★1dk` = `!`; `RShift + ★1dk` = 1-shot `1dkShift`.
- **`1-Shft` (key `32`):** Tap for 1-shot `LShift`; double-tap for `CapsWord`.
- **`Sym` (key `37`):** Tap/hold for `Symbols`; combine with `Shift` for 1-shot `Shift+AltGr`.
- **`Space` (key `36`):** Tap for `Space` (`Shift+Space` = `NBSP`); hold for `NavNum`.

### Layer 2 — `Symbols` (Hold/Tap `Sym` — key `37`)

```text
          ^       <       >       $       %           @       &       *       '       `
          {       (       )       }       =           \       +       -       /       "
    ▽     ~       [       ]       _       #           |       !       ;       :       ?       ▽
                      1-NavNum Space   Enter         ▽       ▽       ▽
```

### Layer 4 — `NavNum` (Hold `Bksp` `33` or `Space` `36`)

```text
         Esc    Home      ↑      End    PgUp       NumLock   7/&     8/*     9/#     /
        Ctrl+a    ←       ↓       →     PgDn          -      4/$     5/%     6/^    0/@
    ▽   Ctrl+z  Ctrl+x  Ctrl+c  Ctrl+v  Ctrl+y        ,      1/€     2/«     3/»     .       ▽
                       Caps     Del     Tab         Esc   Sh+Spc  1-AltGr
                      (Shft)  (FnMed)                     (FnMed)
```

- Tap `NumLock` (key `5`) to lock Layer 1 (`NumLock`); tap key `5` again (`TO Base`) to return.

### Layer 8 & 9 — `1dk` & `1dkShift` (Tap `★ 1dk` — key `8`)

**`1dk` (lowercase / typography):**

```text
          â       ç       œ       ô       ▽           ▽       µ       _      ¨(dk)    û
          à       é       è       ê       ñ           (       )       î       ï       ù
 1dkShft  æ       ß       -       –       —           …       ·       ▽       •       ▽    1dkShft
                     1-1dkShft  ’       ▽           ▽       ’       ▽
```

**`1dkShift` (`LOUT3`/`ROUT3` inside `1dk`, or `RShift + ★1dk`):**

```text
          Â       Ç       Œ       Ô       ▽           ▽       ▽       _       ¡       Û
          À       É       È       Ê       Ñ           (       )       Î       Ï       Ù
    ▽     Æ       ß       ¿       ▽       ▽           ▽       ▽       ▽       ▽       ▽       ▽
```

### Layer 7 — `FnMedia` (Hold `Tab` `34` or `Enter` `35`)

```text
          F1      F2      F3      F4      ·         BT 2    Next    Vol+    Bri+   ScrLk
          F5      F6      F7      F8      ·       BT 1/Clr Play/Alt Mute/Ct Lock/Wi PrtSc/Sh
    ▽     F9      F10     F11     F12     ·         BT 0    Prev    Vol-    Bri-    Ins     ▽
                          ▽     Boot      ▽           ▽     Reset   Unlock
```

All 10 compiled layers in order: `0 Base`, `1 NumLock`, `2 Symbols`, `3 VimNav`, `4 NavNum`, `5 CalTee`, `6 NumRow`, `7 FnMedia`, `8 1dk`, `9 1dkShift`.

---

## Local Visualizer & Native Floating HUD (`visualizer/`)

- **Native Floating HUD ([`visualizer/start-hud.bat`](visualizer/start-hud.bat) / `python visualizer/hud.py`):**
  Always-on-top desktop overlay window so you can practice on `ergol.org` or code in any app while seeing your 38-key Totem, live key presses, `Shift` preview, `CAPS` lock warning, and active modifiers.
  *(Optional: to make the HUD switch layers the instant you hold `Sym`/`NavNum`/`FnMedia` before tapping a key, flash `totem_dongle_usb_logging-nice_nano-zmk.uf2` from the CI artifact onto the dongle and connect its COM port in the HUD; ZMK Studio and USB logging use separate dongle builds in `build.yaml`.)*

- **Web Visualizer & Dongle Verifier ([`visualizer/start.bat`](visualizer/start.bat) / `python visualizer/serve.py`):**

Open `http://127.0.0.1:8765/` in Chrome or Edge (`localhost` is required for WebSerial). Pass `--refresh` if upstream Ækeynox headers change.

- **Inspector Mode:** Live keypress highlighting, active Home Row Mod indicators, auto-switching layer detection, and Host AZERTY check.
- **Checklist Mode:** Step-by-step per-layer key verification to confirm every binding works.
- **Verify Dongle (ZMK Studio):** Click **Verify Dongle (ZMK Studio)**, select the dongle COM port, and press `34 + 35` (`combo_studio_unlock`) if locked to compare the flashed dongle keymap against your repo.

---

## Building & Flashing Everything

1. Commit and push your changes to GitHub to trigger [`.github/workflows/build.yml`](.github/workflows/build.yml).
2. Wait for the **Actions** workflow to complete and download the `firmware` zip artifact.
3. *(Optional, recommended when upgrading ZMK versions or if pairing fails)* Flash `settings_reset`:
   - Double-tap reset on the dongle → copy `settings_reset-nice_nano-zmk.uf2`.
   - Double-tap reset on left & right halves → copy `settings_reset-xiao_ble-zmk.uf2` to each.
4. Put each device into bootloader mode (double-tap reset) and copy its firmware:
   - **Dongle (`nice!nano`):** `totem_dongle dongle_display-nice_nano-zmk.uf2`
   - **Left half (`xiao_ble`):** `totem_left-xiao_ble-zmk.uf2`
   - **Right half (`xiao_ble`):** `totem_right-xiao_ble-zmk.uf2`
5. Plug in the dongle, power on both halves, set Windows to **French (AZERTY)** with **NumLock ON**, and verify all 10 layers in the visualizer via **Verify Dongle (ZMK Studio)**.
