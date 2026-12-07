// Minimal WebSerial client for ZMK Studio RPC (0xAB/0xAC/0xAD framing + proto3 wire).

const FRAMING_SOF = 0xab;
const FRAMING_ESC = 0xac;
const FRAMING_EOF = 0xad;

function encodeVarint(v) {
  const out = [];
  let n = v >>> 0;
  while (n >= 0x80) {
    out.push((n & 0x7f) | 0x80);
    n >>>= 7;
  }
  out.push(n);
  return out;
}

function fieldVarint(fieldNum, val) {
  return [...encodeVarint((fieldNum << 3) | 0), ...encodeVarint(val)];
}

function fieldBytes(fieldNum, bytes) {
  return [...encodeVarint((fieldNum << 3) | 2), ...encodeVarint(bytes.length), ...bytes];
}

function decodeVarint(buf, pos) {
  let res = 0;
  let shift = 0;
  while (pos < buf.length) {
    const b = buf[pos++];
    res |= (b & 0x7f) << shift;
    if ((b & 0x80) === 0) return [res >>> 0, pos];
    shift += 7;
  }
  throw new Error("Truncated varint");
}

function decodeFields(buf) {
  const fields = [];
  let pos = 0;
  while (pos < buf.length) {
    const [tag, p1] = decodeVarint(buf, pos);
    pos = p1;
    const field = tag >>> 3;
    const wire = tag & 7;
    if (wire === 0) {
      const [val, p2] = decodeVarint(buf, pos);
      pos = p2;
      fields.push({ field, wire, val });
    } else if (wire === 2) {
      const [len, p2] = decodeVarint(buf, pos);
      pos = p2;
      fields.push({ field, wire, bytes: buf.slice(pos, pos + len) });
      pos += len;
    } else if (wire === 5) {
      pos += 4;
    } else if (wire === 1) {
      pos += 8;
    } else {
      throw new Error(`Unsupported wire type ${wire}`);
    }
  }
  return fields;
}

function decodeStr(bytes) {
  return new TextDecoder().decode(bytes);
}

function unzigzag(n) {
  return (n >>> 1) ^ -(n & 1);
}

function framePayload(payload) {
  const out = [FRAMING_SOF];
  for (const b of payload) {
    if (b === FRAMING_SOF || b === FRAMING_ESC || b === FRAMING_EOF) {
      out.push(FRAMING_ESC);
    }
    out.push(b);
  }
  out.push(FRAMING_EOF);
  return new Uint8Array(out);
}

function parseZmkResponse(rawBytes) {
  const top = decodeFields(rawBytes);
  const resp = { type: "unknown" };
  for (const f of top) {
    if (f.field === 1 && f.wire === 2) {
      resp.type = "request_response";
      for (const rr of decodeFields(f.bytes)) {
        if (rr.field === 1) resp.requestId = rr.val;
        else if (rr.field === 2) {
          for (const mf of decodeFields(rr.bytes)) {
            if (mf.field === 2) resp.simpleError = mf.val;
          }
        } else if (rr.field === 3) {
          resp.core = parseCoreResponse(rr.bytes);
        } else if (rr.field === 5) {
          resp.keymap = parseKeymapResponse(rr.bytes);
        }
      }
    } else if (f.field === 2 && f.wire === 2) {
      resp.type = "notification";
      for (const nf of decodeFields(f.bytes)) {
        if (nf.field === 2) {
          for (const cf of decodeFields(nf.bytes)) {
            if (cf.field === 1) resp.lockStateChanged = cf.val;
          }
        }
      }
    }
  }
  return resp;
}

function parseCoreResponse(bytes) {
  const out = {};
  for (const f of decodeFields(bytes)) {
    if (f.field === 1 && f.wire === 2) {
      const info = {};
      for (const gf of decodeFields(f.bytes)) {
        if (gf.field === 1) info.name = decodeStr(gf.bytes);
        if (gf.field === 2) {
          info.serialHex = Array.from(gf.bytes, (b) => b.toString(16).padStart(2, "0")).join("");
        }
      }
      out.deviceInfo = info;
    } else if (f.field === 2 && f.wire === 0) {
      out.lockState = f.val;
    }
  }
  return out;
}

function parseKeymapResponse(bytes) {
  const out = {};
  for (const f of decodeFields(bytes)) {
    if (f.field === 1 && f.wire === 2) {
      const km = { layers: [], availableLayers: 0 };
      for (const kf of decodeFields(f.bytes)) {
        if (kf.field === 1 && kf.wire === 2) {
          const layer = { id: 0, name: "", bindings: [] };
          for (const lf of decodeFields(kf.bytes)) {
            if (lf.field === 1) layer.id = lf.val;
            else if (lf.field === 2) layer.name = decodeStr(lf.bytes);
            else if (lf.field === 3 && lf.wire === 2) {
              const b = { behaviorId: 0, param1: 0, param2: 0 };
              for (const bf of decodeFields(lf.bytes)) {
                if (bf.field === 1) b.behaviorId = unzigzag(bf.val);
                else if (bf.field === 2) b.param1 = bf.val;
                else if (bf.field === 3) b.param2 = bf.val;
              }
              layer.bindings.push(b);
            }
          }
          km.layers.push(layer);
        } else if (kf.field === 2) {
          km.availableLayers = kf.val;
        }
      }
      out.keymap = km;
    } else if (f.field === 6 && f.wire === 2) {
      const pl = { activeIndex: 0, layouts: [] };
      for (const pf of decodeFields(f.bytes)) {
        if (pf.field === 1) pl.activeIndex = pf.val;
        else if (pf.field === 2 && pf.wire === 2) {
          const lay = { name: "", keyCount: 0 };
          for (const lf of decodeFields(pf.bytes)) {
            if (lf.field === 1) lay.name = decodeStr(lf.bytes);
            else if (lf.field === 2) lay.keyCount += 1;
          }
          pl.layouts.push(lay);
        }
      }
      out.physicalLayouts = pl;
    }
  }
  return out;
}

export class ZmkStudioClient {
  constructor(onNotification) {
    this.port = null;
    this.reader = null;
    this.writer = null;
    this.reqId = 1;
    this.pending = new Map();
    this.onNotification = onNotification;
    this._closing = false;
  }

  async connect() {
    if (!("serial" in navigator)) {
      throw new Error("WebSerial is not supported in this browser (use Chrome or Edge on localhost).");
    }
    this.port = await navigator.serial.requestPort();
    await this.port.open({ baudRate: 115200 });
    this.writer = this.port.writable.getWriter();
    this._closing = false;
    this._readLoop();
  }

  async disconnect() {
    this._closing = true;
    try { await this.reader?.cancel(); } catch {}
    try { this.writer?.releaseLock(); } catch {}
    try { await this.port?.close(); } catch {}
    this.port = null;
  }

  async _readLoop() {
    const reader = this.port.readable.getReader();
    this.reader = reader;
    let state = "IDLE";
    let buf = [];
    try {
      while (!this._closing) {
        const { value, done } = await reader.read();
        if (done) break;
        for (const c of value) {
          if (state === "IDLE") {
            if (c === FRAMING_SOF) {
              state = "DATA";
              buf = [];
            }
          } else if (state === "ESCAPED") {
            buf.push(c);
            state = "DATA";
          } else if (state === "DATA") {
            if (c === FRAMING_ESC) state = "ESCAPED";
            else if (c === FRAMING_EOF) {
              state = "IDLE";
              const msg = parseZmkResponse(new Uint8Array(buf));
              if (msg.type === "request_response" && this.pending.has(msg.requestId)) {
                const { resolve } = this.pending.get(msg.requestId);
                this.pending.delete(msg.requestId);
                resolve(msg);
              } else if (msg.type === "notification" && this.onNotification) {
                this.onNotification(msg);
              }
            } else if (c === FRAMING_SOF) {
              buf = [];
            } else {
              buf.push(c);
            }
          }
        }
      }
    } finally {
      reader.releaseLock();
    }
  }

  request(subsystemField, subBytes, timeoutMs = 4000) {
    const id = this.reqId++;
    const payload = new Uint8Array([...fieldVarint(1, id), ...fieldBytes(subsystemField, subBytes)]);
    const frame = framePayload(payload);
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error("Dongle RPC timeout (check that you selected the ZMK Studio COM port)."));
      }, timeoutMs);
      this.pending.set(id, {
        resolve: (msg) => {
          clearTimeout(timer);
          resolve(msg);
        },
      });
      this.writer.write(frame).catch((err) => {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(err);
      });
    });
  }

  getDeviceInfo() {
    return this.request(3, fieldVarint(1, 1));
  }
  getLockState() {
    return this.request(3, fieldVarint(2, 1));
  }
  getKeymap() {
    return this.request(5, fieldVarint(1, 1));
  }
  getPhysicalLayouts() {
    return this.request(5, fieldVarint(6, 1));
  }
}
