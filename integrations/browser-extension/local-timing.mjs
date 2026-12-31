// Match the existing 8-pixel Grid layout. Use the MP4 sample clock to
// leave 50 ms per row. Firefox can report zero dropped frames at 30 fps
// while its visible-frame callbacks still miss too many unique packets.
// Match Admin's single-layer transport.DEFAULT_REPAIR. Both rates repeat
// the same protected groups. tests/local_export.py compares the pictures.
export const width = 4038, rows = 24, repairFrames = 2, count = rows + repairFrames, stride = rows * width;
export const fps = 20, slowFps = 8, limitSeconds = 36000;

// Mirror panel_grid.layout. The CLI rechecks the actual .odrb size.
// Allow a final recovery window before the last displayed frame.
export function panelFits(objectSize, durationMs) {
  const groups = Math.ceil((objectSize + 16) / stride);
  const updates = Math.ceil(groups / 4) * 13;
  if (!Number.isSafeInteger(objectSize) || objectSize <= 552 || objectSize > 2 ** 31 + 2 ** 20 ||
      !Number.isSafeInteger(durationMs) || durationMs < 1 || durationMs > limitSeconds * 1000 ||
      updates > 65536) return false;
  const last = updates - 1;
  const tail = last - 169;
  const tick = last < 169 ? 14 + Math.floor(25 * last / 13) :
    (1 + Math.floor(tail / 176)) * 360 + Math.floor(25 * (tail % 176) / 13);
  return tick + 25 <= Math.ceil(durationMs * 60 / 1000);
}

// The local companion counts the staggered pairs again before writing.
// A data-rate fit alone cannot predict a site's re-encoding.
export function transcodeProfile(objectSize, durationMs) {
  if (!Number.isSafeInteger(objectSize) || objectSize<=2*stride || objectSize>2**31+2**20 ||
      !Number.isSafeInteger(durationMs) || durationMs<1 || durationMs>limitSeconds*1000) return null;
  const groups=Math.ceil((objectSize+16)/stride);
  const updates=17+Math.floor((groups-2)/2)*13+(groups%2)*5;
  if (updates*3<=Math.ceil(durationMs*30/1000)) return 'hd';
  if (updates*2+8<=Math.ceil(durationMs*60/1000)) return 'hd60';
  return null;
}

export function presentation(objectSize, duration) {
  if (!Number.isSafeInteger(objectSize) || objectSize <= 552 || objectSize > 0xffffffff ||
      !Number.isFinite(duration) || duration <= 0 || duration > limitSeconds) throw Error('Invalid Grid size or duration');
  const groups = Math.ceil((objectSize + 16) / stride);
  const required = groups * count;
  const frames = Math.max(required, Math.round(duration * fps));
  const slowFrames = Math.max(required, Math.round(duration * slowFps));
  return {groups, required, frames, seconds:frames / fps, slowFrames, slowSeconds:slowFrames / slowFps};
}
