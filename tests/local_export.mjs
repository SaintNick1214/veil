// Exercise both packaged implementations. The independent native checks
// in local_export.py read these disposable synthetic outputs.
import assert from 'node:assert/strict';
import {openAsBlob, readFileSync, writeFileSync} from 'node:fs';
import {randomBytes} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';

const [folder, work, source] = process.argv.slice(2);
const load = name => import(pathToFileURL(join(folder, name)));
const read = name => readFileSync(join(folder, name), 'utf8');
const {encryptMovie, openAccess, checkPassword, objectSize, CHUNK} = await load('local-crypto.mjs');
const {carrier, packets} = await load('local-grid.mjs');
const {presentation, stride} = await load('local-timing.mjs');
assert.equal(presentation(stride - 16, 1).seconds, 1.3);
assert.equal(presentation(stride - 15, 1).seconds, 2.6);
assert.equal(presentation(stride - 16, 1).slowSeconds, 3.25);
assert.equal(presentation(65536, 7).slowSeconds, 7);
assert.ok(presentation(objectSize(2 * 1024 ** 3), 36000).slowFrames * 3000 < 2 ** 32);
assert.equal(presentation(65536, 7).seconds, 7);
assert.equal(presentation(objectSize(2 * 1024 ** 3), 36000).frames, 720000);
for (const bad of [0, NaN, 36001, Infinity]) assert.throws(() => presentation(65536, bad));
const {picture, parameters, GOP} = await load('local-h264.mjs');
const {sha256} = await load('sha2.js');
const password = readFileSync(0, 'utf8');
const file = await openAsBlob(source);
const asBytes = async blob => new Uint8Array(await blob.arrayBuffer());
const equal = (a, b) => Buffer.from(a).equals(Buffer.from(b));
for (const invalid of ['short', ' '.repeat(18), 'x'.repeat(513), '\ud800'.repeat(20)]) {
  assert.throws(() => checkPassword(invalid));
}
for (const size of [0, 15, 2 * 1024 ** 3 + 1]) {
  await assert.rejects(encryptMovie({size}, password, () => {}));
}
const progress = [];
const result = await encryptMovie(file, password, n => progress.push(n));
const {id, raw, object, access} = result;
const second = await encryptMovie(file, password, () => {});
assert.ok(id !== second.id && !equal(raw, second.raw));
const sealed = await asBytes(access), again = await asBytes(second.access);
assert.equal(sealed.length, 100);
for (const [a, b] of [[8,24], [24,40], [40,52], [52,100]]) {
  assert.ok(!equal(sealed.slice(a,b), again.slice(a,b)));
}
assert.ok(!Buffer.from(sealed).includes(raw) && !Buffer.from(sealed).includes(password));
assert.equal(progress.length, Math.ceil(file.size / CHUNK));
assert.ok(progress.every((n,i) => n > (progress[i-1] || 0) && n <= 1));
assert.equal(progress.at(-1), 1);
assert.equal(object.size, objectSize(file.size));
const opened = await openAccess(access, password);
assert.ok(opened.id === id && equal(opened.raw, raw));
await assert.rejects(openAccess(access, password + '!'), /unlock access/);
for (const pos of [0, 8, 24, 40, 52, 99]) {
  const broken = sealed.slice();
  broken[pos] ^= 1;
  await assert.rejects(openAccess(new Blob([broken]), password));
}
for (const bad of [access.slice(0,99), new Blob([access, 'x'])]) {
  await assert.rejects(openAccess(bad, password));
}

// The real authenticated browser readers with an in-memory source and no network.
const parse = new Function(read('access.js') + '\nreturn VeilAccess;')();
const text = 'ODRK2.' + id + '.' + Buffer.from(raw).toString('base64url');
const key = await parse.importKey(id, text);
const reader = new Function('location', 'VEIL_SURFACE', 'veilHashes',
  read('bytes.js') + '\nreturn ByteWatch;')({protocol:'chrome-extension:'},
    {rendered:true, progressive:true}, {sha256});
globalThis.isSecureContext = true;
const clear = await asBytes(file);
const bytes = await asBytes(object);
const ctrl = new AbortController();
const movie = await reader.prepareRendered(id, bytes, key, ctrl.signal);
assert.ok(equal(await asBytes(movie.movie), clear));
const stream = await reader.prepareGridStream(id, {
  size:bytes.length, read:async (a,b) => bytes.subarray(a,b),
}, key, ctrl.signal);
assert.equal(await stream.verify(), Buffer.from(sha256(clear)).toString('hex'));
for (const pos of [8, 24, 552, bytes.length - 1]) {
  const broken = bytes.slice();
  broken[pos] ^= 1;
  await assert.rejects(reader.prepareRendered(id, broken, key, ctrl.signal));
}
const wrong = await crypto.subtle.importKey('raw', second.raw, 'AES-GCM', false, ['decrypt']);
await assert.rejects(reader.prepareRendered(id, bytes, wrong, ctrl.signal));
ctrl.abort();
const frames = [];
const packed = await carrier(object, 10, n => frames.push(n));
assert.equal(frames.at(-1), 1);
assert.ok(packed.slowSeconds >= packed.seconds && packed.slow.size <= packed.video.size);
for (const [name, blob] of [['object.odrb',object], ['access.veilkey',access],
                            ['carrier.mp4',packed.video], ['slow.mp4',packed.slow]]) {
  writeFileSync(join(work, name), await asBytes(blob), {flag:'wx', mode:0o600});
}
const group = randomBytes(24 * 4038);
const encoded = [...packets(group, 257)];
const rows = new Function(read('grid-rows.js') + '\nreturn globalThis.veilGridRows;')();
assert.ok(encoded.every(row => rows.valid(row, 8, 258, 26)));
const received = new Map(encoded.flatMap((row,i) =>
  i === 0 || i === 9 ? [] : [[i, row.slice(8,-4)]]));
assert.ok(equal(Buffer.concat(rows.erasures(received)), group));
writeFileSync(join(work, 'rows'), Buffer.concat(encoded));
const input = randomBytes(245 * 4050);
input.fill(0, 0, 4050);
input.fill(255, 120 * 4050, 121 * 4050);
const prefix = Buffer.from([0,0,0,1]), units = [];
for (let i = 0; i < input.length / 4050; i++) {
  if (i % GOP === 0) for (const p of parameters) units.push(prefix, p);
  units.push(prefix, picture(input.subarray(i * 4050, (i + 1) * 4050), i));
}
writeFileSync(join(work, 'symbols'), input);
writeFileSync(join(work, 'grid.h264'), Buffer.concat(units));
console.log('PASS fresh object, key, salt and nonce, wrong password, corrupt headers, tags and records, both ByteWatch readers, two repaired rows');
