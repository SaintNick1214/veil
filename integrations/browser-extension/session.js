'use strict';
// Volatile background owner for both browsers. No decrypted credentials in
// storage.session, a URL, a page message, a badge or a service worker cache.
let create = false, devices = [], selectedDevice = '', unlocking = false, importing = false;
const idle = idleLock(() => lock('Vault locked after inactivity.'), showDeadline);
Vault.guard(idle.check);
function showDeadline(seconds) {
  const time = Math.floor(seconds / 60) + 'm ' + String(seconds % 60).padStart(2, '0') + 's';
  void api.action.setTitle({title:'VEIL unlocked · Auto-lock in ' + time + ' if idle'});
}
function lock(message = 'Vault locked.') {
  idle.stop();
  Vault.lock();
  if (VEIL_SURFACE.localAdmin) {
    lockLocalTabs();
    lockImports();
  }
  devices = [];
  selectedDevice = '';
  fail(message);
  void api.action.setTitle({title:'Open VEIL vault'});
}

// Only a validated issuer response can populate direct library mappings.
const pairings = {
  selected:() => selectedDevice,
  valid(origin) {
    return typeof origin === 'string' && origin.length <= 255 &&
      siteFor(origin) === origin && !VEIL_SURFACE.surfaces[origin];
  },
  sites(origins,binding) {
    return origins.length || binding.frames
      ? [...new Set([...origins,...(binding.frames || [])])] : [binding.store];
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
  async publish(groups,bindings) {
    const directItems = {}, owners = new Map();
    for (const [index,rows] of groups.entries()) {
      if (!Array.isArray(rows)) continue;
      for (const row of rows) {
        if (!row || !this.valid(row.origin) || !isID(row.item) || !isID(row.asset) ||
            !Number.isSafeInteger(row.durationMs) || row.durationMs<1) continue;
        const items = directItems[row.origin] ??= {};
        const prior = items[row.item];
        const ref = row.origin + '/' + row.item;
        if (owners.has(ref) && owners.get(ref) !== bindings[index].issuer) {
          items[row.item] = null;
          continue;
        }
        owners.set(ref,bindings[index].issuer);
        // Ambiguous or stale declarations never silently win a conflict.
        items[row.item] = prior === null || (prior && (prior.id!==row.asset || prior.ms!==row.durationMs))
          ? null : {id:row.asset, ms:row.durationMs};
      }
    }
    const {directItems:previous={}} = await api.storage.local.get('directItems');
    const updates = {};
    if (JSON.stringify(previous)!==JSON.stringify(directItems)) updates.directItems=directItems;
    if (updates.directItems) await api.storage.local.set(updates);
  },
};
const grants = DeviceAccess.extension(() => Vault.current(), pairings);
async function refreshDevices(selected) {
  const records = await grants.list();
  await pairings.publish(records.map(r => r.jellyfin || []), records.map(r => r.binding));
  if (!await Vault.current()) return;
  devices = records.map(({jellyfin, ...item}) => ({
    ...item, ref:devices.find(d => d.id === item.id)?.ref || crypto.randomUUID(),
  }));
  selectedDevice = devices.find(d => d.id === selected)?.id || devices[0]?.id || '';
}

const startup = (async () => {
  const {autoLockMinutes} = await api.storage.local.get('autoLockMinutes');
  idle.configure(autoLockMinutes);
  create = !await Vault.exists();
  await api.action.setTitle({title:'Open VEIL vault'});
})();
api.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local') return;
  if (changes.autoLockMinutes) idle.configure(changes.autoLockMinutes.newValue);
  if (changes.detectionPaused || changes.siteAccessEpoch) {
    source = {};
    fail(changes.detectionPaused?.newValue ? 'Detection is paused on all websites.' :
      changes.siteAccessEpoch ? 'Website access changed. Reload the video page.' :
      'Detection resumed. Play from the beginning.');
  }
  if (changes.vault) void navigator.locks.request('veil-vault', async () => {
    create = !await Vault.exists();
    if (Vault.unlocked() && !await Vault.current()) lock('Vault changed. Unlock again.');
  });
});

function snapshot() {
  const open = Vault.unlocked();
  const rows = [];
  if (open) {
    for (const id of Vault.ids()) {
      const item = Vault.get(id);
      rows.push({kind:'key', ref:id, offline:!!item.offline, origin:siteFor(item.origin),
        ...(VEIL_SURFACE.localAdmin && item.generated ? {generated:true} : {})});
    }
    for (const {ref,issuer,binding,asset,reference,id} of devices)
      rows.push({kind:'grant', ref, issuer, binding, asset, reference, selected:id === selectedDevice});
  }
  const marks = {};
  if (proof?.digest) {
    for (const key of ['begin','placed','received','verified']) {
      const stamp = performance.getEntriesByName('veil-grid-' + key).at(-1);
      if (stamp) marks[key] = performance.timeOrigin + stamp.startTime;
    }
  }
  return {
    mode:open ? 'open' : create ? 'create' : 'locked', minutes:idle.minutes(), rows,
    playback:{status, progress, active:!!run, origin:source.origin, tabId:source.tabId,
      id:source.id, proof:open ? proof : null, marks},
  };
}

async function unlock({password, creating}) {
  if (unlocking || Vault.unlocked()) throw Error();
  unlocking = true;
  try {
    await Vault.unlock(password, creating);
    password = '';
    create = false;
    idle.begin();
    showDeadline(idle.minutes()*60);
    await refreshDevices();
    if (!await Vault.current()) throw Error();
    const matches = selectedDevice || Vault.get(source.id);
    statusText(source.detected ? matches ? 'VEIL video detected. Checking saved access…' :
      'VEIL video detected. Add a matching key or grant.' : 'Ready for a VEIL video.');
    if (source.detected) void resume();
  } catch {
    create = !await Vault.exists();
    lock();
    throw Error();
  } finally { unlocking = false; }
}

async function saveAccess({text, site, review, replace}, approval) {
  if (importing) throw Error();
  importing = true;
  try {
    const item = VeilAccess.parse(text);
    if (item.type === 'key') {
      if (review?.id !== item.id || !isID(item.id)) throw Error();
      const previous = Vault.get(item.id);
      if (previous && previous.key !== item.key && !replace)
        throw new DeviceAccess.AccessError('Confirm replacement of the saved access for this video.');
      await VeilAccess.importKey(item.id,item.key);
      if (!await Vault.current() || (approval && !await approval.current()) ||
          previous !== Vault.get(item.id)) throw Error();
      if (!previous?.offline || previous.key !== item.key)
        await Vault.change(item.id,{offline:true,key:item.key});
    } else {
      // Bind legacy invitations to the user's explicit, reviewed HTTPS tab.
      if (review?.binding?.legacy && (!site || site !== (approval?.site ?? source.origin)))
        throw new DeviceAccess.AccessError('Reopen VEIL on the intended video page to confirm this site.');
      const device = await grants.accept(text, site, review?.binding, approval?.current);
      await refreshDevices(device);
    }
    if (!approval && source.detected && (!review.id || review.id === source.id)) void resume();
  } finally { importing = false; }
}

async function handle(message) {
  await startup;
  const {action, ref} = message;
  if (action === 'lock') return lock();
  if (action === 'state') return;
  if (action === 'inspect') {
    const {tabId,origin,signal} = message;
    if (Number.isInteger(tabId) && siteFor(origin) === origin && origin &&
        (signal == null || isID(signal) || ['multiple','partial','panel-size'].includes(signal)))
      await selectSource(tabId, origin, signal, false);
    return;
  }
  if (action === 'unlock') return unlock(message);
  if (!await Vault.current()) throw Error();
  idle.activity();
  if (action === 'stop') return fail('Private playback stopped.');
  if (action === 'save') return saveAccess(message);
  if (action === 'manual') {
    if (run) throw new DeviceAccess.AccessError('Stop private playback before opening a Watch link.');
    if (!source.detected || source.tabId !== message.tabId || source.origin !== message.origin)
      throw new DeviceAccess.AccessError('Play the matching preview for a few seconds, then reopen VEIL on that page.');
    const saved = Vault.get(source.id);
    if (message.remember && saved && (saved.offline || saved.origin !== source.origin || saved.device))
      throw new DeviceAccess.AccessError('You already have different access for this video. Uncheck Save to keep it.');
    // A renewal can only reuse a site-bound key on the original site.
    const key = message.key || (saved?.offline || saved?.origin === source.origin ? saved?.key : '');
    if (!key) throw new DeviceAccess.AccessError('Enter the viewing key. Only a link saved for this site can be renewed here.');
    void play(message.link, key, message.remember === true);
    return;
  }
  const device = devices.find(d => d.ref === ref);
  if (action === 'choose' && device) {
    selectedDevice = device.id;
    return;
  }
  if (action === 'retry' && source.detected && !run) {
    void resume();
    return;
  }
  if (action === 'forget') {
    fail('Private playback stopped.');
    if (device) {
      await grants.forget(device.id);
      return refreshDevices(selectedDevice);
    }
    if (Vault.get(ref)) return Vault.change(ref, null);
  }
  throw Error();
}

// Only the packaged, top-level popup has a control port. Never answer a
// runtime broadcast or an in-page player with an unlock or vault snapshot.
api.runtime.onConnect.addListener(port => {
  if (port.name !== 'veil-vault') return;
  const sender = port.sender;
  if (sender?.id !== api.runtime.id || sender.tab || sender.url !== api.runtime.getURL('popup.html') ||
      (sender.frameId ?? 0) !== 0) return port.disconnect();
  let closed = false;
  port.onDisconnect.addListener(() => { closed = true; });
  port.onMessage.addListener(async message => {
    if (message?.action === 'activity') return idle.activity();
    const id = message?.id;
    if (!Number.isSafeInteger(id)) return;
    let error, revealed;
    try {
      if (VEIL_SURFACE.localAdmin && message.action === 'reveal') {
        await startup;
        revealed = await Vault.reveal(message.ref, message.password);
      } else await handle(message);
    } catch (reason) {
      error = message.action === 'reveal' ? 'Couldn’t reveal this key. Check your vault password and try again.' :
        reason instanceof DeviceAccess.AccessError || reason instanceof VeilAccess.InvalidAccess ?
        reason.message : message.action === 'unlock' ? 'Check your vault password and try again.' :
          'Could not complete this action. Check your vault and try again.';
    }
    if (closed) return;
    const model = snapshot();
    // Never put secrets in a model or broadcast. Only this authenticated
    // popup receives its own successful, one-time confirmation response.
    if (revealed && (model.mode !== 'open' || Vault.get(message.ref)?.key !== revealed)) revealed = null;
    try { port.postMessage({id, error, model, ...(revealed ? {revealed} : {})}); }
    catch { /* Popup dismissed. */ }
  });
});
