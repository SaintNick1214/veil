'use strict';
// A temporary Firefox install needs to be reloaded on restart. Offer the vault
// to unlock once, without requesting any extra site permissions.
browser.runtime.onInstalled.addListener(({reason}) => {
  if (reason === 'install') browser.runtime.openOptionsPage().catch(() => {});
});
