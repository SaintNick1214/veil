'use strict';
// Credentials only travel on this private port to VEIL's background.
const port = api.runtime.connect({name:'veil-vault'});
const pending = new Map();
let sequence = 0, polling, model, screen = 'home', previousFocus, disconnected = false;
let context = {}, paused = false, permitted = false, reviewed, busy = false;
let privateText = '';
const ui = vaultUI({
  add:() => navigate('import'),
  details:showItem,
  lock:() => request('lock'),
  activity:() => {
    if (!disconnected && !busy) port.postMessage({action:'activity'});
  },
  async unlock(password, creating) {
    const response = await request('unlock', {password, creating});
    return !response.error && response.model.mode === 'open';
  },
});
function request(action, fields = {}) {
  if (disconnected) return Promise.resolve({error:'Reopen VEIL to reconnect.'});
  const id = ++sequence;
  return new Promise(resolve => {
    pending.set(id, resolve);
    port.postMessage({...fields, id, action});
  });
}
port.onMessage.addListener(response => {
  const finish = pending.get(response.id);
  if (!finish) return;
  pending.delete(response.id);
  // Each snapshot is taken when the background finishes an action.
  // Port delivery is ordered even if earlier requests take longer.
  paint(response.model);
  finish(response);
});
port.onDisconnect.addListener(() => {
  disconnected = true;
  clearInterval(polling);
  for (const finish of pending.values()) finish({error:'Reopen VEIL to reconnect.'});
  pending.clear();
  paint({mode:'locked', playback:{}, rows:[]});
  $('unlock').disabled = true;
  ui.notice('Vault disconnected. Close this popup and reopen VEIL.');
});
window.addEventListener('pagehide', () => {
  clearInterval(polling);
  resetPrivateFields();
  port.disconnect();
}, {once:true});

function resetPrivateFields() {
  globalThis.veilLocalTools?.reset();
  reviewed = null;
  privateText = '';
  $('add-title').textContent = 'Add access';
  $('paste').hidden = $('show-watch').hidden = false;
  $('edit-access').hidden = true;
  $('deviceInvite').value = '';
  $('watch').reset();
  $('watch-site').textContent = '';
  $('review').replaceChildren();
  $('scope').replaceChildren();
  $('remove').onclick = $('use').onclick = $('forget').onclick = $('cancel').onclick = null;
  $('confirm-forget').hidden = true;
  $('forget').hidden = false;
  for (const id of ['deviceNote','import-error','watch-error','item-error','item-hint','forget-warning'])
    $(id).textContent = '';
  $('replace').checked = false;
  $('replace-label').hidden = $('publicationNotice').hidden = true;
  $('deviceJoin').disabled = true;
  $('deviceJoin').textContent = 'Save access';
}
function navigate(next) {
  if (screen === 'home' && next !== 'home') previousFocus = document.activeElement;
  if (screen !== next) {
    resetPrivateFields();
    $('vault-form').reset();
    ui.notice('');
  }
  screen = next;
  // One control and one preference, reachable from either screen.
  const timer = screen === 'preferences' && model?.mode === 'open' ? $('settings-timer') : $('library');
  if ($('idle-settings').parentElement !== timer) timer.append($('idle-settings'));
  for (const view of document.querySelectorAll('[data-view]')) view.hidden = view.id !== screen;
  $('back').hidden = screen === 'home';
  document.querySelector('.wordmark').hidden = screen !== 'home';
  $('settings').hidden = screen === 'preferences';
  window.scrollTo(0,0);
  if (screen === 'home') {
    const target = previousFocus?.isConnected && previousFocus.getClientRects().length ?
      previousFocus : model?.mode === 'open' ? $('vault-title') : $('pass');
    target.focus({preventScroll:true});
  } else {
    $(screen).querySelector('h1').focus({preventScroll:true});
    if (screen === 'import') $('deviceInvite').focus();
    if (screen === 'manual') {
      $('watch-site').textContent = context.origin || '';
      $('grant').focus();
    }
  }
}
$('back').onclick = () => navigate(screen === 'manual' ? 'import' : 'home');
$('settings').onclick = () => navigate('preferences');
$('show-watch').onclick = () => navigate('manual');
window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && screen !== 'home') {
    event.preventDefault();
    $('back').click();
  }
});

function shortID(id) { return id.slice(0,8) + '…' + id.slice(-4); }
function row(item) {
  const {id, origin} = model.playback;
  if (item.kind === 'key') return {
    matches:item.ref === id && (item.offline || item.origin === origin),
    ...item, title:(item.offline ? 'Viewing key' : 'Watch link') + ' · ' + shortID(item.ref),
    subtitle:item.generated ? 'Created here · Offline' :
      item.offline ? 'Offline · Any supported site' : item.origin || 'Manual access',
    search:item.ref,
  };
  const {binding, issuer, reference, asset} = item;
  const sites = [...binding.origins, ...(binding.frames ||
    (binding.origins.length ? [] : [binding.store]))];
  return {
    matches:!!id && asset === id && sites.includes(origin),
    ...item, title:new URL(issuer).host,
    subtitle:asset ? 'Grant ' + reference + ' · ' + shortID(asset) :
      (item.selected ? 'Selected collection · ' : 'Collection grant · ') + reference,
    search:[issuer, asset, reference, binding.store, ...binding.origins, ...(binding.frames || [])].join(' '),
  };
}
function paint(next) {
  const wasOpen = model?.mode === 'open';
  if (wasOpen && next.mode !== 'open') {
    navigate('home');
    resetPrivateFields();
    $('diagnostics').open = false;
    previousFocus = null;
  }
  model = next;
  // This is a display hint only. The background still verifies the visible
  // source, owner and grant independently for every new play.
  const rows = next.rows.map(row).sort((a,b) => Number(b.matches) - Number(a.matches));
  ui.paint({...next, rows}, screen === 'home');
  const {active, origin, id, proof, progress, status, marks} = model.playback;
  const playing = document.querySelector('.now');
  playing.hidden = !(active || paused || origin || context.origin || progress || next.mode === 'locked' && status?.includes('inactivity'));
  $('source').textContent = origin || context.origin || 'Playback';
  const message = paused ? 'Detection is paused on all websites.' :
    !permitted && !active && !id ? 'Website access needed' : status || 'Waiting for a VEIL video.';
  if (message === 'Website access needed') playing.hidden = true;
  if ($('status').textContent !== message) $('status').textContent = message;
  $('status').dataset.tone = /^(Playing|Ready in|Verified)/.test(message) ? 'good' :
    /denied|failed|unreachable|could not|expired/i.test(message) ? 'error' :
    /paused|missing|from the beginning|no saved|needed/i.test(message) ? 'warn' : '';
  $('stop').hidden = !active;
  $('diagnostics').hidden = !id && !progress && !proof;
  $('object').textContent = id || '';
  $('visible-progress').textContent = proof?.size ?
    proof.arrived + ' of ' + proof.size + ' encrypted bytes received.' : progress || '';
  const digest = proof?.digest;
  $('frame-proof').textContent = digest ?
    'Verified · ' + digest.layer + ' layer. Encrypted SHA-256 ' + digest.encrypted +
      ' · Video SHA-256 ' + digest.original : '';
  $('frame-proof').dataset.marks = JSON.stringify(marks || {});
  $('retry').hidden = !id || active || model.mode !== 'open';
}
$('stop').onclick = () => request('stop');
$('retry').onclick = () => request('retry');

function detail(parent, label, value) {
  const entries = Array.isArray(value) ? value : [value];
  if (!entries.length || !entries[0]) return;
  const dt = document.createElement('dt');
  dt.textContent = label;
  $(parent).append(dt);
  for (const text of entries) {
    const dd = document.createElement('dd');
    dd.dir = 'ltr';
    dd.textContent = text;
    $(parent).append(dd);
  }
}
function showScope(parent, binding) {
  detail(parent, 'Issuer', binding.issuer);
  if (binding.store)
    detail(parent, binding.frames && !binding.origins.length ? 'Storage reference (unused)' :
      'Encrypted store', binding.store);
  else detail(parent, 'Storage', 'Direct carrier only · no storage address');
  detail(parent, 'Visible frames', binding.frames);
  detail(parent, 'Library playback', binding.origins);
  if (!binding.frames && !binding.origins.length) detail(parent, 'Playback site', binding.store);
}
function showItem(ref) {
  const item = model.rows.find(entry => entry.ref === ref);
  if (!item || model.mode !== 'open') return;
  const device = item.kind === 'grant';
  const type = device ? 'device' : item.offline ? 'key' : 'link';
  $('item-title').textContent = device ? 'Online grant' : item.offline ? 'Offline viewing key' : 'Saved Watch link';
  navigate('item');
  globalThis.veilLocalTools?.show(item);
  if (device) {
    showScope('scope',item.binding);
    detail('scope','Grant reference',item.reference);
    detail('scope','Video ID',item.asset);
  } else {
    detail('scope','Video ID',ref);
    detail('scope','Playback site',item.offline ? 'Any supported site' : item.origin || 'Manual access');
  }
  $('item-hint').textContent = device ?
    'New playback needs the issuer’s approval. Removing this device here won’t revoke the grant with the owner.' :
    item.offline ? 'This matching key works independently of online grants. The owner can’t revoke it.' :
      'Return to the original website to play this video.';
  const choose = device && !item.asset;
  $('use').hidden = !choose && (device || ref !== model.playback.id || model.playback.active ||
    (!item.offline && item.origin !== model.playback.origin));
  $('use').textContent = choose ? 'Use this collection grant' : 'Use on site';
  $('use').onclick = async () => {
    const result = await request(choose ? 'choose' : 'retry', {ref});
    if (result.error) return $('item-error').textContent = result.error;
    navigate('home');
    if (choose) ui.notice('Collection grant selected for matching videos.');
  };
  $('forget').textContent = 'Forget ' + type;
  $('forget').onclick = () => {
    globalThis.veilLocalTools?.mask();
    $('forget').hidden = true;
    $('confirm-forget').hidden = false;
    $('forget-warning').textContent = device ?
      'Remove this device? You’ll need a fresh invitation to rejoin.' :
      'Remove this ' + type + ' from the vault? Keep a backup first.';
    $('cancel').focus();
  };
  $('cancel').onclick = () => {
    $('confirm-forget').hidden = true;
    $('forget').hidden = false;
    $('forget').focus();
  };
  $('remove').onclick = async () => {
    const result = await request('forget', {ref});
    if (result.error) return $('item-error').textContent = result.error;
    navigate('home');
    ui.clearSearch();
    ui.notice(device ? 'Device forgotten on this browser.' : 'Saved entry forgotten.');
  };
}

const input = $('deviceInvite'), join = $('deviceJoin');
function preview() {
  reviewed = null;
  join.disabled = true;
  join.textContent = 'Save access';
  $('review').replaceChildren();
  $('deviceNote').textContent = $('import-error').textContent = '';
  $('replace-label').hidden = $('publicationNotice').hidden = true;
  $('replace').checked = false;
  if (!input.value.trim()) return;
  try {
    reviewed = DeviceAccess.preview(input.value, context.origin);
    if (reviewed.id) {
      const existing = model.rows.some(item => item.ref === reviewed.id);
      $('add-title').textContent = existing ? 'Replace viewing key?' : 'Save viewing key?';
      $('deviceNote').textContent = 'This offline key works on any supported site. The owner can’t revoke it.';
      detail('review', 'Video ID', reviewed.id);
      $('replace-label').hidden = !existing;
      join.textContent = existing ? 'Replace saved key' : 'Save key to vault';
      join.disabled = existing;
    } else {
      $('add-title').textContent = 'Review grant';
      $('deviceNote').textContent = 'This grant covers only the listed playback sites.';
      showScope('review', reviewed.binding);
      $('publicationNotice').hidden = false;
      join.textContent = 'Trust and save';
      join.disabled = false;
    }
    // The review only displays public scope. Discard the original as
    // soon as the user leaves the screen, changes it or submits it.
    privateText = input.value;
    input.value = '';
    $('paste').hidden = $('show-watch').hidden = true;
    $('edit-access').hidden = false;
    window.scrollTo(0,0);
    $('add-title').focus({preventScroll:true});
  } catch (error) {
    $('import-error').textContent = error instanceof DeviceAccess.AccessError ||
      error instanceof VeilAccess.InvalidAccess ? error.message : 'Could not read this invitation.';
  }
}
$('edit-access').onclick = () => {
  resetPrivateFields();
  input.focus();
};
$('replace').onchange = () => { join.disabled = busy || !$('replace').checked; };
input.addEventListener('input', preview);
input.addEventListener('paste', event => {
  if (!event.isTrusted || !event.clipboardData || input.disabled) return;
  event.preventDefault();
  // Password fields strip newlines. Preserve separators in VEIL1 and
  // paired Watch text, and never silently truncate an oversized paste.
  const text = event.clipboardData.getData('text/plain').replace(/[\r\n]+/g, ' ');
  if (input.value.length - input.selectionEnd + input.selectionStart + text.length > input.maxLength) {
    input.value = '';
    preview();
    $('import-error').textContent = 'Paste one key or grant at a time.';
    return;
  }
  input.setRangeText(text,input.selectionStart,input.selectionEnd,'end');
  preview();
});
input.onkeydown = event => {
  if (event.key === 'Enter' && !event.isComposing) {
    event.preventDefault();
    preview();
  }
};
join.onclick = async () => {
  if (!reviewed || busy || join.disabled) return;
  const key = !!reviewed.id;
  busy = input.disabled = join.disabled = $('edit-access').disabled = true;
  join.textContent = key ? 'Saving…' : 'Enrolling this browser…';
  const saving = request('save', {text:privateText, site:context.origin, review:reviewed, replace:$('replace').checked});
  privateText = '';
  const response = await saving;
  busy = input.disabled = $('edit-access').disabled = false;
  if (screen !== 'import') return;
  resetPrivateFields();
  if (response.error) {
    $('import-error').textContent = response.error;
    return input.focus();
  }
  navigate('home');
  ui.clearSearch();
  ui.notice(key ? 'Viewing key saved.' : 'Grant saved. Play the video from the beginning.');
};
$('watch').onsubmit = async event => {
  event.preventDefault();
  const sending = request('manual', {origin:context.origin, tabId:context.tabId,
    link:$('grant').value.trim(), key:$('key').value.trim(), remember:$('remember').checked});
  $('watch').reset();
  const result = await sending;
  if (result.error) return $('watch-error').textContent = result.error;
  navigate('home');
};

async function permissions() {
  const {detectionPaused} = await api.storage.local.get('detectionPaused');
  paused = !!detectionPaused;
  permitted = await hasWebsiteAccess();
  $('website-access').hidden = permitted;
  if (permitted) $('website-action').textContent = '';
  $('detection-note').textContent = paused ? 'Paused on all websites. Your keys and grants are unchanged.' :
    'VEIL checks visible videos locally on ' + (permitted ? 'all websites.' : 'sites your browser allows.');
  $('enable').hidden = !paused;
  $('disable').hidden = paused;
  if (model) paint(model);
}
async function detection(pause) {
  try {
    await api.storage.local.set({detectionPaused:pause});
    await permissions();
    $(pause ? 'enable' : 'disable').focus();
    ui.notice(pause ? 'Detection paused.' : 'Detection resumed. Reload the video page.');
  } catch { ui.notice('Check VEIL’s website access in your browser.'); }
}
$('disable').onclick = () => detection(true);
$('enable').onclick = () => detection(false);
$('allow-websites').onclick = async () => {
  // Request only on this explicit gesture, never as part of enrollment.
  try {
    const granted = await api.permissions.request({origins:websiteOrigins});
    await permissions();
    if (granted && permitted)
      ui.notice(paused ? 'Website access granted. Detection is still paused.' : 'Website access granted. Reload open video pages.');
    else $('website-action').textContent = 'Access was not granted. You can retry here.';
  } catch {
    $('website-action').textContent = 'Allow access in your browser’s extension settings, then reload the video page.';
  }
};
for (const event of [api.permissions.onAdded, api.permissions.onRemoved])
  event.addListener(() => void permissions());

(async () => {
  await permissions();
  const [tab] = await api.tabs.query({active:true, currentWindow:true});
  const origin = siteFor(tab?.url);
  context = {origin, tabId:tab?.id};
  if (origin && await siteEnabled(origin)) {
    try {
      const [scan] = await api.scripting.executeScript({
        target:{tabId:tab.id}, func:readEvidence, args:[await mediaConfig(VEIL_SURFACE,origin),origin],
      });
      context.signal = scan.result;
    } catch { /* Protected browser pages still allow vault use. */ }
  }
  await request('inspect', context);
  polling = setInterval(() => {
    if (!pending.size && !document.hidden) void request('state');
  }, 450);
})().catch(() => ui.notice('Could not read local settings. Reopen VEIL to retry.'));
