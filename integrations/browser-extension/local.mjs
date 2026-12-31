import {indexOfMovie} from './stream.mjs';
import {fps, slowFps, limitSeconds, presentation, panelFits, transcodeProfile, stride, rows, repairFrames} from './local-timing.mjs';
import {ACCESS_SIZE, MAX_INPUT, LocalError, checkPassword, objectSize} from './local-crypto.mjs';

if (window.top !== window) throw Error('Top-level tools only');
const api = globalThis.browser ?? chrome;
const $ = id => document.getElementById(id);
const port = api.runtime.connect({name:'veil-local'});
let action = location.hash === '#access' ? 'open' : 'create';
let worker, session, pending, selection, revision = 0, stopped = false;
const outputs = ['download-video', 'download-access', 'download-object', 'download-slow'];
const sizeText = n => n >= 1048576 ? (n / 1048576).toFixed(1) + ' MiB' : Math.ceil(n / 1024) + ' KiB';
const seconds = n => {
  const pad = k => String(Math.floor(k)).padStart(2, '0');
  const minutes = Math.floor(n / 60);
  return (minutes < 60 ? minutes : Math.floor(minutes / 60) + ':' + pad(minutes % 60)) + ':' + pad(n % 60);
};

function clearResults() {
  for (const id of outputs) {
    const link = $(id);
    if (link.hasAttribute('href')) URL.revokeObjectURL(link.href);
    link.removeAttribute('href');
    link.removeAttribute('download');
  }
  $('extra').open = false;
  $('panel-info').textContent = '';
  $('video-id').textContent = $('saved').textContent = $('carrier-info').textContent = $('slow-info').textContent = '';
}
function clearPasswords() {
  $('password').value = $('again').value = '';
}
function view(name) {
  for (const id of ['setup', 'working', 'result']) $(id).hidden = id !== name;
  $('create-tab').disabled = $('open-tab').disabled = name === 'working';
  $('fields').disabled = !session || name !== 'setup';
  $('error').textContent = $('notice').textContent = '';
}
function reset(next = action) {
  ++revision;
  worker?.terminate();
  worker = pending = selection = null;
  clearResults();
  $('job').reset();
  clearPasswords();
  action = next;
  const create = action === 'create';
  $('create-tab').setAttribute('aria-pressed', String(create));
  $('open-tab').setAttribute('aria-pressed', String(!create));
  $('heading').textContent = create ? 'Encrypt a video' : 'Open an access file';
  $('explain').textContent = create ?
    'VEIL encrypts the entire MP4, including its audio, on this device. Your new key is saved in your vault.' :
    'Choose the private file from the owner and enter the video password to save this offline key in your vault.';
  $('input').accept = create ? '.mp4,video/mp4' : '.veilkey';
  $('filename').textContent = create ? 'Choose an MP4' : 'Choose an access file';
  $('input').setAttribute('aria-label', $('filename').textContent);
  $('pick').textContent = 'Browse';
  $('file-info').textContent = create ? 'H.264 video with or without AAC audio · Up to 2 GiB' : 'Password-protected .veilkey';
  $('timing').textContent = '';
  $('object-choice').hidden = !create;
  $('confirm-field').hidden = !create;
  $('again').disabled = !create;
  $('pass-help').textContent = create ?
    'Use at least 12 characters. Choose a different password from your vault password.' :
    'Use the password the owner shared separately. Never enter your vault password here.';
  $('scope').textContent = create ?
    'Anyone with the access file and video password can watch the matching video. Offline access can’t be revoked.' :
    'This key works on any supported site. It does not expire and the owner can’t revoke it.';
  $('start-job').textContent = create ? 'Encrypt and save key' : 'Unlock and save key';
  $('start-job').disabled = true;
  view('setup');
}
function fail(message, focus) {
  worker?.terminate();
  worker = pending = null;
  clearPasswords();
  view('setup');
  $('error').textContent = message;
  if (focus) $(focus).focus();
}
function setSession(next) {
  if (session !== next) {
    session = next;
    reset();
  }
  $('vault-status').textContent = session ? 'Vault unlocked' : 'Vault locked';
  $('vault-status').toggleAttribute('data-open', !!session);
  $('locked').hidden = !!session;
}
function progress(stage, percent) {
  $('stage').textContent = stage;
  $('percent').textContent = percent + '%';
  $('progress').value = percent;
}
function download(id, blob, suffix) {
  $(id).download = 'VEIL-' + $('video-id').textContent + suffix;
  $(id).href = URL.createObjectURL(blob);
}
function panelInstructions(size, duration) {
  const ms = Math.round(duration * 1000);
  const profile=transcodeProfile(size,ms);
  const direct=panelFits(size,ms);
  if (!direct && !profile)
    return 'This movie does not fit the timed Grid profiles. Use Watch or export a lower bitrate MP4.';
  const command=' --duration-ms '+ms;
  const choices=[];
  if (direct) choices.push('For a host that preserves the original file, use panel_grid.py'+command+'.');
  if (profile) choices.push('For a transcode test, use transcode_grid.py --profile '+profile+command+
    '. Check playback at full quality before sharing.');
  else if (size>2*stride) choices.push('Transcode Grid needs a lower bitrate for this duration.');
  return choices.join(' ')+' Run the script locally. Keep the access file private.';
}
function finished(message) {
  if (!pending || pending.id !== message.saved) return;
  const result = pending;
  const {hasAudio, duration} = selection;
  reset();
  view('result');
  const create = action === 'create';
  const title = hasAudio ? 'Video and audio encrypted' : 'Video encrypted';
  $('done').textContent = create ? title : message.existing ? 'Already saved' : 'Your key is ready';
  $('video-id').textContent = result.id;
  const objectOnly = create && !result.video;
  $('saved').textContent = objectOnly ?
    'Key saved in My vault. Download both files separately. Keep your original until you’ve checked playback.' : create ?
    'Key saved in My vault. Download an MP4 and the access file separately. Keep your original until you’ve checked playback.' :
    'The matching offline key is in My vault. Keep it unlocked and play the encrypted video from the beginning.';
  $('exports').hidden = !create;
  $('low-rate').hidden = $('extra').hidden = !create || objectOnly;
  if (create) {
    download('download-access', result.access, '.veilkey');
    $('output-kind').textContent = objectOnly ? 'Encrypted object' : 'Encrypted video';
  }
  if (objectOnly) {
    $('carrier-info').textContent = sizeText(result.object.size) + ' · Open in Watch. ' +
      panelInstructions(result.object.size, duration);
    $('download-video').textContent = 'Download encrypted .odrb';
    download('download-video', result.object, '.odrb');
  } else if (create) {
    $('carrier-info').textContent = sizeText(result.video.size) + ' · ' + seconds(Math.ceil(result.seconds)) +
      ' · 1080p Grid MP4. ' + (hasAudio ?
        'VEIL restores the original sound during authorized playback. The locked grid has no sound.' :
        'Your original has no audio track.');
    $('download-video').textContent = 'Download ' + fps + ' fps MP4';
    download('download-video', result.video, '.mp4');
    download('download-object', result.object, '.odrb');
    $('panel-info').textContent = panelInstructions(result.object.size, duration);
    $('slow-info').textContent = sizeText(result.slow.size) + ' · ' + seconds(Math.ceil(result.slowSeconds)) +
      ' · Save this copy before closing if the player might miss frames. It uses the same access file.' +
      (result.slowSeconds > result.seconds + .25 ? ' Allow extra time for buffering.' : '');
    $('download-slow').textContent = 'Download ' + slowFps + ' fps MP4';
    download('download-slow', result.slow, '-' + slowFps + 'fps.mp4');
  }
  $('done').focus();
}

async function inspect(file) {
  if (action === 'open') {
    if (file.size !== ACCESS_SIZE) throw new LocalError('Choose the 100-byte .veilkey file saved with the video.');
    const header = new Uint8Array(await file.slice(0, 24).arrayBuffer());
    if (new TextDecoder().decode(header.subarray(0, 8)) !== 'VEILKEY1')
      throw new LocalError('Choose a VEIL access file (.veilkey).');
    return {summary:'Video ID ' + Array.from(header.subarray(8), b => b.toString(16).padStart(2, '0')).join('')};
  }
  if (file.size < 16 || file.size > MAX_INPUT)
    throw new LocalError('Choose a nonempty MP4 up to 2 GiB.');
  const slice = async (start, length) => {
    if (length > 6 * 1024 * 1024 || start < 0 || start + length > file.size) throw Error();
    return new Uint8Array(await file.slice(start, start + length).arrayBuffer());
  };
  // Reuse the real playback parser and its codec, track and sample limits.
  const {tracks, duration, indexEnd} = await indexOfMovie(slice, file.size);
  if (duration > limitSeconds) throw new LocalError('Choose a video up to 10 hours long.');
  const size = objectSize(file.size);
  if (size > 2 * stride && tracks.some(t => t.samples[0].offset < indexEnd))
    throw new LocalError('This MP4 needs its index at the front. Export with Fast Start enabled, then try again.');
  const planned = presentation(size, duration).seconds;
  let timing = 'Both MP4 versions use ' + repairFrames + ' repair frames per ' + rows + ' data frames.';
  if (planned > duration + .25)
    timing += ' The ' + fps + ' fps MP4 will run ' + seconds(Math.ceil(planned)) + '. Playback may pause for data. Use a lower bitrate for players that require the original duration.';
  const hasAudio = tracks.some(track => !track.video);
  const media = hasAudio ? 'H.264 video + AAC audio' : 'H.264 video · No audio track';
  return {duration, hasAudio, summary:sizeText(file.size) + ' · ' + seconds(duration) + ' · ' + media, timing};
}
function timingHint() {
  $('timing').textContent = action !== 'create' ? '' : $('object-only').checked ?
    'Skip both Grid MP4 downloads. ' + (selection ?
      panelInstructions(objectSize(selection.file.size), selection.duration) :
      'Grid packaging uses a separate local script.') : selection?.timing || '';
}
$('object-only').onchange = timingHint;
$('input').onchange = async () => {
  const file = $('input').files[0];
  const current = ++revision;
  selection = null;
  clearPasswords();
  if (!file) return reset();
  $('filename').textContent = file.name;
  $('file-info').textContent = 'Checking the file…';
  $('pick').textContent = 'Change';
  $('timing').textContent = $('error').textContent = $('notice').textContent = '';
  $('start-job').disabled = true;
  try {
    const info = await inspect(file);
    if (current !== revision) return;
    $('file-info').textContent = info.summary;
    selection = {file, duration:info.duration, hasAudio:info.hasAudio, timing:info.timing};
    timingHint();
    $('start-job').disabled = false;
  } catch (error) {
    if (current !== revision) return;
    reset();
    fail(error instanceof LocalError ? error.message :
      'Choose a readable MP4 with one H.264 video track and up to one AAC audio track. If your video has sound, export it with AAC audio.', 'input');
  }
};

function save(result) {
  // The raw key travels only on the private extension port. Keep it out of
  // DOM, URLs, output filenames, logs, clipboard and the download objects.
  const {raw, id} = result;
  delete result.raw;
  try {
    $('cancel-job').disabled = true;
    progress('Saving the key to your vault', 99);
    pending = result;
    const b64 = btoa(String.fromCharCode(...raw)).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
    port.postMessage({action, session, id, key:'ODRK2.' + id + '.' + b64});
  } finally { raw.fill(0); }
}
$('job').onsubmit = event => {
  event.preventDefault();
  if (worker || pending || !session) return;
  if (!selection) return fail('Choose a file before continuing.', 'input');
  const password = $('password').value;
  try { checkPassword(password); }
  catch (error) { return fail(error.message, 'password'); }
  if (action === 'create' && password !== $('again').value)
    return fail('The video passwords don’t match. Enter them again.', 'password');
  clearPasswords();
  view('working');
  $('cancel-job').disabled = false;
  progress('Preparing your file', 0);
  $('stage').focus();
  try {
    const active = worker = new Worker('local-worker.mjs', {type:'module'});
    active.onerror = event => {
      event.preventDefault();
      if (worker === active) fail('Local processing stopped. Reopen the tools and try a smaller video.');
    };
    active.onmessageerror = () => {
      if (worker === active) fail('Couldn’t read the result. Reopen the tools and retry with a smaller file.');
    };
    active.onmessage = ({data}) => {
      if (worker !== active) return;
      if (data.error) return fail(data.error, 'password');
      if (!data.result) return progress(data.stage, data.percent);
      active.terminate();
      worker = null;
      try { save(data.result); }
      catch { fail('Couldn’t reach your vault. Reopen VEIL to try again.'); }
    };
    port.postMessage({action:'activity'});
    active.postMessage({file:selection.file, duration:selection.duration, action, password,
      objectOnly:action === 'create' && $('object-only').checked});
  } catch { fail('Couldn’t start local processing. Reopen VEIL and try again.'); }
};
$('cancel-job').onclick = () => {
  if (pending) return;
  reset();
  $('notice').textContent = 'Cancelled. No key or files were saved.';
  $('input').focus();
};
$('reset').onclick = () => { reset(); $('heading').focus(); };
for (const mode of ['create', 'open']) $(mode + '-tab').onclick = () => {
  if (action !== mode) { reset(mode); $('heading').focus(); }
};
port.onMessage.addListener(message => {
  if (typeof message.open === 'boolean') setSession(message.open ? message.session : null);
  else if (message.error) fail(message.error);
  else if (message.saved) finished(message);
});
const timer = setInterval(() => port.postMessage({action:'state'}), 2000);
port.onDisconnect.addListener(() => {
  clearInterval(timer);
  setSession(null);
  if (!stopped) $('locked').textContent = 'The vault disconnected. Close this tab and reopen VEIL from the toolbar.';
});
window.addEventListener('pagehide', () => {
  stopped = true;
  clearInterval(timer);
  reset();
  port.disconnect();
}, {once:true});
reset();
port.postMessage({action:'state'});
