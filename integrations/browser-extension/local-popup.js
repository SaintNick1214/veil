'use strict';
// This script is included only in the local encryption preview. A creator
// tab can add new keys but cannot request these popup-only confirmations.
globalThis.veilLocalTools = (() => {
  function element(tag, id, text, parent, cls) {
    const node = document.createElement(tag);
    node.id = id;
    node.textContent = text;
    if (cls) node.className = cls;
    if (tag === 'button') node.type = 'button';
    parent.append(node);
    return node;
  }
  const tools = element('div', 'local-tools', '', $('library'), 'bar');
  $('tools').before(tools);
  function launch(id, title, suffix) {
    const button = element('button', id, title, tools, 'secondary');
    button.onclick = async () => {
      try {
        await api.tabs.create({url:api.runtime.getURL('local.html') + suffix});
        window.close();
      } catch { ui.notice('Couldn’t open the local tools. Reopen VEIL and try again.'); }
    };
  }
  launch('encrypt-video', 'Encrypt video', '');
  launch('open-access', 'Open access file', '#access');

  const zone = element('div', 'reveal-zone', '', $('item'));
  $('item-hint').after(zone);
  const start = element('button', 'reveal', 'Reveal viewing key', zone, 'secondary');
  const form = element('form', 'reveal-form', '', zone);
  form.autocomplete = 'off';
  element('label', 'reveal-label', 'Confirm your vault password', form).htmlFor = 'reveal-password';
  const password = element('input', 'reveal-password', '', form);
  password.type = 'password';
  password.autocomplete = 'off';
  password.spellcheck = false;
  password.maxLength = 512;
  password.required = true;
  const error = element('p', 'reveal-error', '', form);
  error.setAttribute('role', 'alert');
  const confirm = element('button', 'reveal-confirm', 'Confirm and reveal', form, 'primary');
  confirm.type = 'submit';
  const cancel = element('button', 'reveal-cancel', 'Cancel', form, 'text');
  const shown = element('div', 'revealed', '', zone);
  const warning = element('p', 'reveal-note',
    'Anyone with this key can watch without a password. It hides in 15 seconds.', shown);
  const key = element('textarea', 'revealed-key', '', shown);
  key.readOnly = true;
  key.autocomplete = 'off';
  key.spellcheck = false;
  key.rows = 4;
  key.setAttribute('aria-label', 'Original ODRK2 viewing key');
  key.setAttribute('aria-describedby', warning.id);
  const hide = element('button', 'hide-key', 'Hide key', shown, 'secondary');
  let ref, epoch = 0, timer;
  function mask() {
    epoch++;
    clearTimeout(timer);
    key.value = password.value = error.textContent = '';
    form.hidden = shown.hidden = true;
    start.hidden = confirm.disabled = password.disabled = false;
  }
  function reset() {
    mask();
    ref = undefined;
    zone.hidden = true;
  }
  function show(item) {
    reset();
    if (item.kind === 'key' && item.offline && item.generated) {
      ref = item.ref;
      zone.hidden = false;
    }
  }
  function dismiss() {
    mask();
    if (!zone.hidden) start.focus();
  }
  start.onclick = () => {
    mask();
    start.hidden = true;
    form.hidden = false;
    password.focus();
  };
  hide.onclick = cancel.onclick = dismiss;
  form.onsubmit = async event => {
    event.preventDefault();
    if (!ref || confirm.disabled || form.hidden) return;
    const attempt = ++epoch;
    confirm.disabled = password.disabled = true;
    const sending = request('reveal', {ref, password:password.value});
    password.value = error.textContent = '';
    const response = await sending;
    if (attempt !== epoch || document.hidden || screen !== 'item' || model.mode !== 'open') return;
    if (!response.revealed) {
      confirm.disabled = password.disabled = false;
      error.textContent = response.error || 'Reopen this key and try again.';
      password.focus();
      return;
    }
    form.hidden = true;
    key.value = response.revealed;
    delete response.revealed;
    shown.hidden = false;
    key.focus();
    timer = setTimeout(dismiss, 15000);
  };
  $('lock').addEventListener('click', reset, true);
  window.addEventListener('pagehide', reset);
  window.addEventListener('blur', mask);
  document.addEventListener('visibilitychange', () => { if (document.hidden) mask(); });
  api.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.vault) mask();
  });
  reset();
  return {show, reset, mask};
})();
