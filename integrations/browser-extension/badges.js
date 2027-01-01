'use strict';
// A per-tab badge still works when there is no open player or unlocked vault.
// The observer gets no information about the vault, issuer or playback result.
// On an upgrade discard the old per-host registrations even if the vault
// stays closed. A change in browser access also invalidates current readers.
if (VEIL_SURFACE.standard) {
  api.runtime.onInstalled.addListener(() => { void restoreSites().catch(()=>{}); });
}
api.permissions.onRemoved.addListener(removed => {
  if (!removed.origins?.length) return;
  if (VEIL_SURFACE.standard)
    void api.storage.local.set({siteAccessEpoch:crypto.randomUUID()});
  else void restoreSites().catch(()=>{});
});
api.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== api.runtime.id || sender.frameId !== 0 || !sender.tab ||
      !['veil-can-observe','veil-evidence'].includes(message?.type)) return;
  const tabId = sender.tab.id, origin = siteFor(sender.url);
  if (!origin) return;
  if (message.type === 'veil-can-observe') {
    siteEnabled(origin).then(reply, () => reply(false));
    return true;
  }
  void (async () => {
    const id = message.id;
    const found = (isID(id) || ['partial','multiple','panel-size'].includes(id)) && await siteEnabled(origin);
    const title = !found ? 'Open VEIL vault' : id === 'panel-size' ?
      'Unsupported VEIL rendition. Try the original video quality from the beginning.' : id === 'partial' ?
      'VEIL video detected. Play from the beginning to identify the movie.' : id === 'multiple' ?
      'Multiple VEIL videos detected. Show one to restore it.' :
      'VEIL video detected. Open VEIL to check access or unlock.';
    await Promise.all([
      api.action.setBadgeText({tabId, text:found ? 'VEIL' : ''}),
      api.action.setTitle({tabId, title})
    ]);
  })().catch(() => {}); // Source tab closed.
});
