'use strict';
// One short-lived invitation per private review tab. The tab gets public
// scope only. No credentials in tab URLs, pending storage, replies to websites or badges.
const importTabs = new Map();
const reviewURL = api.runtime.getURL('local-import.html');
const menuId = 'veil-add-selection';
const menus = api.contextMenus;
const expiredReview = 'Review closed. Return to the source and open the invitation or select the key again.';

// Bind receipts to an issuer and its one-time token, including the v1/v2
// representations of the same grant. Only an approved enrollment stores a
// receipt alongside that device’s existing private IndexedDB record.
pairings.receipt = (issuer, token) => {
  const input = new TextEncoder().encode(JSON.stringify(['VEIL grant receipt v1', issuer, token]));
  try { return Array.from(veilHashes.sha256(input), b => b.toString(16).padStart(2,'0')).join(''); }
  finally { input.fill(0); }
};
function parseImport(text, site, selection) {
  if (typeof text !== 'string' || text.length > 11000) throw Error();
  if (selection) {
    text = text.trim();
    if (text.length !== 82 || !text.startsWith('ODRK2.')) throw Error();
    const item = VeilAccess.parse(text);
    if (item.type !== 'key' || item.key !== text) throw Error();
    return {text, review:{id:item.id}};
  }
  const match = /^veil:\/\/grant\/v[12]#[^!\s?#]+!([A-Za-z0-9_-]{43})$/.exec(text);
  if (!match || VeilAccess.parse(text).text !== text) throw Error();
  const token = match[1];
  const binary = atob(token.replaceAll('-', '+').replaceAll('_', '/'));
  if (binary.length !== 32 || btoa(binary).replaceAll('+','-').replaceAll('/','_').slice(0,-1) !== token)
    throw Error();
  const review = DeviceAccess.preview(text, site);
  return {text, review, receipt:pairings.receipt(review.binding.issuer, token)};
}
function finishImport(entry, result) {
  if (importTabs.get(entry.id) !== entry) return;
  clearTimeout(entry.timer);
  importTabs.delete(entry.id);
  entry.text = '';
  try { entry.port?.postMessage(result); } catch {}
}
function lockImports() {
  for (const entry of importTabs.values()) {
    // A failed unlock of a previously locked vault may be retried.
    if (entry.session !== undefined) finishImport(entry, {error:expiredReview});
  }
}
async function sourceCurrent(entry) {
  try {
    const tab = await api.tabs.get(entry.sourceId);
    return siteFor(tab.url) === entry.site && await siteEnabled(entry.site);
  } catch { return false; }
}
async function routeImport(tab, url, text, selection) {
  const site = siteFor(url);
  if (!tab?.active || !Number.isInteger(tab.id) || !site || siteFor(tab.url) !== site) return;
  const entry = {site, sourceId:tab.id, expires:Date.now()+120000};
  if (selection) {
    // Confirm that the browser actually injected our isolated listener
    // here. Restricted pages and form controls must not start imports.
    const [probe] = await api.scripting.executeScript({target:{tabId:tab.id}, func:() =>
      globalThis.veilCanImportSelection?.() === true && window.top === window && !document.hidden
    });
    if (probe?.result !== true) return;
  }
  if (!await sourceCurrent(entry)) {
    entry.error = 'Check website access and resume VEIL detection. Then reopen the link or select the key again.';
  } else {
    try {
      Object.assign(entry, parseImport(text, site, selection));
    } catch {
      entry.error = selection ?
        'Select exactly one complete ODRK2 viewing key in ordinary page text and try again.' :
        text?.startsWith('veil://grant/v1#') && !site.startsWith('https://') ?
          'A legacy invitation needs its intended HTTPS playback page. Ask the owner for a current grant.' :
          'This invitation is incomplete or invalid. Ask the owner for a fresh VEIL link.';
    }
  }
  // Reserve the tab ID before navigation so no other extension surface can
  // claim the review, including a second tab at the same URL.
  const target = await api.tabs.create({url:'about:blank', active:false, windowId:tab.windowId});
  entry.id = target.id;
  if (importTabs.size >= 8) finishImport(importTabs.values().next().value, {error:expiredReview});
  importTabs.set(entry.id, entry);
  entry.timer = setTimeout(() => finishImport(entry, {error:expiredReview}), 120000);
  try { await api.tabs.update(entry.id, {url:reviewURL, active:true}); }
  catch {
    finishImport(entry, {error:expiredReview});
    await api.tabs.remove(entry.id).catch(() => {});
  }
}
api.runtime.onMessage.addListener((message, sender) => {
  if (message?.type !== 'veil-invitation' || sender.id !== api.runtime.id ||
      sender.frameId !== 0 || !sender.tab) return;
  void routeImport(sender.tab, sender.url, message.text, false).catch(() => {});
});
api.runtime.onInstalled.addListener(() => {
  menus.create({id:menuId, title:'Add to VEIL', contexts:['selection'], documentUrlPatterns:websiteOrigins});
});
menus.onClicked.addListener((info, tab) => {
  if (info.menuItemId !== menuId || info.editable || info.frameId > 0 ||
      typeof info.selectionText !== 'string') return;
  void routeImport(tab, info.pageUrl, info.selectionText, true).catch(() => {});
});
api.tabs.onRemoved.addListener(id => {
  for (const entry of importTabs.values())
    if (entry.id === id || entry.sourceId === id) finishImport(entry, {error:expiredReview});
});
function previewState(entry) {
  const {site, review, receipt} = entry;
  const prior = review.id && Vault.get(review.id);
  const existing = review.id ? prior?.offline && prior.key === entry.text :
    devices.some(device => device.receipt === receipt);
  return {site, review, existing:!!existing, conflict:!!prior && !existing};
}
api.runtime.onConnect.addListener(port => {
  if (port.name !== 'veil-import') return;
  const from = port.sender;
  const entry = importTabs.get(from?.tab?.id);
  if (!entry || entry.port || from?.id !== api.runtime.id || from.url !== reviewURL ||
      from.frameId !== 0) return port.disconnect();
  entry.port = port;
  const active = () => importTabs.get(entry.id) === entry && Date.now() < entry.expires;
  const current = async () => active() && Vault.session() === entry.session && await Vault.current() &&
    await sourceCurrent(entry) && active() && Vault.session() === entry.session;
  port.onDisconnect.addListener(() => finishImport(entry, {}));
  let busy = false;
  port.onMessage.addListener(async message => {
    if (!active() || message?.action === 'cancel') return finishImport(entry, {error:expiredReview});
    if (busy || !['refresh','approve'].includes(message?.action)) return;
    busy = true;
    try {
      await startup;
      if (entry.error) return finishImport(entry, {error:entry.error});
      if (!await Vault.current()) {
        if (entry.session !== undefined) return finishImport(entry, {error:expiredReview});
        if (active()) port.postMessage({locked:true, create});
        return;
      }
      if (message.action === 'refresh' && entry.session === undefined) {
        entry.session = Vault.session();
        entry.ticket = crypto.randomUUID();
      }
      if (!await current()) return finishImport(entry, {error:expiredReview});
      const state = previewState(entry);
      if (state.existing) return finishImport(entry, state);
      if (message.action === 'refresh') {
        // Bind replacement consent to this exact saved entry, even when
        // two reviews for the same video are open. Never retain a removed key.
        if (state.conflict) entry.replacing = new WeakSet([Vault.get(entry.review.id)]);
        port.postMessage({...state, ticket:entry.ticket});
        return;
      }
      if (!entry.ticket || message.ticket !== entry.ticket ||
          state.conflict !== (message.replace === true)) throw Error();
      if (entry.review.binding && !await pairings.authorized(entry.review.binding))
        throw new DeviceAccess.AccessError('Check VEIL’s website access. This invitation is still unused.');
      if (!await current()) throw Error();
      if (state.conflict && !entry.replacing?.has(Vault.get(entry.review.id)))
        throw new DeviceAccess.AccessError('Saved access changed. Open the key again and review the replacement.');
      idle.activity();
      await saveAccess({text:entry.text, site:entry.site, review:entry.review, replace:state.conflict},
        {site:entry.site, current});
      finishImport(entry, {saved:true, key:!!entry.review.id});
    } catch (error) {
      finishImport(entry, {error:error instanceof DeviceAccess.AccessError ? error.message :
        'Couldn’t save access. Reopen the link or select the key again and check your vault.'});
    } finally { busy = false; }
  });
});
