import { ZmkStudioClient } from "./zmk_studio.js";

const STORAGE_KEY = "totem_aekeynox_verified_v1";
const SEARCH_PRIORITY = [0, 2, 4, 8, 9, 7, 1, 3, 5, 6];
const NON_BROWSER_KEYS = new Set([
  "Boot", "Reset", "Unlock", "BT 1", "BT BT_SEL 0", "BT BT_SEL 2",
  "Lock", "PrtSc", "Bri+", "Bri-", "Vol+", "Vol-", "Mute", "Play", "Next", "Prev",
  "Ctrl+w", "Ctrl+a", "Ctrl+s", "Ctrl+z", "Ctrl+x", "Ctrl+c", "Ctrl+v", "Ctrl+y",
  "Alt+←", "Alt+→", "Scr←", "Scr↓", "Scr↑", "Scr→",
]);

let profile = null;
let activeLayerIdx = 0;
let selectedKeyIdx = null;
let autoSwitch = true;
let captureKeys = true;
let mode = "inspector"; // "inspector" | "checklist"
let pressedPositions = new Set();
let mismatchPositions = new Set();
let verifiedKeys = new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));
let checklistQueue = [];
let checklistCursor = 0;
let studioClient = null;
let keyHistory = [];
let shiftActive = false;
let shiftSide = null;

const $ = (id) => document.getElementById(id);

function saveVerified() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify([...verifiedKeys]));
}

function keyTag(layerIdx, pos) {
  return `${layerIdx}:${pos}`;
}

function isAltGr(e) {
  return e.getModifierState?.("AltGraph") || (e.ctrlKey && e.altKey);
}

function expectedNormalizedChar(val) {
  if (!val) return null;
  if (val === "Space") return " ";
  if (val === "Bksp") return "Backspace";
  if (val === "Esc") return "Escape";
  if (val === "Del") return "Delete";
  if (val === "←") return "ArrowLeft";
  if (val === "→") return "ArrowRight";
  if (val === "↑") return "ArrowUp";
  if (val === "↓") return "ArrowDown";
  if (val === "PgUp") return "PageUp";
  if (val === "PgDn") return "PageDown";
  if (val === "ScrLk") return "ScrollLock";
  if (val === "Caps") return "CapsLock";
  if (val === "Ins") return "Insert";
  if (val === "LShift") return "ShiftLeft";
  if (val === "RShift") return "ShiftRight";
  return val;
}

function bindingMatchesEvent(binding, e) {
  if (!binding || binding.kind === "trans" || binding.kind === "none") return false;
  const t = binding.tap || {};
  const altgr = isAltGr(e);

  // Match modifiers by code when pressing Shift/Ctrl/Alt/Win directly
  if (t.code && (t.code === "ShiftLeft" || t.code === "ShiftRight")) {
    return e.code === t.code;
  }

  // Check primary tap
  if (t.code && e.code === t.code) {
    const needAltGr = (t.mods || []).includes("RA");
    const needShift = (t.mods || []).includes("LS") || (t.mods || []).includes("RS");
    if (needAltGr === altgr && (!needShift || e.shiftKey)) {
      return true;
    }
  }

  // Check shifted branch of TWO_LEVEL_KEY / THREE_LEVEL_KEY
  if (t.shiftCode && e.code === t.shiftCode && e.shiftKey && !altgr) {
    return true;
  }

  // Fallback by output character (useful for AltGr/digraph outputs like â, œ, ~)
  const exp = expectedNormalizedChar(t.output);
  if (exp && e.key === exp && !e.ctrlKey && !e.metaKey) return true;
  if (t.shiftOutput && e.key === expectedNormalizedChar(t.shiftOutput)) return true;

  // Digraph accent match (e.g. â, ê, î, ô, û, ï, À, È, Ù, ñ)
  if (binding.kind === "macro" && t.label && t.label.length === 1 && e.key === t.label) {
    return true;
  }

  return false;
}

function checkAzertyHealth(e) {
  const pill = $("azerty-pill");
  const checks = {
    KeyA: "q",
    KeyQ: "a",
    KeyW: "z",
    KeyZ: "w",
    KeyM: ",",
  };
  const expected = checks[e.code];
  if (!expected || e.ctrlKey || e.altKey || e.metaKey) return;
  const got = e.key.toLowerCase();
  if (got === expected) {
    pill.textContent = "Host AZERTY OK ✓";
    pill.className = "badge ok";
  } else {
    pill.textContent = `Host Layout Mismatch! (${e.code} → "${e.key}", expected "${expected}")`;
    pill.className = "badge err";
  }
}

function findLayerThumbPositions(layerIdx) {
  if (!profile || layerIdx === 0) return [];
  const base = profile.layers[0];
  const hits = [];
  base.bindings.forEach((b, idx) => {
    if (b.hold?.type === "layer" && b.hold.layerIndex === layerIdx) hits.push(idx);
    if (layerIdx === 8 && b.raw === "&apos") hits.push(idx);
    if (layerIdx === 9 && b.raw === "&apos") hits.push(idx);
  });
  return hits;
}

function findMatchingKeys(e) {
  if (!profile) return [];
  const order = [
    activeLayerIdx,
    ...SEARCH_PRIORITY.filter((i) => i !== activeLayerIdx && i < profile.layers.length),
  ];
  for (const li of order) {
    const layer = profile.layers[li];
    const matches = [];
    layer.bindings.forEach((b, idx) => {
      if (bindingMatchesEvent(b, e)) matches.push(idx);
    });
    if (matches.length > 0) return [{ layerIdx: li, positions: matches }];
  }
  return [];
}

function computeLayoutGeometry(keys) {
  const UNIT = 54;
  const GAP = 4;
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  const rects = keys.map((k) => {
    const x = (k.x / 100) * UNIT;
    const y = (k.y / 100) * UNIT;
    const w = (k.w / 100) * UNIT - GAP;
    const h = (k.h / 100) * UNIT - GAP;
    const rx = (k.rx / 100) * UNIT;
    const ry = (k.ry / 100) * UNIT;
    minX = Math.min(minX, x - 14);
    minY = Math.min(minY, y - 14);
    maxX = Math.max(maxX, x + w + 18);
    maxY = Math.max(maxY, y + h + 22);
    return { ...k, px: x, py: y, pw: w, ph: h, prx: rx, pry: ry };
  });
  return { rects, minX, minY, width: maxX - minX, height: maxY - minY };
}

function renderBadges() {
  const s = profile.settings;
  const el = $("settings-badges");
  el.innerHTML = [
    `<span class="badge">${s.os}</span>`,
    `<span class="badge">Host: ${s.hostLayout}</span>`,
    `<span class="badge">Emulation: ${s.emulation}</span>`,
    `<span class="badge">${s.holdTapMode} (${s.tappingTermMs}ms / ${s.quickTapMs}ms)</span>`,
  ].join("");
}

function renderLayerTabs() {
  const el = $("layer-tabs");
  el.innerHTML = profile.layers
    .map(
      (l) =>
        `<button class="layer-tab ${l.index === activeLayerIdx ? "active" : ""}" data-layer="${l.index}">
          <span class="idx">${l.index}</span>${l.name}
        </button>`
    )
    .join("");
  el.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeLayerIdx = Number(btn.dataset.layer);
      selectedKeyIdx = null;
      rebuildChecklistQueue();
      renderAll();
    });
  });
}

function renderKeyboard() {
  const stage = $("keyboard-canvas");
  const layer = profile.layers[activeLayerIdx];
  const geom = computeLayoutGeometry(profile.physicalLayout);
  stage.style.width = `${geom.width}px`;
  stage.style.height = `${geom.height}px`;

  const thumbHints = new Set(findLayerThumbPositions(activeLayerIdx));
  const targetPos = mode === "checklist" ? checklistQueue[checklistCursor] : null;

  stage.innerHTML = "";
  geom.rects.forEach((k) => {
    const b = layer.bindings[k.index] || { kind: "none", tap: { label: "" } };
    const div = document.createElement("div");
    const classes = ["keycap"];
    if (b.kind === "trans") classes.push("trans");
    if (b.kind === "none") classes.push("none");
    if ((b.tap?.label || "").length > 4) classes.push("small-label");
    if (selectedKeyIdx === k.index) classes.push("selected");
    if (pressedPositions.has(k.index)) classes.push("pressed");
    if (mismatchPositions.has(k.index)) classes.push("mismatch");
    if (mode === "checklist") {
      if (k.index === targetPos) classes.push("target");
      if (verifiedKeys.has(keyTag(activeLayerIdx, k.index))) classes.push("verified");
      if (activeLayerIdx !== 0 && thumbHints.has(k.index)) classes.push("thumb-hint");
    }

    div.className = classes.join(" ");
    div.style.left = `${k.px - geom.minX}px`;
    div.style.top = `${k.py - geom.minY}px`;
    div.style.width = `${k.pw}px`;
    div.style.height = `${k.ph}px`;
    if (k.rot !== 0) {
      const ox = k.prx - k.px;
      const oy = k.pry - k.py;
      div.style.transformOrigin = `${ox}px ${oy}px`;
      div.style.transform = `rotate(${k.rot}deg)`;
    }

    const baseTxt = b.tap?.label || "";
    const shiftOut =
      shiftSide === "right" && b.tap?.rshift ? b.tap.rshift : b.tap?.shift || "";
    const showShifted = shiftActive && Boolean(shiftOut);
    const mainTxt = showShifted ? shiftOut : baseTxt;
    const cornerTxt = showShifted ? baseTxt : shiftOut;
    if (mainTxt.length > 4) div.classList.add("small-label");
    if (showShifted) div.classList.add("shift-preview");

    const holdTxt = b.hold?.label || "";
    div.innerHTML = `
      <div class="key-top">
        <span class="key-idx">${k.index}</span>
        <span class="key-shift">${escapeHtml(cornerTxt)}</span>
      </div>
      <div class="key-main">${escapeHtml(mainTxt)}</div>
      <div class="key-hold">${escapeHtml(holdTxt)}</div>
    `;
    div.title = `#${k.index}  ${b.raw || ""}`;
    div.addEventListener("click", () => {
      selectedKeyIdx = k.index;
      renderKeyboard();
      renderInspector();
    });
    stage.appendChild(div);
  });

  $("combos-strip").innerHTML =
    `<span>Combos:</span>` +
    profile.combos
      .map(
        (c) =>
          `<span class="combo-pill"><strong>${escapeHtml(c.binding.tap.label)}</strong> ← keys ${c.positions.join(" + ")} (${c.timeoutMs}ms)</span>`
      )
      .join("");
}

function renderInspector() {
  const layer = profile.layers[activeLayerIdx];
  const idx = selectedKeyIdx ?? 0;
  const b = layer.bindings[idx];
  const card = $("inspector-card");
  if (!b) {
    card.innerHTML = "";
    return;
  }
  const tap = b.tap || {};
  const hold = b.hold ? `${b.hold.label} (${b.hold.type})` : "—";
  const shift = tap.rshift ? `${tap.shift} (L) / ${tap.rshift} (R)` : tap.shift || "—";
  const thumbPos = findLayerThumbPositions(activeLayerIdx);
  const access =
    activeLayerIdx === 0
      ? "Direct (Base layer)"
      : thumbPos.length
      ? `Hold/Tap key ${thumbPos.join(" or ")} on Base`
      : "Layer switch";

  card.innerHTML = `
    <div class="event-readout">
      <div class="kv"><span class="k">Selected Key</span><span class="v">#${idx} on ${escapeHtml(layer.name)}</span></div>
      <div class="kv"><span class="k">Raw ZMK Binding</span><span class="v mono">${escapeHtml(b.raw || "")}</span></div>
      <div class="kv"><span class="k">Tap / Shift</span><span class="v">${escapeHtml(tap.label || "—")} / ${escapeHtml(shift)}</span></div>
      <div class="kv"><span class="k">Hold Action</span><span class="v">${escapeHtml(hold)}</span></div>
      <div class="kv"><span class="k">Layer Access</span><span class="v">${escapeHtml(access)}</span></div>
      <div class="kv"><span class="k">HID Code / Note</span><span class="v mono">${escapeHtml(tap.code || "—")}${tap.note ? " — " + escapeHtml(tap.note) : ""}</span></div>
    </div>
  `;
}

function rebuildChecklistQueue() {
  if (!profile) return;
  const layer = profile.layers[activeLayerIdx];
  checklistQueue = [];
  layer.bindings.forEach((b, idx) => {
    if (b.kind !== "trans" && b.kind !== "none") checklistQueue.push(idx);
  });
  const firstUnverified = checklistQueue.findIndex(
    (pos) => !verifiedKeys.has(keyTag(activeLayerIdx, pos))
  );
  checklistCursor = firstUnverified >= 0 ? firstUnverified : 0;
}

function renderChecklist() {
  const card = $("checklist-card");
  if (mode !== "checklist") {
    card.style.display = "none";
    return;
  }
  card.style.display = "block";
  const layer = profile.layers[activeLayerIdx];
  const total = checklistQueue.length;
  const doneCount = checklistQueue.filter((p) => verifiedKeys.has(keyTag(activeLayerIdx, p))).length;
  const pct = total ? Math.round((doneCount / total) * 100) : 0;

  if (total === 0) {
    card.innerHTML = `<h2>Checklist</h2><p class="target-sub">No testable keys on this layer.</p>`;
    return;
  }
  const pos = checklistQueue[checklistCursor];
  const b = layer.bindings[pos];
  const isManual =
    b.kind === "system" ||
    NON_BROWSER_KEYS.has(b.tap?.label) ||
    b.tap?.label?.startsWith("1-Shot") ||
    b.tap?.label?.startsWith("TO ") ||
    b.tap?.label?.startsWith("MO ");

  const thumbPos = findLayerThumbPositions(activeLayerIdx);
  const accessHint =
    activeLayerIdx === 0
      ? "Tap directly on Base layer"
      : `Access via key ${thumbPos.join(" / ") || "?"} → tap key #${pos}`;

  card.innerHTML = `
    <div class="checklist-box">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <h2 style="margin:0;">Verification Checklist — ${escapeHtml(layer.name)}</h2>
        <span class="badge ${doneCount === total ? "ok" : ""}">${doneCount} / ${total} verified (${pct}%)</span>
      </div>
      <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
      <div class="target-banner">
        <div>
          <div class="target-main">Key #${pos}: ${escapeHtml(b.tap?.label || b.raw)}</div>
          <div class="target-sub">${escapeHtml(accessHint)} · <span class="mono">${escapeHtml(b.raw)}</span></div>
          ${isManual ? `<div class="target-sub" style="color:var(--warn)">Hardware/OS-intercepted key — verify physically, then mark checked.</div>` : ""}
        </div>
        <div class="actions">
          <button id="chk-prev">◀</button>
          <button id="chk-mark" class="primary">Mark Verified ✓</button>
          <button id="chk-next">▶</button>
          <button id="chk-reset">Reset Layer</button>
        </div>
      </div>
    </div>
  `;

  $("chk-prev").onclick = () => {
    checklistCursor = (checklistCursor - 1 + total) % total;
    renderAll();
  };
  $("chk-next").onclick = () => {
    checklistCursor = (checklistCursor + 1) % total;
    renderAll();
  };
  $("chk-mark").onclick = () => {
    verifiedKeys.add(keyTag(activeLayerIdx, pos));
    saveVerified();
    advanceChecklist();
  };
  $("chk-reset").onclick = () => {
    checklistQueue.forEach((p) => verifiedKeys.delete(keyTag(activeLayerIdx, p)));
    saveVerified();
    checklistCursor = 0;
    renderAll();
  };
}

function advanceChecklist() {
  const total = checklistQueue.length;
  for (let step = 1; step <= total; step++) {
    const nxt = (checklistCursor + step) % total;
    if (!verifiedKeys.has(keyTag(activeLayerIdx, checklistQueue[nxt]))) {
      checklistCursor = nxt;
      renderAll();
      return;
    }
  }
  renderAll();
}

function updateModifiersUI(e) {
  shiftActive = Boolean(e.shiftKey);
  if (!shiftActive) shiftSide = null;
  else if (e.type === "keydown" && (e.code === "ShiftLeft" || e.code === "ShiftRight")) {
    shiftSide = e.code === "ShiftRight" ? "right" : "left";
  }
  const mods = {
    "mod-shift": shiftActive,
    "mod-ctrl": e.ctrlKey && !isAltGr(e),
    "mod-alt": e.altKey && !isAltGr(e),
    "mod-altgr": isAltGr(e),
    "mod-meta": e.metaKey,
  };
  for (const [id, active] of Object.entries(mods)) {
    $(id).classList.toggle("active", Boolean(active));
  }
}

function onKeyDown(e) {
  if (!captureKeys || !profile) return;
  if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
  if (!(e.ctrlKey && (e.key === "r" || e.key === "R" || e.key === "F5"))) {
    e.preventDefault();
  }

  updateModifiersUI(e);
  if (e.key === "Dead") {
    $("last-event").innerHTML = `<span class="badge warn">Dead key pressed (${escapeHtml(e.code)}) — waiting for next vowel...</span>`;
    return;
  }

  checkAzertyHealth(e);

  const hits = findMatchingKeys(e);
  pressedPositions.clear();
  mismatchPositions.clear();

  let matchDesc = "No layer match";
  if (hits.length > 0) {
    const hit = hits[0];
    if (autoSwitch && mode === "inspector" && hit.layerIdx !== activeLayerIdx) {
      activeLayerIdx = hit.layerIdx;
      renderLayerTabs();
    }
    if (hit.layerIdx === activeLayerIdx) {
      hit.positions.forEach((p) => pressedPositions.add(p));
      selectedKeyIdx = hit.positions[0];
    }
    matchDesc = `${profile.layers[hit.layerIdx].name} #${hit.positions.join(",")}`;
  }

  // Checklist verification
  if (mode === "checklist" && checklistQueue.length > 0) {
    const targetPos = checklistQueue[checklistCursor];
    const targetBinding = profile.layers[activeLayerIdx].bindings[targetPos];
    if (bindingMatchesEvent(targetBinding, e)) {
      verifiedKeys.add(keyTag(activeLayerIdx, targetPos));
      saveVerified();
      matchDesc += " · Verified ✓";
      advanceChecklist();
    } else {
      mismatchPositions.add(targetPos);
      matchDesc += ` · Expected ${targetBinding.tap?.label} (${targetBinding.tap?.code || "?"}), got "${e.key}" (${e.code})`;
    }
  }

  keyHistory.unshift(`${e.key === " " ? "Space" : e.key} [${e.code}]`);
  keyHistory = keyHistory.slice(0, 10);

  $("last-event").innerHTML = `
    <div class="event-readout">
      <div class="kv"><span class="k">OS Output (e.key)</span><span class="v mono">${escapeHtml(e.key === " " ? "Space" : e.key)}</span></div>
      <div class="kv"><span class="k">US-HID Scancode (e.code)</span><span class="v mono">${escapeHtml(e.code)}</span></div>
      <div class="kv" style="grid-column:span 2"><span class="k">Matched Config Key</span><span class="v">${escapeHtml(matchDesc)}</span></div>
    </div>
    <div class="history-list">${keyHistory.map((h) => `<span class="hist-chip mono">${escapeHtml(h)}</span>`).join("")}</div>
  `;

  renderKeyboard();
  renderInspector();
}

function onKeyUp(e) {
  if (!captureKeys) return;
  updateModifiersUI(e);
  pressedPositions.clear();
  mismatchPositions.clear();
  renderKeyboard();
}

async function verifyDongleViaStudio() {
  const statusEl = $("studio-status");
  const btn = $("btn-studio");
  try {
    if (studioClient) {
      await studioClient.disconnect();
      studioClient = null;
    }
    statusEl.textContent = "Select the Totem dongle serial port (ZMK Studio USB UART)...";
    studioClient = new ZmkStudioClient(async (notif) => {
      if (notif.lockStateChanged === 1) {
        statusEl.textContent = "Dongle unlocked! Reading live keymap...";
        await fetchAndCompareStudioKeymap();
      }
    });
    await studioClient.connect();
    btn.textContent = "Re-check Dongle (ZMK Studio)";

    const devResp = await studioClient.getDeviceInfo();
    const lockResp = await studioClient.getLockState();
    const devName = devResp.core?.deviceInfo?.name || "Unknown";
    const unlocked = lockResp.core?.lockState === 1;

    if (!unlocked) {
      const unlockCombo = profile.combos.find((c) => c.id.includes("unlock"));
      const posTxt = unlockCombo ? unlockCombo.positions.join(" + ") : "34 + 35";
      statusEl.textContent = `Connected to "${devName}" (LOCKED). Press unlock combo (${posTxt}) on your Totem to read live keymap...`;
      return;
    }
    await fetchAndCompareStudioKeymap(devName);
  } catch (err) {
    statusEl.textContent = `ZMK Studio error: ${err.message}`;
  }
}

async function fetchAndCompareStudioKeymap(devName = "Totem Dongle") {
  const statusEl = $("studio-status");
  const kmResp = await studioClient.getKeymap();
  const plResp = await studioClient.getPhysicalLayouts();
  if (kmResp.simpleError === 1) {
    statusEl.textContent = "Studio is locked — press unlock combo (34 + 35) and try again.";
    return;
  }
  const liveLayers = kmResp.keymap?.keymap?.layers || [];
  const localLayers = profile.layers;
  const liveKeys = plResp.keymap?.physicalLayouts?.layouts?.[0]?.keyCount ?? "?";

  const layerDiffs = [];
  if (liveLayers.length !== localLayers.length) {
    layerDiffs.push(`Layer count mismatch: dongle=${liveLayers.length}, repo=${localLayers.length}`);
  }
  const count = Math.min(liveLayers.length, localLayers.length);
  for (let i = 0; i < count; i++) {
    if (liveLayers[i].name !== localLayers[i].name) {
      layerDiffs.push(`Layer ${i}: dongle="${liveLayers[i].name}" vs repo="${localLayers[i].name}"`);
    }
    if (liveLayers[i].bindings.length !== localLayers[i].bindings.length) {
      layerDiffs.push(`Layer ${i} keys: dongle=${liveLayers[i].bindings.length} vs repo=${localLayers[i].bindings.length}`);
    }
  }

  if (layerDiffs.length === 0) {
    statusEl.innerHTML = `<span class="badge ok">Dongle Verified ✓</span> "${escapeHtml(devName)}" matches repo: ${liveLayers.length} layers (${liveLayers.map((l) => escapeHtml(l.name)).join(", ")}), ${liveKeys} physical keys.`;
  } else {
    statusEl.innerHTML = `<span class="badge warn">Dongle Diff</span>\n${layerDiffs.map(escapeHtml).join("\n")}`;
  }
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderAll() {
  renderBadges();
  renderLayerTabs();
  renderKeyboard();
  renderInspector();
  renderChecklist();
}

async function loadProfile() {
  const res = await fetch("/profile.json", { cache: "no-store" });
  profile = await res.json();
  rebuildChecklistQueue();
  renderAll();
}

function init() {
  $("btn-sync").onclick = loadProfile;
  $("btn-studio").onclick = verifyDongleViaStudio;
  $("btn-mode-inspector").onclick = () => {
    mode = "inspector";
    $("btn-mode-inspector").classList.add("active");
    $("btn-mode-checklist").classList.remove("active");
    renderAll();
  };
  $("btn-mode-checklist").onclick = () => {
    mode = "checklist";
    $("btn-mode-checklist").classList.add("active");
    $("btn-mode-inspector").classList.remove("active");
    rebuildChecklistQueue();
    renderAll();
  };
  $("chk-auto-layer").onchange = (e) => { autoSwitch = e.target.checked; };
  $("chk-capture").onchange = (e) => { captureKeys = e.target.checked; };

  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("keyup", onKeyUp);
  window.addEventListener("blur", () => {
    shiftActive = false;
    shiftSide = null;
    pressedPositions.clear();
    mismatchPositions.clear();
    ["mod-shift", "mod-ctrl", "mod-alt", "mod-altgr", "mod-meta"].forEach((id) =>
      $(id).classList.remove("active")
    );
    renderKeyboard();
  });
  loadProfile();
}

init();
