'use strict';
if (window.top !== window) throw Error('Private UI is top-level only.');
async function launch() {
  const [tab] = await api.tabs.query({active:true, currentWindow:true});
  const origin = siteFor(tab?.url);
  let id = null, signal = null;
  if (origin) {
    try {
      const config = await mediaConfig(VEIL_SURFACE, origin);
      if (!config) throw Error();
      const target = {tabId:tab.id};
      const [scan] = await api.scripting.executeScript({
        target, func:readEvidence, args:[config]
      });
      signal = scan.result;
      if (isID(signal)) id = signal;
      else if (!signal && !config.issuerOnly && !config.rendered) {
        const [hint] = await api.scripting.executeScript({target, func:readMarkedItem});
        if (isID(hint.result)) id = hint.result;
      }
    } catch { /* A restricted page still permits access to the vault. */ }
  }
  const selection = {type:'veil-open', origin, tabId:tab?.id, id, signal};
  const opened = await api.runtime.sendMessage(selection).catch(() => false);
  if (!opened) {
    const url = api.runtime.getURL('player.html') + '#' + encodeURIComponent(JSON.stringify(selection));
    await api.tabs.create({url});
  }
  window.close();
}
launch().catch(() => { document.getElementById('status').textContent = 'Could not open the VEIL player.'; });
