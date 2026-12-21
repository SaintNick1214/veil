'use strict';
// A per-tab badge still works when there is no open player or unlocked vault.
// The observer gets no information about the vault, issuer or playback result.
// Host access can be removed from browser settings while the vault is
// closed. Retire stale registrations and notify existing observers.
api.permissions.onRemoved.addListener(removed=>{
  if (removed.origins?.length) void restoreSites().catch(()=>{});
});
api.runtime.onMessage.addListener((message, sender) => {
  if (sender.id !== api.runtime.id || sender.frameId !== 0 || !sender.tab ||
      message?.type !== 'veil-evidence') return;
  const tabId = sender.tab.id, origin = siteFor(sender.url);
  if (!origin) return;
  void (async () => {
    const id = message.id;
    const found = (isID(id) || id === 'multiple') && (await sites())[origin];
    const title = !found ? 'Open VEIL player' : id === 'multiple' ?
      'Multiple VEIL videos detected. Show one to restore it.' :
      'VEIL video detected. Open VEIL to check access or unlock.';
    await Promise.all([
      api.action.setBadgeText({tabId, text:found ? 'VEIL' : ''}),
      api.action.setTitle({tabId, title})
    ]);
  })().catch(() => {}); // Source tab closed.
});
