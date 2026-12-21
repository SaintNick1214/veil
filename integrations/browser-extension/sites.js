'use strict';
const api = globalThis.browser ?? chrome;
const detectionFiles = ['media-origin.js','detect.js',
  ...(VEIL_SURFACE.rendered ? ['grid-rows.js','grid-frames.js'] : []),
  'placement.js','observe.js'];
const isID = value => typeof value === 'string' && /^[a-f0-9]{32}$/.test(value);
function siteFor(href) {
  try {
    const url = new URL(href);
    if (VEIL_SURFACE.rendered && !VEIL_SURFACE.standard && !VEIL_SURFACE.surfaces[url.origin]?.includes(url.origin)) return null;
    // Hosted YouTube is outside the marker contract. Never inspect its player.
    if (!/^https?:$/.test(url.protocol) || url.username || url.password ||
        /(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com|googlevideo\.com|plex\.tv)\.?$/i.test(url.hostname)) return null;
    if (VEIL_SURFACE.standard && (url.protocol !== 'https:' || url.hostname.endsWith('.'))) return null;
    if (Object.keys(VEIL_SURFACE.surfaces).length && !VEIL_SURFACE.surfaces[url.origin]) {
      if (!VEIL_SURFACE.pairings || url.hostname.endsWith('.') || ODRM_ISSUERS.includes(url.origin) ||
          ODRM_STORES.includes(url.origin) || (url.protocol !== 'https:' && url.hostname !== '127.0.0.1')) return null;
    }
    return url.origin;
  } catch { return null; }
}
function pattern(origin) {
  const url = new URL(origin);
  return url.protocol + '//' + url.hostname + '/*';
}
async function sites() {
  return (await api.storage.local.get('enabled')).enabled ?? {};
}
async function setSite(origin, enabled, tabId, granted = false, frames = false) {
  if (!origin || siteFor(origin) !== origin) throw Error();
  const match = pattern(origin);
  // Request only on a user click, before any asynchronous work.
  if (enabled && !granted && !await api.permissions.request({origins: [match]})) throw Error();
  await navigator.locks.request('veil-sites', async () => {
    if (enabled && !await approvedOrigin(origin)) throw Error();
    const list = await sites();
    const old = list[origin];
    if (old) {
      delete list[origin];
      await api.storage.local.set({enabled: list});
      const registered = await api.scripting.getRegisteredContentScripts({ids:[old]});
      if (registered.length) await api.scripting.unregisterContentScripts({ids:[old]});
    }
    if (!enabled) {
      if (!VEIL_SURFACE.standard && match !== pattern(ODRM_STORES[0]) && !ODRM_ISSUERS.some(issuer => match === pattern(issuer)) && !Object.keys(list).some(o => pattern(o) === match)) {
        await api.permissions.remove({origins: [match]});
      }
      return;
    }
    const id = (VEIL_SURFACE.standard && frames ? 'veil-frames-' : 'veil-') + crypto.randomUUID();
    const js = detectionFiles;
    await api.scripting.registerContentScripts([{id, js, matches: [match], runAt: 'document_idle'}]);
    list[origin] = id;
    await api.storage.local.set({enabled:list});
    if (Number.isInteger(tabId)) {
      // If the source tab navigated, the script independently checks its origin.
      await api.scripting.executeScript({target:{tabId}, files:js}).catch(() => {});
    }
  });
}

// Unpacked extension reloads and temporary reinstalls can drop dynamic
// registrations. Restore only sites that still have browser permission.
async function restoreSites() {
  await navigator.locks.request('veil-sites', async () => {
    const list = await sites();
    const scripts = await api.scripting.getRegisteredContentScripts();
    const live = new Set(scripts.map(s => s.id));
    let changed = false;
    for (const [origin, id] of Object.entries(list)) {
      if (siteFor(origin) !== origin || !await approvedOrigin(origin) || !await api.permissions.contains({origins:[pattern(origin)]})) {
        delete list[origin];
        changed = true;
      } else if (live.has(id)) {
        if (scripts.find(s => s.id === id).js.join() !== detectionFiles.join()) {
          await api.scripting.updateContentScripts([{id, js:detectionFiles}]);
        }
      } else {
        await api.scripting.registerContentScripts([{
          id, js:detectionFiles, matches:[pattern(origin)], runAt:'document_idle'
        }]);
      }
    }
    if (changed) await api.storage.local.set({enabled:list});
    const stale = [...live].filter(id => !Object.values(list).includes(id));
    if (stale.length) await api.scripting.unregisterContentScripts({ids:stale});
  });
}

async function approvedOrigin(origin) {
  if (VEIL_SURFACE.standard) return siteFor(origin) === origin && !!origin;
  if (!VEIL_SURFACE.pairings || VEIL_SURFACE.surfaces[origin]) return true;
  const {directItems} = await api.storage.local.get('directItems');
  return !!directItems?.[origin];
}
