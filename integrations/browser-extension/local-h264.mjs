// Single-layer, full-width port of grid/encoder.cpp. Same H.264 High 4.0
// bitstream, no platform encoder, network access or dynamic code. The native
// encoder is the reference for every NAL in tests/local_export.py.
import {cabacInitI, cabacInit0, rangeLPS, transitions} from './local-tables.mjs';

export const GOP = 120;
// sps(), pps(false), pps(true) for 1920x1080 at 30 fps, BT.709, step 54.
// The bitstream test also compares these with the native parameter sets.
const bytes = text => Uint8Array.from(text.match(/../g), pair => parseInt(pair, 16));
export const parameters = [
  bytes('67640028ac2b403c0113f2e02d40404050000003001000000303c8f162ea'),
  bytes('68ee3c60981b83'), bytes('685bcf30102e01b7'),
];

class Bits {
  data = new Uint8Array(32768);
  count = 0;

  put(bit) {
    this.data[this.count >> 3] |= (bit & 1) << (7 - (this.count & 7));
    this.count++;
  }
  bits(value, width) {
    for (let k = width - 1; k >= 0; --k) this.put(value >>> k);
  }
  ue(value) {
    const bits = 32 - Math.clz32(value + 1);
    this.bits(value + 1, 2 * bits - 1);
  }
  se(value) { this.ue(value > 0 ? 2 * value - 1 : -2 * value); }
  slice(frame) {
    const n = frame % GOP;
    this.ue(0);
    this.ue(n ? 5 : 7);
    this.ue(n ? 1 : 0);
    this.bits(n, 8);
    if (n) {
      this.bits(0, 2);
      this.ue(0); this.ue(0); this.put(1);
      this.se(0); this.se(126); this.put(0);
      this.put(0); this.ue(0); this.se(20);
    } else {
      this.ue((frame / GOP) & 1);
      this.bits(0, 2); this.se(-26);
    }
    this.ue(1);
    while (this.count & 7) this.put(1);
  }
  nal(type) {
    const length = this.count / 8;
    if (!Number.isInteger(length) || length > this.data.length) throw Error('Grid slice overflow');
    const escaped = new Uint8Array(1 + length + Math.ceil(length / 2));
    escaped[0] = type;
    let end = 1, zeros = 0;
    for (let i = 0; i < length; i++) {
      const value = this.data[i];
      if (zeros === 2 && value <= 3) {
        escaped[end++] = 3;
        zeros = 0;
      }
      escaped[end++] = value;
      zeros = value ? 0 : zeros + 1;
    }
    return escaped.subarray(0, end);
  }
}

// CABAC for the two fixed Grid picture types. See grid/encoder.cpp for
// the choice of prediction, coefficients, quantizers and bin contexts.
class Cabac {
  state = new Uint8Array(460);
  mps = new Uint8Array(460);
  low = 0;
  range = 510;
  pending = 0;
  first = true;
  shifts = 0;

  constructor(bits, intra, trace) {
    this.bits = bits;
    this.trace = trace;
    for (const [j, m, n] of intra ? cabacInitI : cabacInit0) {
      const a = Math.min(126, Math.max(1, (m * (intra ? 0 : 46) >> 4) + n));
      this.state[j] = a < 64 ? 63 - a : a - 64;
      this.mps[j] = Number(a >= 64);
    }
  }
  deliver(bit) {
    if (!this.first) this.bits.put(bit);
    else if (bit) throw Error('Invalid Grid carry');
    this.first = false;
    while (this.pending) {
      this.bits.put(1 - bit);
      this.pending--;
    }
  }
  norm() {
    while (this.range < 256) {
      this.shifts++;
      if (this.low < 256) this.deliver(0);
      else if (this.low >= 512) { this.deliver(1); this.low -= 512; }
      else { this.pending++; this.low -= 256; }
      this.range <<= 1;
      this.low <<= 1;
    }
  }
  bin(j, bit) {
    const state = this.state[j];
    const less = rangeLPS[state][(this.range >> 6) & 3];
    this.range -= less;
    if (bit === this.mps[j]) this.state[j] = transitions[state][1];
    else {
      this.trace?.(this.shifts, this.range);
      this.low += this.range;
      this.range = less;
      if (!state) this.mps[j] ^= 1;
      this.state[j] = transitions[state][0];
    }
    this.norm();
  }
  bypass(bit, cell) {
    this.shifts++;
    this.trace?.(this.shifts, this.range, cell);
    this.low = (this.low << 1) + (bit ? this.range : 0);
    if (this.low >= 1024) { this.deliver(1); this.low -= 1024; }
    else if (this.low < 512) this.deliver(0);
    else { this.pending++; this.low -= 512; }
  }
  more() { this.range -= 2; this.norm(); }
  end() {
    this.trace?.(this.shifts, this.range - 2);
    this.low += this.range - 2;
    this.range = 2;
    this.norm();
    this.deliver(this.low >> 9);
    this.bits.put(this.low >> 8);
    this.bits.put(1);
    while (this.bits.count & 7) this.bits.put(0);
  }
}

function magnitude(ac, value, context) {
  for (let k = 2; k < Math.min(15, value); k++) ac.bin(context, 1);
  if (value < 15) return ac.bin(context, 0);
  let rem = value - 15, n = 0;
  while (rem >= (1 << n)) {
    ac.bypass(1);
    rem -= 1 << n++;
  }
  ac.bypass(0);
  while (n) ac.bypass((rem >> --n) & 1);
}

const cellAt = (x, y) => Math.min(134, y) * 240 + x;
const symbol = (row, i) => (row[i >> 3] >> (7 - (i & 7))) & 1;
function intra(bits, row) {
  const sample = (x, y) => 72 + 108 * symbol(row, cellAt(x, y));
  const ac = new Cabac(bits, true);
  const above = new Uint8Array(120);
  let left = false;
  for (let y = 0; y < 135; y += 2) {
    for (let x = 0; x < 240; x += 2) {
      let p = 0;
      if (x) p += sample(x - 1, y) + sample(x - 1, y + 1);
      if (y) p += sample(x, y - 1) + sample(x + 1, y - 1);
      p = x && y ? (p + 2) >> 2 : x || y ? (p + 1) >> 1 : 128;
      const a = sample(x, y), b = sample(x + 1, y);
      const c = sample(x, y + 1), d = sample(x + 1, y + 1);
      if (x || y) ac.more();
      ac.bin(3 + Number(!!x) + Number(!!y), 1);
      ac.more();
      ac.bin(6, 0); ac.bin(7, 0); ac.bin(9, 1); ac.bin(10, 0); ac.bin(64, 0);
      if (!y && x === 2) {
        ac.bin(60, 1); ac.bin(62, 1);
        for (let j = 2; j < 12; j++) ac.bin(63, 1);
        ac.bin(63, 0);
      } else ac.bin(60 + Number(!y && x === 4), 0);
      const v = [(a+b+c+d)/4-p, (a-b+c-d)/4, (a+b-c-d)/4, 0, (a-b-c+d)/4];
      for (let j = 0; j < v.length; j++) {
        v[j] = x || y ? Math.trunc(2 * v[j] / 27) : Math.round(v[j] * 4096 / 270);
      }
      let last = 4;
      while (last >= 0 && !v[last]) last--;
      ac.bin(85 + Number(!x || !!left) + 2 * Number(!y || !!above[x/2]), Number(last >= 0));
      left = above[x/2] = Number(last >= 0);
      for (let j = 0; j <= last; j++) {
        ac.bin(105 + j, Number(!!v[j]));
        if (v[j]) ac.bin(166 + j, Number(j === last));
      }
      let gt = 0, one = 0;
      for (let j = last; j >= 0; --j) {
        if (!v[j]) continue;
        const m = Math.abs(v[j]);
        ac.bin(227 + (gt ? 0 : Math.min(4, one + 1)), Number(m > 1));
        if (m > 1) magnitude(ac, m, 232 + Math.min(4, gt++));
        else one++;
        ac.bypass(v[j] < 0);
      }
    }
  }
  ac.end();
}

// BinaryPlan: trace one P picture. All sign positions and increments are
// invariant, so each subsequent row needs only a pass through the signs.
function binaryPlan() {
  const bits = new Bits(), trace = [];
  const ac = new Cabac(bits, false, (shift, range, cell) => trace.push({shift, range, cell}));
  for (let y = 0; y < 135; y += 2) {
    for (let x = 0; x < 240; x += 2) {
      if (x || y) ac.more();
      const near = Number(!!x) + Number(!!y);
      ac.bin(11 + near, 0);
      for (const j of [14, 15, 16, 40, 47]) ac.bin(j, 0);
      for (let k = 0; k < 4; k++) ac.bin(73, 1);
      ac.bin(77, 0); ac.bin(399 + near, 1); ac.bin(60, 0);
      for (let k = 0; k < 4; k++) {
        ac.bin(402, 1); ac.bin(417, 1); ac.bin(427, 0);
        ac.bypass(0, cellAt(x + (k & 1), y + (k >> 1)));
      }
    }
  }
  ac.end();
  const tail = bits.count - ac.shifts - 1;
  const length = bits.count / 8;
  const base = new Uint32Array(Math.floor(length / 2) + 3);
  const tmp = new Uint32Array(base.length);
  const count = 240 * 136;
  const positions = new Uint16Array(count), cells = new Uint16Array(count);
  const weights = new Uint32Array(count);
  let index = 0;
  for (const {shift, range, cell} of trace) {
    const offset = tail + ac.shifts - shift, pos = offset >> 4, weight = range << (offset & 15);
    if (cell === undefined) base[pos] += weight;
    else {
      positions[index] = pos;
      cells[index] = cell;
      weights[index++] = weight;
    }
  }
  if (index !== count || tail < 1 || tail > 8) throw Error('Invalid Grid plan');
  return (out, row) => {
    tmp.set(base);
    for (let j = 0; j < count; j++) tmp[positions[j]] += weights[j] * (1 - symbol(row, cells[j]));
    for (let j = 1; j < tmp.length; j++) tmp[j] += tmp[j-1] >>> 16;
    const end = out.count / 8 + length;
    for (let j = 1; j <= length; j++) out.data[end-j] = tmp[j >> 1] >>> ((j & 1) * 8);
    out.data[end-1] = (out.data[end-1] & (255 << tail)) | (1 << (tail-1));
    out.count = 8 * end;
  };
}

let predict;
export function picture(row, frame) {
  if (row.length !== 4050) throw Error('Invalid Grid row');
  const bits = new Bits();
  bits.slice(frame);
  if (frame % GOP === 0) {
    intra(bits, row);
    return bits.nal(0x65);
  }
  predict ??= binaryPlan();
  predict(bits, row);
  return bits.nal(0x41);
}
