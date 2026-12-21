'use strict';
// Firefox may keep only the old origins when a running add-on is updated.
// Offer a user-initiated request in the vault. Never open a permission
// prompt automatically or change the user’s pause setting.
browser.runtime.onInstalled.addListener(({reason}) => {
  const open = () => browser.runtime.openOptionsPage().catch(() => {});
  if (reason === 'install') return open();
  if (reason === 'update' && VEIL_SURFACE.standard) {
    return hasWebsiteAccess().then(granted => { if (!granted) return open(); }).catch(() => {});
  }
});
