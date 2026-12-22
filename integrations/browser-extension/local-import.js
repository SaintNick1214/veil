'use strict';
// Display a public preview only. The existing toolbar handles all unlocks.
(() => {
  if (window.top !== window) return;
  const api = globalThis.browser ?? chrome;
  const port = api.runtime.connect({name:'veil-import'});
  const $ = id => document.getElementById(id);
  let ticket, done = false, saving = false;
  const timer = setInterval(() => {
    if (!done) port.postMessage({action:ticket ? 'keepAlive' : 'refresh'});
  }, 1500);

  function clear() {
    $('scope').replaceChildren();
    $('warning').textContent = '';
    $('warning').hidden = $('approve').hidden = $('conflict').hidden = true;
    $('replace').checked = false;
    ticket = null;
  }
  function status(title, intro, vault) {
    $('heading').textContent = title;
    $('intro').textContent = intro;
    $('vault-status').textContent = vault;
    $('vault-status').toggleAttribute('data-open', vault === 'Vault unlocked');
  }
  function finish(title, intro) {
    done = true;
    clearInterval(timer);
    clear();
    status(title, intro, 'Review finished');
    $('cancel').textContent = 'Close';
    $('cancel').disabled = false;
    $('heading').focus();
    port.disconnect();
  }
  function detail(label, value) {
    const values = Array.isArray(value) ? value : [value];
    if (!values.length || !values[0]) return;
    const dt = document.createElement('dt');
    dt.textContent = label;
    $('scope').append(dt);
    for (const text of values) {
      const dd = document.createElement('dd');
      dd.dir = 'ltr';
      dd.textContent = text;
      $('scope').append(dd);
    }
  }
  function review({site, review, conflict, ticket:approval}) {
    clear();
    ticket = approval;
    const {binding, id} = review;
    detail('Opened from', site);
    if (id) {
      status(conflict ? 'Replace viewing key?' : 'Save viewing key?',
        'Check this video ID with the owner before saving.', 'Vault unlocked');
      detail('Video ID', id);
      $('warning').textContent = 'An offline key works on any supported site. The owner can’t revoke it.';
      $('approve').textContent = conflict ? 'Replace saved key' : 'Save key to vault';
    } else {
      status(binding.legacy ? 'Review legacy grant' : 'Review grant',
        'Verify every address with the owner. Saving enrolls this browser with the issuer.', 'Vault unlocked');
      detail('Issuer', binding.issuer);
      if (binding.store) detail(binding.frames && !binding.origins.length ?
        'Storage reference (unused)' : 'Encrypted store', binding.store);
      else detail('Storage', 'Direct carrier only · no storage address');
      detail('Visible frames', binding.frames);
      detail('Library playback', binding.origins);
      if (!binding.frames && !binding.origins.length) detail('Playback site', binding.store);
      $('warning').textContent = binding.legacy ?
        'Only accept this legacy grant on its intended HTTPS playback site. VEIL will bind it to the site above.' :
        'The issuer controls playback and may revoke access. Trust and save sends the invitation and public device keys to the listed issuer.';
      $('approve').textContent = 'Trust and save';
    }
    $('warning').hidden = $('approve').hidden = false;
    $('conflict').hidden = !conflict;
    $('approve').disabled = conflict;
    $('heading').focus({preventScroll:true});
  }
  port.onMessage.addListener(data => {
    if (done) return;
    if (data.error) return finish('Access unavailable', data.error);
    if (data.existing) return finish('Already saved', data.review.id ?
      'This exact viewing key is already in My vault.' :
      'This invitation is already enrolled on this device. The issuer still checks access at playback.');
    if (data.saved) return finish(data.key ? 'Viewing key saved' : 'Grant saved',
      'Keep your vault unlocked and play the matching video from the beginning.');
    if (data.locked) {
      clear();
      status(data.create ? 'Create your vault' : 'Unlock to review',
        'Open VEIL in your browser toolbar and ' + (data.create ? 'create' : 'unlock') +
        ' your vault. Return here to check the details before saving.', 'Vault locked');
    } else if (data.review && data.ticket && !saving) review(data);
  });
  $('replace').onchange = () => { $('approve').disabled = saving || !$('replace').checked; };
  $('approve').onclick = event => {
    if (!event.isTrusted || document.hidden || saving || !ticket || $('approve').disabled) return;
    saving = $('approve').disabled = $('cancel').disabled = $('replace').disabled = true;
    $('approve').textContent = 'Saving…';
    port.postMessage({action:'approve', ticket, replace:$('replace').checked});
  };
  $('cancel').onclick = () => {
    if (!done) {
      port.postMessage({action:'cancel'});
      finish('Review cancelled', 'No access was saved.');
    }
    window.close();
  };
  port.onDisconnect.addListener(() => {
    if (!done) finish('Review unavailable', 'Return to the source and open the invitation or select the key again.');
  });
  window.addEventListener('pagehide', () => {
    done = true;
    clearInterval(timer);
    clear();
    port.disconnect();
  }, {once:true});
  port.postMessage({action:'refresh'});
})();
