'use strict';
// The background owns playback across popup opens. All state in this
// file is volatile. A background restart drops access and closes ports.
let source = {}, run = null, generation = 0, proof = null;
let status = 'Waiting for a VEIL video.', progress = '';
function statusText(text) { status = text; }
function playbackProof(signal) {
  signal.throwIfAborted();
  const current = proof = {};
  signal.addEventListener('abort', () => { if (proof === current) proof = null; }, {once:true});
  return current;
}
function closeMovie() {
  ++generation;
  run?.abort();
  run = null;
  progress = '';
}
function fail(message) {
  closeMovie();
  statusText(message);
}

async function play(grant, key, remember, device = false, detectedId = null, placement = null) {
  if (run) return;
  const {signal} = run = new AbortController();
  try {
    // A pasted key/link may authorize only the selected, verified site slot.
    // Never render from a title hint or fall back to playback in the vault.
    placement = placement || {...source};
    const {origin,tabId,id,detected} = placement;
    const config = await mediaConfig(VEIL_SURFACE,origin);
    if (!detected || !config?.surfaces[origin] || !await siteEnabled(origin) ||
        !await Vault.current()) return fail('Unlock the vault and open a supported video with website access.');
    // All-sites discovery may identify a Grid video even for an older
    // library-only invitation. Resolve the permitted path before issuance.
    const pairedOnly = config.issuerOnly && !Vault.get(id)?.offline &&
      await DeviceAccess.pairedOnly(id,origin);
    const [check] = await api.scripting.executeScript({target:{tabId},func:readEvidence,
      args:[pairedOnly ? {...config,rendered:false} : config,origin,false,true]});
    if (signal.aborted) return;
    if (check.result?.id !== id) return fail('Open the matching video on its website.');
    if (check.result.needsLibraryGrant && !pairedOnly)
      return fail('The beginning of the VEIL video was missed. Play it again from the start.');
    if (config.rendered && check.result.grid) {
      if (detectedId !== id) return fail('Use the direct grant for this visible Grid video.');
      placement.grid=check.result.grid;
      return await playRendered(placement,signal);
    }
    if (config.issuerOnly) {
      if (!detectedId || !check.result.pair) return fail('A current direct grant is required for this library.');
      placement.pair = check.result.pair;
    }
    let expectedStore = placement.origin;
    if (detectedId) {
      statusText('VEIL video recognized. Checking shared access…');
      const access = await DeviceAccess.resolve(detectedId, signal, placement?.pair, placement?.origin);
      expectedStore = access.store;
      if (signal.aborted) return;
      key = access.key;
      grant = access.link;
    }
    const link = ByteWatch.parse(grant, [expectedStore]);
    if (detectedId && link.id !== detectedId) return fail('The shared link does not match this video.');
    if (source.id && link.id !== source.id) return fail('This link does not match the selected item.');
    if (link.key !== undefined) return fail('Use a separate-key Watch link.');
    if (new URL(link.url).origin !== expectedStore) return fail('Use the configured encrypted store.');
    if (remember && !Vault.unlocked()) return fail('Unlock your vault before saving.');
    if (device) {
      statusText('Authorizing this device…');
      if (remember && Vault.get(link.id)?.key) {
        return fail('A manual key is saved for this video. Uncheck Save to keep it, or forget that entry first.');
      }
      key = await DeviceAccess.issue(link.id, signal, device);
      if (signal.aborted) return;
    }
    if (!key) return fail('Enter the viewing key or unlock the vault.');
    // Save a device reference for online playback. Never put a session key in the vault.
    const entry = remember ? {grant, ...(device ? {device} : {key}), origin:source.origin || null} : null;
    statusText('Checking authorized media…');
    const opening = ByteWatch.prepareSurface(link, key, signal);
    key = grant = '';
    const verified = await opening;
    if (signal.aborted) return;
    if (!await Vault.current() || !await siteEnabled(placement.origin)) throw Error();
    if (signal.aborted) return;
    await showAtSource(placement, verified, signal,
      category => {
        if (!signal.aborted) fail(category ?
          'Could not stream this movie. Check the MP4 index and codecs. ('+category+')' : 'In-page session closed.');
      }, statusText);
    if (signal.aborted || !entry) return;
    try {
      await Vault.change(link.id,entry);
    } catch { if (!signal.aborted) statusText('Could not save access. Unlock again and retry.'); }
  } catch (err) {
    if (signal.aborted) return;
    const safe = /^(Invalid watch link|This viewing key|Authentication failed|The link and encrypted object|The encrypted object|This original needs|Storage did not|Storage could not|This encrypted object|Access expired|This browser needs|The recovered track|Use HTTPS|An encrypted range|Oversized encrypted range)\b/;
    fail(err instanceof DeviceAccess.AccessError || safe.test(err.message) ||
      (VEIL_SURFACE.rendered && err instanceof GridReadError) ? err.message :
      placement ? 'This page could not present the private movie in place.' : 'Could not open this movie.');
  }
}

async function resume() {
  const {tabId,origin,id,detected} = source;
  if (run || !detected || !Vault.unlocked()) return;
  const entry = Vault.get(id);
  const snapshot = generation;
  const config = await mediaConfig(VEIL_SURFACE, origin);
  const offline = entry?.offline && !!entry.key;
  let eligible = !config?.issuerOnly && !offline && entry && entry.origin === origin;
  if (!eligible && !selectedDevice && !offline) return;
  if (!await siteEnabled(origin)) return;
  try {
    // Recheck after unlock, site revocation, navigation or a source change.
    const [scan] = await api.scripting.executeScript({target:{tabId}, func:readEvidence,
      args:[config, origin, false, true]});
    if (scan.result?.id !== id || !await siteEnabled(origin)) return;
    if (scan.result.grid) eligible = false;
    else if (offline && !selectedDevice) return;
  } catch { return; }
  if (!await Vault.current() || generation !== snapshot || run || !await approvedOrigin(origin)) return;
  const placement = {...source};
  if (eligible) return play(entry.grant, entry.key, false, entry.device, null, placement);
  if (offline || selectedDevice) return play(null, null, false, false, id, placement);
}

async function selectSource(tabId, origin, signal, automatic) {
  if (run || !origin || !await siteEnabled(origin) || run) return;
  const id = isID(signal) ? signal : null;
  if (!automatic && source.tabId === tabId && source.origin === origin &&
      (source.signal === signal || (!signal && source.detected))) return;
  closeMovie();
  source = {id, origin, tabId, detected:!!id, signal};
  if (signal === 'panel-size') {
    statusText('Unsupported VEIL rendition. Select the original video quality and restart at zero. If that fails, request a compatible export. Panel Grid requires the unchanged 1080p file.');
  } else if (signal === 'partial') {
    statusText('The first group is missing. Play from the beginning and keep the video visible.');
  } else if (signal === 'multiple') {
    statusText('Multiple VEIL videos detected. Show just one to restore it.');
  } else if (id) {
    const saved = !!Vault.get(id)?.offline || Vault.get(id)?.origin === origin || !!selectedDevice;
    statusText(!Vault.unlocked() ? 'VEIL video detected. Unlock your vault to check access.' :
      saved ? 'VEIL video detected. Checking saved access…' :
      'VEIL video detected. No saved access. Add a key or grant.');
    if (automatic) await resume();
  } else {
    statusText('No VEIL video detected on this tab.');
  }
}

api.runtime.onMessage.addListener((message, sender) => {
  if (sender.id !== api.runtime.id || sender.frameId !== 0 || !sender.tab) return;
  const origin = siteFor(sender.url);
  if (!origin || !idle.check()) return;
  if (message?.type === 'veil-evidence' && sender.tab.active &&
      (isID(message.id) || ['partial','multiple','panel-size'].includes(message.id))) {
    void startup.then(() => selectSource(sender.tab.id, origin, message.id, true));
  }
  if (message?.type === 'veil-frame-progress') {
    const {scanned, width, height, complete, total, event} = message;
    if (![scanned,width,height,complete,total].every(n => Number.isSafeInteger(n) && n >= 0)) return;
    void siteEnabled(origin).then(enabled => {
      if (!enabled || (source.tabId !== sender.tab.id && (!sender.tab.active || run))) return;
      progress = event === 'blocked' ? 'The browser can’t read this video. Native playback is unchanged.' :
        event === 'unsupported' ? 'Unsupported video. Native playback is unchanged.' :
        event === 'received' ? 'Carrier received.' :
        message.missingPrefix === true ? 'Play the video from the beginning.' :
        total ? complete + ' of ' + total + ' groups received.' :
        scanned + ' frames checked locally.';
    });
  }
});
