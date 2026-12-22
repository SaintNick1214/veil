// Fast-start MP4 for Grid's one silent, constant-rate AVC track. There is
// one chunk and no frame reordering, source metadata or private side track.
import {parameters, GOP} from './local-h264.mjs';
import {fps, slowFps, limitSeconds} from './local-timing.mjs';

const text = s => new TextEncoder().encode(s);
const zeros = n => new Uint8Array(n);
function ints(width, values) {
  const bytes = zeros(width * values.length);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < values.length; i++) {
    if (width === 4) view.setUint32(4 * i, values[i]);
    else view.setUint16(2 * i, values[i]);
  }
  return bytes;
}
const u16 = (...v) => ints(2, v);
const u32 = (...v) => ints(4, v);
function box(name, ...parts) {
  const size = 8 + parts.reduce((sum, part) => sum + part.length, 0);
  const buffer = zeros(size);
  let offset = 0;
  for (const part of [u32(size), text(name), ...parts]) {
    buffer.set(part, offset);
    offset += part.length;
  }
  return buffer;
}
const full = (name, ...parts) => box(name, u32(0), ...parts);

function description() {
  const [sps, first, second] = parameters;
  const avc = box('avcC', Uint8Array.of(1, sps[1], sps[2], sps[3], 255, 225),
    u16(sps.length), sps, Uint8Array.of(2), u16(first.length), first, u16(second.length), second,
    Uint8Array.of(253, 248, 248, 0));
  const entry = box('avc1', zeros(6), u16(1), zeros(16), u16(1920, 1080),
    u32(72 << 16, 72 << 16, 0), u16(1), zeros(32), u16(24, 65535), avc);
  return full('stsd', u32(1), entry);
}

export function mux(cycle, lengths, frames, rate) {
  // A long low-rate presentation can exceed ten hours. Use a smaller
  // clock for this variant so 32-bit movie durations remain sufficient.
  const timescale = rate === slowFps ? 24000 : 90000, ticks = timescale / rate;
  const cycleFrames = lengths.length;
  if (![fps, slowFps].includes(rate) || !cycleFrames || !Number.isSafeInteger(frames) ||
      frames < cycleFrames || frames > limitSeconds * fps || frames * ticks > 0xffffffff)
    throw Error('Invalid presentation length');
  const sizes = new Uint32Array(frames), sync = [];
  let size = 0;
  for (let i = 0; i < frames; i++) {
    const n = i % cycleFrames;
    if (n % GOP === 0) sync.push(i + 1);
    sizes[i] = lengths[n];
    size += sizes[i];
    if (i === cycleFrames - 1 && cycle.size !== size) throw Error('Incomplete Grid video');
  }
  if (size + 8 > 0xffffffff) throw Error('Grid video too large');
  const ftyp = box('ftyp', text('isom'), u32(512), text('isomiso2avc1mp41'));
  const matrix = u32(65536, 0, 0, 0, 65536, 0, 0, 0, 0x40000000);
  const clock = u32(0, 0, timescale, frames * ticks);
  const mvhd = full('mvhd', clock, u32(65536), u16(256), zeros(10), matrix, zeros(24), u32(2));
  const tkhd = box('tkhd', u32(3, 0, 0, 1, 0, frames * ticks), zeros(16), matrix,
    u32(1920 << 16, 1080 << 16));
  const mdhd = full('mdhd', clock, u16(0x55c4, 0));
  const hdlr = full('hdlr', u32(0), text('vide'), zeros(12), text('Grid\0'));
  const vmhd = box('vmhd', u32(1), zeros(8));
  const dinf = box('dinf', full('dref', u32(1), box('url ', u32(1))));
  const stts = full('stts', u32(1, frames, ticks));
  const stss = full('stss', u32(sync.length), ints(4, sync));
  const stsc = full('stsc', u32(1, 1, frames, 1));
  const stsz = full('stsz', u32(0, frames), ints(4, sizes));
  function index(offset) {
    const stco = full('stco', u32(1, offset));
    const stbl = box('stbl', description(), stts, stss, stsc, stsz, stco);
    const minf = box('minf', vmhd, dinf, stbl);
    return box('moov', mvhd, box('trak', tkhd, box('mdia', mdhd, hdlr, minf)));
  }
  const moov = index(ftyp.length + index(0).length + 8);
  const parts = [ftyp, moov, u32(size + 8), text('mdat')];
  // As in owner_media.presentation, repeat only protected samples when
  // there is spare presentation time. Each cycle starts with an IDR.
  for (let i = 0; i < Math.floor(frames / cycleFrames); i++) parts.push(cycle);
  if (size % cycle.size) parts.push(cycle.slice(0, size % cycle.size));
  return new Blob(parts, {type:'video/mp4'});
}
