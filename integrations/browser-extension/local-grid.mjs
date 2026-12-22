// owner_media.carrier, single-layer mode. An entire VEILGB01 envelope
// precedes any optional timing repeats. Never send clear media to this writer.
import {add, coeff, crcTable} from './local-fec.mjs';
import {picture} from './local-h264.mjs';
import {mux} from './local-mp4.mjs';
import {width, rows, stride, count, fps, slowFps, presentation} from './local-timing.mjs';

export function* packets(group, index) {
  if (group.length !== stride) throw Error('Invalid group size');
  const parts = Array.from({length:rows}, (_, i) => group.subarray(i * width, (i + 1) * width));
  for (let i = 0; i < count; i++) {
    const row = new Uint8Array(width + 12);
    const header = new DataView(row.buffer);
    row.set([79, 68, 8]);
    header.setUint32(3, index);
    row[7] = i;
    if (i < rows) row.set(parts[i], 8);
    else {
      const parity = row.subarray(8, -4);
      parts.forEach((data, j) => add(parity, data, coeff(i, j)));
    }
    let crc = 0xffffffff;
    for (let j = 0; j < row.length - 4; j++) crc = crcTable[(crc ^ row[j]) & 255] ^ (crc >>> 8);
    header.setUint32(row.length - 4, crc ^ 0xffffffff);
    yield row;
  }
}

export async function carrier(object, duration, progress) {
  const prefix = new Uint8Array(16);
  prefix.set(new TextEncoder().encode('VEILGB01'));
  new DataView(prefix.buffer).setUint32(12, object.size);
  const envelope = new Blob([prefix, object]);
  const {groups, required, frames, seconds, slowFrames, slowSeconds} = presentation(object.size, duration);
  const lengths = new Uint32Array(required);
  let frame = 0;
  const chunks = [];
  // Batch reads and output Blobs, retaining only a small byte window in JS.
  for (let first = 0; first < groups; first += 8) {
    const end = Math.min(first + 8, groups);
    const piece = envelope.slice(first * stride, end * stride);
    const data = new Uint8Array((end - first) * stride);
    const body = new Uint8Array(await piece.arrayBuffer());
    if (body.length !== piece.size) throw Error('Incomplete Grid input');
    data.set(body);
    const samples = [];
    for (let i = first; i < end; i++) {
      const offset = (i - first) * stride;
      for (const row of packets(data.subarray(offset, offset + stride), i)) {
        const nal = picture(row, frame);
        const length = new Uint8Array(4);
        new DataView(length.buffer).setUint32(0, nal.length);
        lengths[frame++] = 4 + nal.length;
        samples.push(length, nal);
      }
    }
    chunks.push(new Blob(samples));
    progress(end / groups);
  }
  // The two MP4s reference the same encoded cycle. The lower frame rate
  // gives slower devices more time per row without re-encrypting anything.
  const cycle = new Blob(chunks);
  const video = mux(cycle, lengths, frames, fps);
  const slow = mux(cycle, lengths, slowFrames, slowFps);
  return {video, seconds, slow, slowSeconds};
}
