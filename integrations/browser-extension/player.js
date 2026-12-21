'use strict';
if (window.top !== window) throw Error('Private UI is top-level only.');
const $ = id => document.getElementById(id);
const statusText = text => { $('status').textContent = text; };
const video = $('movie');
const dynamic = VEIL_SURFACE.standard === true;
const localTest = VEIL_SURFACE.rendered && !dynamic;
const inPlace = dynamic || Object.keys(VEIL_SURFACE.surfaces).length > 0;
let source = {}, run = null, create = false, ready = false, generation = 0;
const incoming = location.hash.slice(1);
history.replaceState(null, '', location.pathname);
$('store').textContent = dynamic ? 'Manual access requires a matching first-party HTTPS link.' : 'Encrypted store · ' + ODRM_STORES[0];

function closeMovie() {
  ++generation;
  run?.abort();
  run = null;
  video.pause();
  video.removeAttribute('src');
  video.load();
  video.hidden = $('stop').hidden = true;
  $('start').disabled = false;
  $('grant').value = $('key').value = '';
}
function fail(message) {
  closeMovie();
  statusText(message);
}
function row(parent, title, buttons) {
  const line = document.createElement('div');
  line.className = 'row';
  const name = document.createElement('span');
  name.textContent = title;
  line.append(name);
  const actions = document.createElement('div');
  for (const [title, action] of buttons) {
    const button = document.createElement('button');
    button.textContent = title;
    button.onclick = action;
    actions.append(button);
  }
  line.append(actions);
  $(parent).append(line);
}
function paintVault() {
  const open = Vault.unlocked();
  $('vault-form').hidden = open;
  $('confirm-label').hidden = !create;
  $('confirm').required = create;
  $('unlock').textContent = create ? 'Create vault' : 'Unlock vault';
  $('lock').hidden = $('remember').disabled = !open;
  $('remember').checked = false;
  $('vault-note').textContent = open ?
    'Unlocked here until locked or closed. Saved items · ' + Vault.ids().length :
    'Only encrypted entries are saved in this browser profile. Keep a separate backup. Lost passphrases cannot be recovered.';
  if (localTest) $('vault-note').textContent = open ?
    'Unlocked in this tab. Lock it or close it to end playback. Use Forget device to remove a saved grant.' :
    'Use a local passphrase to protect access in this browser profile. A lost passphrase cannot be recovered.';
  $('saved').replaceChildren();
  for (const id of Vault.ids()) {
    const entry = Vault.get(id);
    row('saved', id + (entry.device ? ' · Online · ' : ' · ') + (entry.offline ? 'Viewing key' : entry.origin || 'Manual'), [
      [inPlace ? 'Use on site' : 'Play', () => {
        if (!inPlace) return select({id,origin:entry.origin,manual:true}, false);
        if (!source.detected || (!entry.offline && source.origin !== entry.origin) || id !== source.id)
          return statusText('Open the matching video on its website.');
        return resume(true);
      }],
      ['Forget', async () => {
        if (!confirm('Forget the saved entry for ' + id + '?')) return;
        closeMovie();
        try {
          await Vault.change(id, null);
          paintVault();
          statusText('Saved entry forgotten.');
        } catch { lock('Could not update the vault. Unlock again to check the saved items.'); }
      }],
    ]);
  }
}
function lock(text) {
  Vault.lock();
  closeMovie();
  $('vault-form').reset();
  paintVault();
  statusText(text);
}
let siteRevision = 0;
async function paintSites() {
  if (dynamic) {
    const revision = ++siteRevision;
    const [{detectionPaused}, granted] = await Promise.all([
      api.storage.local.get('detectionPaused'), hasWebsiteAccess().catch(() => false)
    ]);
    if (revision !== siteRevision) return;
    $('website-access').hidden = granted;
    if (granted) $('website-action').textContent = '';
    $('enable').textContent = granted ? 'Resume detection on all websites' : 'Resume detection on allowed websites';
    $('disable').textContent = granted ? 'Pause detection on all websites' : 'Pause detection on allowed websites';
    $('enable').hidden = !detectionPaused;
    $('disable').hidden = !!detectionPaused;
    $('enabled').closest('details').hidden = true;
    return;
  }
  const list = await sites();
  $('enable').hidden = !source.origin || !!list[source.origin] || !await approvedOrigin(source.origin);
  $('disable').hidden = !source.origin || !list[source.origin];
  $('enabled').replaceChildren();
  for (const origin of Object.keys(list)) {
    row('enabled', origin, [['Disable', () => toggle(origin, false)]]);
  }
  if (!Object.keys(list).length) $('enabled').textContent = 'None';
}
if (dynamic) {
  // Call request in the click handler itself. A permission request is
  // separate from unlocking a vault, saving a key or trusting an issuer.
  $('allow-websites').onclick = async () => {
    const button = $('allow-websites');
    button.disabled = true;
    try {
      const granted = await api.permissions.request({origins:websiteOrigins});
      if (!granted || !await hasWebsiteAccess()) {
        $('website-action').textContent = 'Access was not granted. You can try again or use the browser’s extension settings.';
      } else {
        const {detectionPaused} = await api.storage.local.get('detectionPaused');
        statusText(detectionPaused ? 'Website access granted. Detection is still paused. Resume it here and reload open video pages.' :
          'Website access granted. Reload open video pages and play from the beginning.');
      }
    } catch {
      $('website-action').textContent = 'Open the browser’s extension settings, allow access to all websites, then reload the video page.';
    } finally {
      button.disabled = false;
      await paintSites();
    }
  };
  for (const event of [api.permissions.onAdded, api.permissions.onRemoved]) {
    event.addListener(change => { if (change.origins?.length) void paintSites(); });
  }
  window.addEventListener('focus', () => { void paintSites(); });
}
async function toggle(origin, enable) {
  try {
    if (dynamic) {
      await api.storage.local.set({detectionPaused:!enable});
      statusText(!enable ? 'Detection is paused on all websites.' : await hasWebsiteAccess() ?
        'Detection is on for all websites.' : 'Detection is on where your browser allows access.');
    } else {
      await setSite(origin, enable, source.tabId);
      statusText(enable ? 'Automatic detection enabled for ' + origin : 'Disabled detection for ' + origin);
    }
  } catch { statusText('Check this extension’s website access in your browser.'); }
  await paintSites();
}
$('enable').onclick = () => toggle(source.origin, true);
$('disable').onclick = () => toggle(source.origin, false);
$('stop').onclick = () => fail('Movie closed.');
$('lock').onclick = () => lock('Vault locked.');
window.addEventListener('pagehide', () => lock('Vault locked.'));
api.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local') return;
  if (changes.enabled || changes.detectionPaused) void paintSites();
  if (dynamic && (changes.detectionPaused?.newValue || changes.siteAccessEpoch)) {
    closeMovie();
    source = {};
    $('source').textContent = '';
    $('object').textContent = '';
    $('visible-progress')?.remove();
    statusText(changes.detectionPaused?.newValue ? 'Detection is paused on all websites.' :
      'Website access changed. Reopen the video to check access.');
  }
  // A second tab may have forgotten an item. Invalidate stale copies.
  if (changes.vault) void navigator.locks.request('veil-vault', async () => {
    create = !await Vault.exists();
    if (Vault.unlocked() && !await Vault.current()) lock('Vault changed in another tab. Unlock again.');
    else if (!Vault.unlocked()) paintVault();
  });
});

async function play(grant, key, remember, device = false, detectedId = null, placement = null) {
  if (run) return;
  const {signal} = run = new AbortController();
  $('start').disabled = true;
  $('stop').hidden = false;
  $('key').value = $('grant').value = '';
  try {
    if (inPlace) {
      // A pasted key/link may authorize only the selected, verified site slot.
      // Never render from a title hint or fall back to playback in the vault.
      placement = placement || {...source};
      const {origin,tabId,id,detected} = placement;
      const config = await mediaConfig(VEIL_SURFACE,origin);
      if (!detected || !config?.surfaces[origin] || !await siteEnabled(origin) ||
          !await Vault.current()) return fail('Unlock the vault and open a supported video with website access.');
      // All-sites discovery may identify a Grid video even for an older
      // library-only invitation. Resolve the permitted path before issuance.
      const pairedOnly = dynamic && config.issuerOnly && !Vault.get(id)?.offline &&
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
    }
    let expectedStore = dynamic ? placement?.origin : ODRM_STORES[0];
    if (detectedId) {
      statusText('VEIL video recognized. Checking shared access…');
      const access = await DeviceAccess.resolve(detectedId, signal, placement?.pair, placement?.origin);
      if (dynamic) expectedStore = access.store;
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
    } else if (!key) key = Vault.get(link.id)?.key;
    if (!key) return fail('Enter the viewing key or unlock the vault.');
    const reportError = () => {
      if (!signal.aborted) fail('Playback stopped. Check your grant and the encrypted file.');
    };
    // Save a device reference for online playback. Never put a session key in the vault.
    const entry = remember ? {grant, ...(device ? {device} : {key}), origin:source.origin || null} : null;
    if (placement) {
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
        paintVault();
      } catch { if (!signal.aborted) statusText('Could not save access. Unlock again and retry.'); }
      return;
    }
    const opening = ByteWatch.start(link, key, video, signal, reportError, text => {
      if (!signal.aborted) statusText(text + '…');
    });
    key = grant = '';
    const output = await opening;
    if (signal.aborted) return;
    let note = '';
    if (entry) {
      try {
        await Vault.change(link.id, entry);
        paintVault();
        note = ' Saved in this vault.';
      } catch { note = ' Save failed. Unlock again before retrying.'; }
    }
    if (signal.aborted) return;
    video.addEventListener('loadeddata', () => {
      statusText((output.streaming ? 'Authenticated playback ready.' : 'Verified movie ready.') + note);
    }, {signal, once:true});
    video.addEventListener('error', reportError, {signal});
    video.src = output.src;
    video.hidden = false;
    video.load();
  } catch (err) {
    if (signal.aborted) return;
    const safe = /^(Invalid watch link|This viewing key|Authentication failed|The link and encrypted object|The encrypted object|This original needs|Storage did not|Storage could not|This encrypted object|Access expired|This browser needs|The recovered track|Use HTTPS|An encrypted range|Oversized encrypted range)\b/;
    fail(err instanceof DeviceAccess.AccessError || safe.test(err.message) ||
      (VEIL_SURFACE.rendered && err instanceof GridReadError) ? err.message :
      placement ? 'This page could not present the private movie in place.' : 'Could not open this movie.');
  }
}
$('devicePlay').onclick = () => {
  if ($('key').value) return statusText('Clear the viewing key to use your device.');
  const device = $('deviceChoice').value;
  if (device) void play($('grant').value.trim(), null, $('remember').checked, device);
};
// Only the trusted issuer's direct-grant enrollment response can publish
// these public IDs. No page message, raw URL, title or site can register one.
const pairings = VEIL_SURFACE.pairings ? {
  // A legacy invite binds to the selected video site. An offline key
  // is independent of the site and can be imported with no open video.
  directSite() {
    return dynamic && source.origin && siteFor(source.origin) === source.origin ?
      source.origin : null;
  },
  async saveKey(item) {
    if (!dynamic || !isID(item.id) || item.type !== 'key') throw Error();
    if (!await Vault.current() && !await unlockVault(false)) throw Error();
    await VeilAccess.importKey(item.id,item.key);
    if (!await Vault.current()) throw Error();
    await Vault.change(item.id,{offline:true,key:item.key});
    paintVault();
    if (source.detected && source.id===item.id) void resume(true);
  },
  valid(origin) {
    return typeof origin === 'string' && origin.length <= 255 &&
      siteFor(origin) === origin && !VEIL_SURFACE.surfaces[origin];
  },
  sites(origins,binding) {
    if (dynamic) return origins.length || binding.frames
      ? [...new Set([...origins,...(binding.frames || [])])] : [binding.store];
    // The issuer's own preview is the sole default if a grant has no
    // separate publications. Never enable additional configured hosts.
    const local = VEIL_SURFACE.store;
    if (localTest) return Object.keys(VEIL_SURFACE.surfaces);
    return !origins.length && VEIL_SURFACE.surfaces[local]?.includes(local) ? [local] : origins;
  },
  patterns(binding, sites = this.sites(binding.origins,binding)) {
    const storage = binding.frames && !binding.origins.length ? [] : [binding.store];
    return [...new Set([binding.issuer, ...storage, ...sites].map(pattern))];
  },
  authorized(binding,origins) {
    return api.permissions.contains({origins:this.patterns(binding, origins)});
  },
  validate(rows,binding,asset) {
    if (!Array.isArray(rows) || (asset !== undefined && !isID(asset))) return false;
    if ((binding.frames && !isID(asset)) || new Set(rows.map(row => row.origin)).size !== binding.origins.length) return false;
    return rows.every(row => Object.keys(row).sort().join() === 'asset,durationMs,item,origin' &&
      binding.origins.includes(row.origin) && isID(row.item) && isID(asset) && row.asset === asset &&
      Number.isSafeInteger(row.durationMs) && row.durationMs > 0);
  },
  permit(origins,binding) {
    if (dynamic) return this.authorized(binding,origins);
    const grants = [...new Set(origins.map(pattern))].filter(m =>
      ![...ODRM_STORES,...ODRM_ISSUERS].some(o=>pattern(o)===m));
    return !grants.length || api.permissions.request({origins:grants});
  },
  async publish(groups,bindings) {
    const directItems = {}, owners = new Map();
    for (const [index,rows] of groups.entries()) {
      if (!Array.isArray(rows)) continue;
      for (const row of rows) {
        if (!row || !this.valid(row.origin) || !isID(row.item) || !isID(row.asset) ||
            !Number.isSafeInteger(row.durationMs) || row.durationMs<1) continue;
        const items = directItems[row.origin] ??= {};
        const prior = items[row.item];
        if (dynamic) {
          const ref = row.origin + '/' + row.item;
          if (owners.has(ref) && owners.get(ref) !== bindings[index].issuer) {
            items[row.item] = null;
            continue;
          }
          owners.set(ref,bindings[index].issuer);
        }
        // Ambiguous or stale declarations never silently win a conflict.
        items[row.item] = prior === null || (prior && (prior.id!==row.asset || prior.ms!==row.durationMs))
          ? null : {id:row.asset, ms:row.durationMs};
      }
    }
    const {directItems:previous={}} = await api.storage.local.get('directItems');
    const updates = {};
    if (JSON.stringify(previous)!==JSON.stringify(directItems)) updates.directItems=directItems;
    if (updates.directItems) await api.storage.local.set(updates);
    if (!dynamic && updates.directItems) {
      for (const origin of Object.keys(previous))
        if (!directItems[origin] && (await sites())[origin]) await setSite(origin,false);
    }
  },
  async enable(origins) {
    if (dynamic) return;
    for (const origin of origins) {
      if (!await api.permissions.contains({origins:[pattern(origin)]})) throw Error();
      if (!await siteEnabled(origin)) await setSite(origin,true,undefined,true);
    }
    await paintSites();
  }
} : null;
$('publicationNotice').hidden = !pairings;
if (dynamic) {
  $('publicationNotice').textContent = 'Pasting stays local. Trust and save sends the one-time code and public device keys to the issuer you confirm. For a matching unlocked grant, VEIL sends the public video ID and device proof to that issuer. Library playback can request encrypted media from the approved store.';
  $('site-note').textContent = 'VEIL checks visible video locally on all websites your browser allows. Keep this tab unlocked and play a VEIL video from the beginning. If asked, select Play in the original player. You can pause detection on every site here.';
  $('devicePlay').disabled = true;
  $('store').textContent = 'For a visible Grid video use the access field below. Offline viewing keys stay encrypted in your vault.';
  $('deviceInvite').placeholder = 'Grant link, invitation, Watch link with key, or ODRK2 viewing key';
  $('deviceJoin').before($('deviceNote'));
}
void DeviceAccess.mount(() => Vault.current(), () => unlockVault(false),pairings);
$('watch').onsubmit = event => {
  event.preventDefault();
  void play($('grant').value.trim(), $('key').value.trim(), $('remember').checked);
};
async function resume(automatic) {
  const entry = Vault.get(source.id);
  const snapshot = generation;
  if (run || !source.id || !Vault.unlocked()) return;
  const paired = localTest || VEIL_SURFACE.pairings && source.origin && (dynamic
    ? (await mediaConfig(VEIL_SURFACE,source.origin))?.issuerOnly
    : !VEIL_SURFACE.surfaces[source.origin]);
  let eligible = !paired && entry && (!automatic || entry.origin === source.origin);
  const offline = dynamic && entry?.offline && !!entry.key;
  if (offline) eligible = false;
  if (!eligible && !(automatic && ($('deviceChoice').value || offline))) return;
  if (automatic) {
    const {tabId,origin,id} = source;
    if (!source.detected || !await siteEnabled(origin)) return;
    try {
      // Recheck after unlock, site revocation, navigation or a source change.
      const [scan] = await api.scripting.executeScript({target:{tabId}, func:readEvidence,
        args:[await mediaConfig(VEIL_SURFACE,origin), origin, false, inPlace]});
      // The legacy private player has no page slot. Only the in-place
      // player can require a verified placement receipt from the observer.
      if ((inPlace ? scan.result?.id : scan.result) !== id || !await siteEnabled(origin)) return;
      if (inPlace && scan.result.grid) eligible = false;
      else if (offline && !$('deviceChoice').value) return;
    } catch { return; }
  }
  if (!await Vault.current() || generation !== snapshot || run) return;
  const placement = automatic && inPlace ? {...source} : null;
  if (placement && !await approvedOrigin(source.origin)) return;
  if (eligible) return play(entry.grant, entry.key, false, entry.device, null, placement);
  if (automatic && (offline || $('deviceChoice').value)) return play(null, null, false, false, source.id, placement);
}
$('vault-form').onsubmit = async event => {
  event.preventDefault();
  await unlockVault(true);
};
async function unlockVault(resumeAfter) {
  const password = $('pass').value;
  const mismatch = create && password !== $('confirm').value;
  $('vault-form').reset();
  if (mismatch) return statusText('The passphrases did not match.');
  $('unlock').disabled = true;
  try {
    await Vault.unlock(password, create);
    create = false;
    paintVault();
    statusText('Vault unlocked.');
    if (resumeAfter && source.detected) await resume(true);
    return true;
  } catch {
    create = !await Vault.exists();
    lock('Could not unlock the vault. Check the passphrase and vault data.');
  } finally { $('unlock').disabled = false; }
}
async function select(input, automatic) {
  const id = isID(input.id) ? input.id : null;
  const origin = siteFor(input.origin);
  const detected = !!id && input.signal === id && !!origin;
  const partial = dynamic && !!origin && input.signal === 'partial' && !id;
  if (automatic && (run || (!detected && !partial) || $('grant').value || $('key').value ||
      $('deviceInvite').value || $('pass').value || $('confirm').value)) return;
  if (run && detected && id === source.id && origin === source.origin) return;
  closeMovie();
  source = {id,origin,tabId:input.tabId,detected};
  $('source').textContent = origin || (localTest ? 'Local frame test' : 'Manual playback');
  $('object').textContent = id || (partial ? 'VEIL video detected. The first group is missing.' :
    input.signal === 'multiple' ?
    'Multiple VEIL videos detected. Show just one to restore it.' :
    'No VEIL signal available. Ordinary playback stays unchanged.');
  if (partial) {
    statusText('Play from the beginning so VEIL can identify this video. Keep the player visible.');
  } else if (localTest) {
    statusText(detected ? (Vault.unlocked() ?
      'VEIL video detected. Checking for a matching grant…' :
      'VEIL video detected. Unlock the vault or accept a grant to view it.') :
      (create ? 'Choose a passphrase and accept one private grant below.' :
       'Unlock the vault, then play the local test video from the beginning.'));
  } else if (detected) {
    const saved = !!Vault.get(id)?.offline || Vault.get(id)?.origin === origin;
    statusText(!Vault.unlocked() ? 'VEIL video detected. Unlock your vault or enter a Watch link.' :
      saved ? 'VEIL video detected. Checking your saved access.' :
      'VEIL video detected. No saved access for this site. Add a Watch link and key or enrolled device.');
  } else {
    statusText(id && !input.manual ?
      'Unverified page hint. Check the ID, then select Play in your saved items or enter a Watch link.' :
      'Ready for a Watch link.');
  }
  await paintSites();
  if (detected) await resume(true);
  else if (input.manual) await resume(false);
}
api.runtime.onMessage.addListener((message, sender, reply) => {
  if (!ready || sender.id !== api.runtime.id) return;
  if (message?.type==='veil-frame-progress' && sender.frameId===0 && sender.tab) {
    const origin=siteFor(sender.url);
    const {scanned,width,height,complete,total,groups,event}=message;
    if (!origin || !Array.isArray(groups) || groups.length>4 ||
        ![scanned,width,height,complete,total].every(n=>Number.isSafeInteger(n)&&n>=0) ||
        !groups.every(p=>Array.isArray(p)&&p.length===2&&p.every(x=>Number.isSafeInteger(x)&&x>=0)))return;
    void siteEnabled(origin).then(enabled=>{
      if(!enabled || (source.tabId && source.tabId!==sender.tab.id && !sender.tab.active))return;
      let node=$('visible-progress');
      if(!node){
        node=document.createElement('p');
        node.id='visible-progress';
        $('status').after(node);
      }
      const size=width && height ? width+' × '+height+' · ' : '';
      const where=origin+' · '+size+scanned+' frames sampled. ';
      node.textContent=where+(event==='blocked'?'The browser refused canvas access to this media.':
        event==='unsupported'?'The browser could not read this presentation.':
        event==='received'?'Received the carrier. Check verification below.':
        message.missingPrefix===true?'The first VEIL group was missed.':
        total || groups.length ? complete+' of '+(total||'?')+' groups complete. '+
          groups.map(([n,count])=>'Group '+(n+1)+' · '+count+'/24').join(', ') :
        'Waiting for intact VEIL packets.');
    });
    return;
  }
  if (message?.type === 'veil-open' && sender.url === api.runtime.getURL('popup.html')) {
    reply(true);
    void api.tabs.getCurrent().then(tab => api.tabs.update(tab.id, {active:true}));
    void select(message, false);
  }
  if (message?.type === 'veil-evidence' && sender.frameId === 0 && sender.tab?.active &&
      (isID(message.id) || (dynamic && message.id==='partial'))) {
    const origin = siteFor(sender.url);
    if (!origin) return;
    void siteEnabled(origin).then(enabled => {
      if (enabled) return select({origin, id:message.id, signal:message.id, tabId:sender.tab.id}, true);
    });
  }
});
(async () => {
  let restored = true;
  try { await restoreSites(); } catch { restored = false; }
  create = !await Vault.exists();
  paintVault();
  let selection = {};
  try { selection = JSON.parse(decodeURIComponent(incoming)) ?? {}; } catch {}
  await select({...selection,manual:false}, false);
  if (!restored) $('site-note').textContent = 'Could not restore website access. Check the browser’s extension settings.';
  if (inPlace) {
    $('store').textContent += ' · Large movies require an indexed H.264 MP4 with browser-supported audio.';
    $('start').textContent = 'Open in original video position';
    if (localTest) {
      $('watch').closest('section').hidden = true;
      document.title='VEIL · Local frame test';
      document.querySelector('h1 span').textContent='Local frame test';
      document.querySelector('.columns').append($('devicePanel'));
      $('devicePanel').querySelector('h2').textContent='Save a grant';
      $('publicationNotice').textContent = 'Pasting a grant sends its one-way digest to the issuer. Accepting enables only the local test sites shown below. VEIL reads visible frames there. While unlocked, a matching video ID and device proof go to the issuer. The page never receives keys or restored video.';
    }
    if (restored && !dynamic) $('site-note').textContent = 'Enable only trusted sites. While unlocked, VEIL can send a detected video ID, device ID and proof to your issuer and request encrypted data from your store. This can reveal which videos you open. Disable a site to stop automatic checks. Keep this tab open and press Play at the original video if asked.';
  } else if (location.protocol === 'moz-extension:') {
    $('store').textContent += ' · Firefox verifies the full track first. Maximum 64 MiB.';
  }
  if (localTest && restored) $('site-note').textContent = 'Keep the vault tab open and unlocked. Play the carrier from the beginning and keep it visible during verification. Select Play in the video if your browser asks. This test uses only the approved local pages.';
  ready = true;
})().catch(() => statusText('Could not read the local vault or site settings.'));
