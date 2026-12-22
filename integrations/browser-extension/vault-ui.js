'use strict';
if (window.top !== window) throw Error('Private UI is top-level only.');
const $ = id => document.getElementById(id);

function vaultUI(actions) {
  const minimum = $('pass').minLength;
  let mode = '', filter = 'all', rows = [], signature = '', busy = false;
  const rowRefs = new WeakMap();
  const filters = [...document.querySelectorAll('[data-kind]')];
  function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('aria-hidden', 'true');
    const use = document.createElementNS(svg.namespaceURI, 'use');
    use.setAttribute('href', '#' + name + '-icon');
    svg.append(use);
    return svg;
  }
  function notice(text) { $('notice').textContent = text; }
  function error(text, input = 'pass') {
    $('auth-error').textContent = text;
    $(input).setAttribute('aria-invalid', 'true');
    $(input).focus();
  }
  function clearError() {
    $('auth-error').textContent = '';
    $('pass').removeAttribute('aria-invalid');
    $('confirm').removeAttribute('aria-invalid');
  }
  function reset() {
    clearError();
    $('vault-form').reset();
    $('search').value = '';
    filter = 'all';
    signature = '';
    rows = [];
    $('saved').replaceChildren();
    $('results').textContent = '';
    filters.forEach(button => { button.querySelector('span').textContent = ''; });
    notice('');
  }
  function render() {
    const previous = document.activeElement?.closest('#saved button');
    const query = $('search').value.trim().toLowerCase();
    const shown = rows.filter(item => (filter === 'all' || item.kind === filter) &&
      [item.title, item.subtitle, item.search].join(' ').toLowerCase().includes(query));
    const list = document.createDocumentFragment();
    let restore;
    for (const item of shown) {
      const row = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.item = item.kind;
      if (item.matches) button.dataset.matches = 'true';
      const tile = document.createElement('span');
      tile.className = 'tile ' + item.kind;
      tile.append(icon(item.kind));
      const summary = document.createElement('span');
      summary.className = 'summary';
      const title = document.createElement('span');
      title.textContent = item.title;
      const subtitle = document.createElement('small');
      subtitle.textContent = item.matches ? 'This video · ' +
        (item.kind === 'grant' ? 'Grant ' + item.reference :
          item.offline ? 'Offline key' : 'Watch link') : item.subtitle;
      summary.append(title, subtitle);
      const next = icon('next');
      next.classList.add('chevron');
      button.append(tile, summary, next);
      button.onclick = () => actions.details(item.ref);
      if (rowRefs.get(previous) === item.ref) restore = button;
      rowRefs.set(button, item.ref);
      row.append(button);
      list.append(row);
    }
    $('saved').replaceChildren(list);
    if (restore) restore.focus();
    else $('saved').scrollTop = 0;
    $('empty').hidden = !!rows.length;
    $('tools').hidden = !rows.length;
    $('no-results').hidden = !rows.length || !!shown.length;
    $('results').textContent = shown.length + (shown.length === 1 ? ' saved item' : ' saved items');
    for (const button of filters) {
      const kind = button.dataset.kind;
      button.setAttribute('aria-pressed', String(filter === kind));
      button.querySelector('span').textContent = rows.filter(row => kind === 'all' || kind === row.kind).length;
    }
  }
  function clearSearch() {
    filter = 'all';
    $('search').value = '';
    render();
  }
  function paint(model, focus = true) {
    const changed = mode !== model.mode;
    const open = model.mode === 'open', create = model.mode === 'create';
    if (changed) {
      mode = model.mode;
      reset();
      document.body.toggleAttribute('data-open', open);
      $('vault-form').hidden = open;
      $('library').hidden = $('lock').hidden = !open;
      $('state').textContent = create ? 'Local setup' : open ? 'Unlocked' : 'Locked';
      $('confirm-label').hidden = !create;
      $('confirm').required = create;
      $('pass').autocomplete = create ? 'new-password' : 'current-password';
      $('pass-label').textContent = create ? 'New password' : 'Vault password';
      $('welcome').textContent = create ? 'Create your vault' : 'Unlock your vault';
      $('unlock').textContent = create ? 'Create vault' : 'Unlock vault';
      $('vault-note').textContent = create ?
        `Use a unique password with at least ${minimum} characters to protect your keys and grants in this browser.` :
        'Enter your local password to use saved keys and grants.';
      $('recovery').textContent = create ?
        'VEIL can’t recover this password. Keep a separate backup of your keys.' :
        'Your password stays in this browser. VEIL can’t recover it.';
    }
    if (open) {
      if (document.activeElement !== $('minutes')) $('minutes').value = minutesFor(model.minutes);
      const next = JSON.stringify(model.rows);
      if (next !== signature) {
        signature = next;
        rows = model.rows;
        render();
      }
    }
    if (changed && focus) (open ? $('vault-title') : $('pass')).focus({preventScroll:true});
  }
  $('vault-form').oninput = clearError;
  $('vault-form').onsubmit = async event => {
    event.preventDefault();
    if (busy || mode === 'open') return;
    clearError();
    const create = mode === 'create';
    const password = $('pass').value;
    if (password.length < minimum) return error(`Enter a password with at least ${minimum} characters.`);
    if (create && password !== $('confirm').value) {
      $('confirm').value = '';
      return error('The passwords don’t match. Confirm your password again.', 'confirm');
    }
    $('vault-form').reset();
    busy = true;
    $('pass').disabled = $('confirm').disabled = $('unlock').disabled = true;
    $('unlock').textContent = create ? 'Creating…' : 'Unlocking…';
    let message;
    try {
      const result = await actions.unlock(password, create);
      if (!result) message = 'Couldn’t unlock the vault. Check your password and try again.';
    } catch {
      message = 'Couldn’t reach the vault. Reopen VEIL and try again.';
    } finally {
      busy = false;
      $('pass').disabled = $('confirm').disabled = $('unlock').disabled = false;
      $('unlock').textContent = mode === 'create' ? 'Create vault' : 'Unlock vault';
      if (message && mode !== 'open') error(message);
    }
  };
  $('lock').onclick = actions.lock;
  $('add').onclick = actions.add;
  $('minutes').onchange = async () => {
    const minutes = Number($('minutes').value);
    if (!lockChoices.includes(minutes)) return;
    try {
      await api.storage.local.set({autoLockMinutes:minutes});
      notice('Auto-lock updated.');
    } catch {
      $('minutes').value = minutesFor((await api.storage.local.get('autoLockMinutes')).autoLockMinutes);
      notice('Could not change auto-lock. Try again.');
    }
  };
  $('search').oninput = render;
  $('clear').onclick = () => { clearSearch(); $('search').focus(); };
  for (const button of filters) button.onclick = () => { filter = button.dataset.kind; render(); };
  // Real vault and popup input counts as activity. Page messages, focus
  // changes, search results and periodically refreshing status never do.
  let lastActivity = -Infinity;
  for (const event of ['pointerdown', 'keydown', 'input', 'wheel']) {
    window.addEventListener(event, e => {
      if (e.isTrusted && mode === 'open' && performance.now() - lastActivity >= 500) {
        lastActivity = performance.now();
        actions.activity();
      }
    },
      {capture:true, passive:true});
  }
  window.addEventListener('pagehide', reset);
  return {paint, notice, clearSearch};
}
