// ODRB v2 as defined in odrm/format.py and docs/FORMAT.md. Each call owns
// a new object ID and independent key. The password protects only a separate
// viewing-key file, never the Grid envelope or the existing vault.
import {sha256} from './sha2.js';

export const CHUNK = 128 * 1024;
export const MAX_INPUT = 2 * 1024 ** 3; // owner_media.LIMIT
export const ACCESS_SIZE = 100;
const utf8 = new TextEncoder();
const magic = utf8.encode('VEILKEY1');
const hex = data => Array.from(data, x => x.toString(16).padStart(2, '0')).join('');
const random = length => crypto.getRandomValues(new Uint8Array(length));

export class LocalError extends Error {}

export function checkPassword(password) {
  if (typeof password !== 'string' || password.length > 512 || [...password.trim()].length < 12 ||
      !password.isWellFormed() || /[\r\n]/.test(password)) {
    throw new LocalError('Use a separate video password of 12 to 512 characters.');
  }
}

async function passwordKey(password, salt, usage) {
  checkPassword(password);
  const material = utf8.encode(password);
  try {
    const base = await crypto.subtle.importKey('raw', material, 'PBKDF2', false, ['deriveKey']);
    return await crypto.subtle.deriveKey(
      {name:'PBKDF2', hash:'SHA-256', iterations:600000, salt}, base,
      {name:'AES-GCM', length:256}, false, [usage]
    );
  } finally { material.fill(0); }
}

// Fixed-size binary envelope. Authenticate the complete header (including
// version and video ID) and never read a KDF cost or algorithm from a file.
async function protect(id, raw, password) {
  const header = new Uint8Array(52);
  header.set(magic);
  header.set(id, 8);
  const salt = random(16), iv = random(12);
  header.set(salt, 24);
  header.set(iv, 40);
  const key = await passwordKey(password, salt, 'encrypt');
  const cipher = await crypto.subtle.encrypt({name:'AES-GCM', iv, additionalData:header}, key, raw);
  return new Blob([header, cipher], {type:'application/octet-stream'});
}

export async function openAccess(file, password) {
  if (file.size !== ACCESS_SIZE) throw new LocalError('Choose the 100-byte .veilkey file saved with the video.');
  const data = new Uint8Array(await file.arrayBuffer());
  if (data.length !== ACCESS_SIZE || !magic.every((x, i) => x === data[i]))
    throw new LocalError('Choose a VEIL password-protected access file (.veilkey).');
  const key = await passwordKey(password, data.subarray(24, 40), 'decrypt');
  try {
    const raw = await crypto.subtle.decrypt({
      name:'AES-GCM', iv:data.subarray(40, 52), additionalData:data.subarray(0, 52),
    }, key, data.subarray(52));
    return {id:hex(data.subarray(8, 24)), raw:new Uint8Array(raw)};
  } catch {
    throw new LocalError('Couldn’t unlock access. Check the video password or ask for a fresh copy of the file.');
  }
}

export function objectSize(size) {
  return 552 + size + 16 * Math.ceil(size / CHUNK);
}

export async function encryptMovie(file, password, progress) {
  if (!Number.isSafeInteger(file.size) || file.size < 16 || file.size > MAX_INPUT)
    throw new LocalError('Choose a nonempty MP4 up to 2 GiB. Use desktop Admin for other inputs.');
  const id = random(16), raw = random(32);
  const hash = sha256.create();
  let done = false;
  try {
    const access = await protect(id, raw, password);
    password = '';
    const key = await crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt']);
    const prefix = new Uint8Array(24);
    prefix.set(utf8.encode('ODRB'));
    prefix[4] = 2;
    prefix.set(id, 8);
    async function record(sequence, bytes) {
      const iv = new Uint8Array(12), aad = new Uint8Array(28);
      new DataView(iv.buffer).setUint32(8, sequence);
      aad.set(prefix);
      aad.set(iv.subarray(8), 24);
      return crypto.subtle.encrypt({name:'AES-GCM', iv, additionalData:aad}, key, bytes);
    }
    const parts = [];
    let seq = 1;
    for (let offset = 0; offset < file.size; offset += CHUNK) {
      const input = new Uint8Array(await file.slice(offset, offset + CHUNK).arrayBuffer());
      try {
        if (input.length !== Math.min(CHUNK, file.size - offset))
          throw new LocalError('The source changed. Choose the original video again.');
        hash.update(input);
        parts.push(new Blob([await record(seq++, input)]));
      } finally { input.fill(0); }
      progress(Math.min(1, (offset + CHUNK) / file.size));
    }
    const track = {kind:'original', size:file.size, mime:'video/mp4', sha256:hex(hash.digest())};
    const manifest = utf8.encode(JSON.stringify({chunk:CHUNK, tracks:[track]}).padEnd(512, ' '));
    if (manifest.length !== 512) throw Error('Manifest overflow');
    let metadata;
    try { metadata = await record(0, manifest); }
    finally { manifest.fill(0); }
    const object = new Blob([prefix, metadata, ...parts], {type:'application/octet-stream'});
    if (object.size !== objectSize(file.size)) throw Error('Incomplete object');
    done = true;
    return {id:hex(id), raw, access, object};
  } finally {
    if (!done) {
      hash.destroy();
      raw.fill(0);
    }
  }
}
