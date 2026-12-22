'use strict';
// Isolated world. Only inspect the activated anchor. Never enumerate a page,
// inspect fields or read the selection or clipboard here.
(() => {
  if (window.top !== window) return;
  const extension = globalThis.browser ?? chrome;
  const marker = '#veil=';
  const landing = location.protocol === 'https:' && location.pathname === '/veil-import.html' &&
    !location.search && location.hash.startsWith(marker);
  let invitation = '';
  if (landing) {
    // The optional, self-hosted handoff accepts only a v2 grant. Remove the
    // fragment before the page loads. Wait for an explicit Review click.
    const fragment = location.hash;
    history.replaceState(null, '', location.pathname);
    if (fragment.length <= 11000) {
      try {
        const decoded = decodeURIComponent(fragment.slice(marker.length));
        if (decoded.startsWith('veil://grant/v2#') && marker + encodeURIComponent(decoded) === fragment)
          invitation = decoded;
      } catch {}
    }
    window.addEventListener('pagehide', () => { invitation = ''; }, {once:true});
    setTimeout(() => { invitation = ''; }, 120000);
  }
  // Keep only a short-lived yes/no signal about the menu target. The
  // browser supplies selectionText only if the user chooses Add to VEIL.
  let menuUntil = 0;
  window.addEventListener('contextmenu', event => {
    if (!event.isTrusted) return;
    menuUntil = event.composedPath().some(node => node instanceof Element &&
      (node.matches('input, textarea, select, option, [role=textbox]') || node.isContentEditable))
      ? 0 : performance.now() + 90000;
  }, {capture:true, passive:true});
  globalThis.veilCanImportSelection = () => {
    const allowed = menuUntil > performance.now();
    menuUntil = 0;
    return allowed;
  };
  function activate(event) {
    if (event.defaultPrevented || !event.cancelable ||
        event.button !== (event.type === 'click' ? 0 : 1)) return;
    const anchor = event.composedPath().find(node =>
      node instanceof HTMLAnchorElement || node instanceof HTMLAreaElement);
    if (!anchor?.isConnected || anchor.ownerDocument !== document) return;
    const href = anchor.getAttribute('href');
    const handoff = landing && href === '#review' && anchor.id === 'veil-review';
    if (!handoff && !/^\s*veil:\/\//i.test(href || '')) return;
    // Never fall through to an unrelated native handler or link ping.
    event.preventDefault();
    if (!event.isTrusted || document.hidden) return;
    const text = handoff ? invitation : href;
    if (handoff) invitation = '';
    extension.runtime.sendMessage({type:'veil-invitation', text:text.length <= 11000 ? text : ''})
      .catch(() => {});
  }
  window.addEventListener('click', activate, true);
  window.addEventListener('auxclick', activate, true);
})();
