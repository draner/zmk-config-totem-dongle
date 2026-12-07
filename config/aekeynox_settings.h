// Ækeynox settings for 38-key TOTEM (Ergo-L on Windows AZERTY)
// Docs: https://github.com/OneDeadKey/zmk-config-aekeynox/blob/main/include/aekeynox/README.md
// Selenium layout guide: https://onedeadkey.github.io/selenium

/*******************************************************************************
 * Host Computer (keyboard layout and OS)
 ******************************************************************************/

// Host computer keyboard layout
#define KB_LAYOUT_AZERTY

// OS (uncomment if not Windows)
// #define MACOS
// #define LINUX

// Extended Windows characters (É, Ç, œ, æ, ß, « », –, —, …, •)
// Requires NumLock ON on Windows. Comment out if you share across OSes.
#define ENABLE_CP1252_ALT_CODES

/*******************************************************************************
 * Layout Emulation
 ******************************************************************************/

// Emulate Ergo-L (https://ergol.org)
#define KB_EMULATION_ERGOL

/*******************************************************************************
 * Hold-Taps (latest Ækeynox/Selenium defaults)
 ******************************************************************************/

// Flavor: HT_HOME_ROW_MODS (default), or try HT_THUMB_TAPS / HT_NONE while learning
#define HT_HOME_ROW_MODS

// Timing (ms) — Ækeynox defaults (300 / 150 / 200)
#define TAPPING_TERM 300
#define SHORT_TAPPING_TERM 150
#define QUICK_TAP 200

/*******************************************************************************
 * Other Options
 ******************************************************************************/

// Uncomment for Vim-style navigation (splits NavNum into VimNav + NumRow)
// #define VIM_NAVIGATION

// Uncomment for Shift as pinky HRM (not recommended for text)
// #define HRM_SHIFT
