'use strict'
const $ = (id) => document.getElementById(id)
const sections = {
  overview: ['Overview', 'Destination health, library connections and recent activity.'],
  destinations: ['Destinations', 'Choose a delivery method and test its connection.'],
  integrations: ['Integrations', 'Scope import events and connect a library to Watch.'],
  jobs: ['Jobs', 'Read-only activity from this comparison app and the local worker.'],
  setup: ['Setup', 'Prepare delivery commands and export configuration for your worker.'],
}
const services = {
  local: {
    title: 'Local storage',
    summary: 'Signed HTTP · Original bytes',
    description:
      'Check the Watch player and signed storage for encrypted originals. Saving custom addresses only checks their format.',
    fields: 'watch storage ttl',
  },
  stream: {
    title: 'Cloudflare Stream',
    summary: 'Private video · Grid',
    description:
      'Check Stream read access with Cloudflare. This also sets the comparison app’s Stream connection. Uploads require edit access.',
    fields: 'account token',
  },
  s3: {
    title: 'S3 compatible',
    summary: 'Signed objects · Original bytes',
    description:
      'Use a dedicated private bucket with owner-only access. The check reads its ACL, policy and CORS rules. For Cloudflare R2, use the separate odrm s3 --r2-env CLI flow after checking public access.',
    fields: 'endpoint bucket region access_id access_secret watch',
    defaults: { region: 'us-east-1' },
  },
  mux: {
    title: 'Mux',
    summary: 'Signed video · Grid',
    description:
      'Check the token’s video permissions and parse the RSA signing key locally. A private delivery test is needed to confirm the key pair.',
    fields: 'token_id token_secret signing_id signing_pem',
  },
  peertube: {
    title: 'PeerTube',
    summary: 'Self-hosted video · Grid',
    experimental: true,
    description:
      'Verify ownership of a private channel. Exact recovery depends on the renditions your instance keeps. Use the CLI to test with a disposable clip.',
    fields: 'endpoint channel token',
  },
  queue: {
    title: 'Local queue',
    summary: 'Worker paths and retries',
    description:
      'Choose absolute POSIX paths as seen by the worker. Keep source files read-only and the owner folder private. Save here, then export queue.json in Setup.',
    fields: 'owner inbox store root attempts delay',
    defaults: { attempts: '5', delay: '30' },
  },
  jellyfin: {
    title: 'Jellyfin',
    summary: 'Watch plugin',
    description:
      'Check the Jellyfin server identity. The plugin reads a separate folder of signed links. Set up the plugin and read-only mount on your server.',
    fields: 'endpoint maps watch storage ttl',
  },
  companion: {
    title: 'Companion page',
    summary: 'Plex and other libraries',
    description:
      'Create a private HTML handoff to Watch. This works alongside your library as a separate link. A native playback plugin is not required.',
    fields: 'watch storage ttl',
    icon: 'companion',
  },
  sonarr: {
    title: 'Sonarr',
    summary: 'Series import or upgrade',
    description:
      'Only completed imports and upgrades with a matching series tag enter the queue. Set the root as seen by the worker.',
    fields: 'root labels endpoint token',
    hook: 'sonarr.sh',
    example: 'http://127.0.0.1:8989',
  },
  radarr: {
    title: 'Radarr',
    summary: 'Movie import or upgrade',
    description:
      'Only completed imports and upgrades with a matching movie tag enter the queue. Set the root as seen by the worker.',
    fields: 'root labels endpoint token',
    hook: 'radarr.sh',
    example: 'http://127.0.0.1:7878',
  },
  sabnzbd: {
    title: 'SABnzbd',
    summary: 'Standalone completion',
    description:
      'For successful, standalone completions. If Sonarr or Radarr imports these files, configure its import hook instead.',
    icon: 'download',
    fields: 'root labels standalone endpoint token',
    hook: 'sabnzbd.sh',
    example: 'http://127.0.0.1:8080',
  },
  nzbget: {
    title: 'NZBGet',
    summary: 'Standalone completion',
    description:
      'For successful, standalone completions. If Sonarr or Radarr imports these files, configure its import hook instead.',
    icon: 'download',
    fields: 'root labels standalone endpoint username password',
    hook: 'nzbget/odrm.sh',
    example: 'http://127.0.0.1:6789',
  },
}
const destinations = ['local', 'stream', 's3', 'mux', 'peertube']
const kinds = Object.keys(services)
const integrations = kinds.filter((k) => !destinations.includes(k))
const labels = {
  watch: ['Watch origin', 'https://watch.example.org'],
  storage: ['Signed storage origin', 'https://storage.example.org'],
  ttl: ['Link lifetime in seconds', '3600'],
  account: ['Account ID', '32 hexadecimal characters'],
  token: ['API token', 'Enter a token'],
  endpoint: ['Server origin', 'https://media.example.org'],
  bucket: ['Bucket name', 'private-video'],
  region: ['Region', 'us-east-1'],
  access_id: ['Access key ID', 'Bucket-scoped ID'],
  access_secret: ['Secret access key', 'Bucket-scoped secret'],
  token_id: ['Token ID', 'Video access token ID'],
  token_secret: ['Token secret', 'Video access token secret'],
  signing_id: ['Signing key ID', 'Playback signing ID'],
  signing_pem: ['Signing private key', 'Base64-encoded PEM'],
  channel: ['Channel ID', 'Numeric channel ID'],
  owner: ['Owner directory', '/private/odrm/owner'],
  inbox: ['Job inbox', '/srv/odrm/inbox'],
  store: ['Encrypted objects', '/srv/odrm/objects'],
  root: ['Media root', '/media/library'],
  attempts: ['Maximum attempts', '5'],
  delay: ['First retry delay in seconds', '30'],
  maps: ['Private map directory', '/private/odrm/maps'],
  labels: ['Allowed tags', 'odrm, archive'],
  username: ['RPC username', 'Enter a username'],
  password: ['RPC password', 'Enter a password'],
}
const secrets = new Set([
  'account',
  'username',
  'password',
  'access_id',
  'access_secret',
  'token_id',
  'token_secret',
  'signing_id',
  'signing_pem',
  'token',
])
const statusText = {
  configured: 'Configured',
  none: 'Not configured',
  verified: 'Verified',
  rule: 'Rule checked',
  error: 'Needs attention',
  locked: 'Saved · Locked',
}
const where = (k) => (destinations.includes(k) ? 'destinations' : 'integrations')
const route = (k) => `#${where(k)}/${k}`
const sessionDefault = 'odrm-admin-default-1'
const storageKey = (k) =>
  k === 'stream' ? MovieCrypto.connectionFormat : `${MovieCrypto.adminFormat}/${k}`
const filename = (k) => (k === 'stream' ? 'stream-connection.odrmstream' : `${k}.odrmprofile`)
const queueMessages = {
  unconfigured: 'Connect the local queue to see worker jobs here.',
  remote: 'View the POSIX worker with the CLI on its host.',
  unsafe: 'Use physical directories and restrict owner access to mode 0700.',
  waiting: 'Waiting for a worker database. Export queue.json in Setup and start the worker.',
  busy: 'The worker is updating its database. Refresh in a moment.',
  invalid: 'The job table has an unexpected format. Check your worker version.',
  unreadable: 'Check the local path and read permissions, then refresh.',
  available: 'Queue snapshot ready.',
}
const reasons = {
  connection: 'Recheck Cloudflare Stream in Destinations.',
  check: 'Open the comparison to review the failure.',
  filesystem: 'Check storage space and worker permissions.',
  'source-or-authentication': 'Check the source file, private key and ciphertext before retrying.',
  worker: 'Inspect the worker on its host.',
}
// All values, including service and folder names, are text unless produced by this tag.
class Markup {
  constructor(value) {
    this.value = value
  }
}
function escape(value) {
  if (value instanceof Markup) return value.value
  if (Array.isArray(value)) return value.map(escape).join('')
  return String(value ?? '').replace(
    /[&<>"']/g,
    (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[x],
  )
}
const h = (parts, ...values) =>
  new Markup(parts.reduce((all, p, i) => all + (i ? escape(values[i - 1]) : '') + p, ''))
const put = (el, markup) => {
  el.innerHTML = escape(markup)
}
const icon = (id) => h`<svg aria-hidden="true"><use href="/admin/icons.svg#${id}"/></svg>`
const tile = (k) => h`<span class="tile ${k}">${icon(services[k]?.icon || k)}</span>`
const badge = (name, tone = '') => h`<span class="badge ${tone}">${name}</span>`
const button = (action, name, style = '', glyph = '') =>
  h`<button type="button" class="${style}" data-action="${action}">${glyph ? icon(glyph) : ''}${name}</button>`
const link = (hash, name, glyph = 'go') =>
  h`<a class="textlink" href="#${hash}">${name}${icon(glyph)}</a>`
const state = (k) => snapshot.profiles[k]
const saved = (k) => {
  try {
    return parseProfile(k, localStorage.getItem(storageKey(k)))
  } catch {
    return null
  }
}
const status = (k) => (!state(k).configured && saved(k) ? 'locked' : state(k).status)
const label = (k) => badge(statusText[status(k)], status(k))
const dateTime = (time) =>
  new Date(time * 1000).toLocaleString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    month: 'short',
    day: 'numeric',
  })
const pending = () =>
  ['running', 'pending', 'retry'].reduce(
    (n, s) => n + (activity.queue.totals[s] || 0),
    activity.queue.inbox,
  )
let snapshot,
  activity,
  csrf,
  section = 'overview',
  selected = 'local',
  preferred = 'local',
  working = false,
  dirty = false,
  editing = false
let apiLive = false
class Feedback extends Error {}
function notice(message = '', bad = false) {
  const n = $('notice')
  n.classList.toggle('error', bad)
  n.textContent = message
  if (message && n.getBoundingClientRect().top < 0) n.scrollIntoView({ block: 'nearest' })
}
function parseProfile(k, raw) {
  if (!raw || raw.length > 65536) throw new Feedback('Choose a valid encrypted backup.')
  const record = JSON.parse(raw),
    stream = k === 'stream'
  if (
    record?.format !== (stream ? MovieCrypto.connectionFormat : MovieCrypto.adminFormat) ||
    (!stream && record.kind !== k) ||
    typeof record.salt !== 'string' ||
    !/^[a-f0-9]{32}$/.test(record.salt) ||
    typeof record.iv !== 'string' ||
    !/^[a-f0-9]{24}$/.test(record.iv) ||
    typeof record.sealed !== 'string' ||
    record.sealed.length < 32 ||
    record.sealed.length > (stream ? 3072 : 60000) ||
    record.sealed.length % 2 ||
    !/^[a-f0-9]+$/.test(record.sealed)
  )
    throw new Feedback('Choose a backup for this connection.')
  const { format, salt, iv, sealed } = record
  return stream ? { format, salt, iv, sealed } : { format, kind: k, salt, iv, sealed }
}
function download(name, content) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(content, null, 2)], { type: 'application/octet-stream' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}
async function request(action, extra = {}) {
  const response = await fetch('/api/admin', {
    method: 'POST',
    cache: 'no-store',
    redirect: 'error',
    headers: { 'Content-Type': 'application/json', 'X-ODRM': csrf },
    body: JSON.stringify({ action, revision: snapshot?.revision, ...extra }),
  })
  const data = await response.json()
  if (!response.ok) throw new Feedback(data.error || 'Check your settings and try again.')
  return data
}
async function refresh() {
  const response = await fetch('/api/config', { cache: 'no-store', redirect: 'error' })
  const config = await response.json()
  if (!response.ok || !config.admin) throw new Feedback('Open Admin in the local desktop app.')
  csrf = config.csrf
  const view = await request('status')
  const jobs = await request('jobs')
  snapshot = view
  activity = jobs
  try {
    const k = localStorage.getItem(sessionDefault)
    if (destinations.includes(k)) preferred = k
  } catch {}
  apiLive = true
}
function setDefault(k) {
  if (!destinations.includes(k) || !state(k).configured || state(k).status === 'error')
    throw new Feedback('Verify this destination before selecting it.')
  try {
    localStorage.setItem(sessionDefault, k)
  } catch {
    throw new Feedback('Allow site storage to change your default.')
  }
  preferred = k
}

function listing(k) {
  const svc = services[k]
  return h`<a class="profile" href="${route(k)}" ${section === where(k) && selected === k ? h`aria-current="page"` : ''}>
 ${tile(k)}<span class="profileText"><strong>${svc.title}${k === preferred ? h`<small class="preferred">Default</small>` : ''}</strong><span>${svc.summary}</span></span>
 ${label(k)}${icon('next')}</a>`
}
function heading(title, right = '') {
  return h`<div class="panelHead"><h2>${title}</h2>${right}</div>`
}
function metric(id, number, title, subtitle, hash) {
  return h`<a class="metric" href="#${hash}"><div>${icon(id)}<span>${title}</span>${icon('next')}</div><strong>${number}</strong><span>${subtitle}</span></a>`
}
function overview() {
  const usable = (list) => list.filter((k) => state(k).configured).length
  const issues = kinds.filter((k) => state(k).status === 'error')
  const { queue } = activity
  const active = activity.comparisons.filter((j) => j.state === 'working').length
  const configured = integrations.filter((k) => state(k).configured || saved(k))
  return h`${issues.length ? h`<div class="alert">${icon('warning')}<span>${issues.length} ${issues.length === 1 ? 'connection needs' : 'connections need'} attention</span>${link(where(issues[0]) + '/' + issues[0], 'Review')}</div>` : ''}
 <div class="metrics">
 ${metric('destinations', services[preferred].title, 'Default destination', state(preferred).configured ? 'Used for new delivery setups' : 'Reconnect to use this default', 'destinations/' + preferred)}
 ${metric('integrations', usable(integrations), 'Integrations', configured.length ? 'Configured in this session' : 'No services connected', 'integrations')}
 ${metric('jobs', queue.state === 'available' ? pending() + active : active, queue.state === 'available' ? 'Open jobs' : 'Active comparisons', queue.state === 'available' ? `${queue.totals.failed || 0} failed · ${queue.inbox} in inbox` : queue.state === 'unconfigured' ? 'Local queue not configured' : 'Check worker status', 'jobs')}
 </div>
 <div class="columns"><section class="panel">${heading('Destinations', link('destinations', 'Manage'))}${destinations.map(listing)}</section>
 <div class="stack"><section class="panel">${heading('Integrations', link('integrations', 'Manage'))}
 ${configured.length ? configured.slice(0, 3).map(listing) : h`<div class="empty">${tile('integrations')}<div><h3>Connect a media library</h3><p>Send completed imports to your local queue or open Jellyfin titles in Watch.</p><a class="button" href="#integrations/queue">${icon('plus')}Set up integration</a></div></div>`}</section>
 <section class="panel">${heading('Recent jobs', link('jobs', 'View all'))}${jobsContent(true)}</section></div></div>
 <div class="footnote">${icon('security')}<p>Connections stay in memory until restart. To keep one, save an encrypted copy in this browser.</p></div>`
}
function jobsContent(short = false) {
  const { queue, comparisons } = activity
  const rows = [...comparisons, ...queue.items].slice(0, short ? 3 : undefined)
  if (!rows.length)
    return h`<div class="empty">${tile('jobs')}<div><h3>No recent jobs</h3><p>${queue.state === 'available' ? 'Completed imports and comparisons appear here.' : queueMessages[queue.state]}</p>${short ? '' : link('integrations/queue', 'Queue settings')}</div></div>`
  return h`<ul class="joblist">${rows.map((j) => {
    const source =
      services[j.source]?.title ||
      { comparison: 'Local comparison', manual: 'Manual import' }[j.source] ||
      'Worker'
    const details =
      j.attempts !== undefined
        ? `${j.attempts} ${j.attempts === 1 ? 'attempt' : 'attempts'}${j.due ? ' · Next retry ' + dateTime(j.due) : ''}`
        : `${j.progress}%`
    const issue = reasons[j.issue]
    const ok = ['ready', 'completed'].includes(j.state) && !issue
    return h`<li>${icon(ok ? 'check' : issue ? 'warning' : 'time')}<div><strong>${source}</strong> <code>${j.id}</code><p>${details}</p>${issue ? h`<p class="problem">${issue}</p>` : ''}</div>${badge(j.issue === 'connection' ? 'Declined' : j.state, ok ? 'verified' : issue ? 'error' : 'rule')}</li>`
  })}</ul>`
}
function counts() {
  const q = activity.queue
  return h`<p>${queueMessages[q.state]}</p>
 <div class="counts">${[
   ['Inbox', q.inbox],
   ['Pending', q.totals.pending],
   ['Running', q.totals.running],
   ['Retry', q.totals.retry],
   ['Failed', q.totals.failed],
   ['Completed', q.totals.completed],
   ['Skipped', q.totals.skipped],
 ].map(
   ([name, value]) =>
     h`<div><strong>${name === 'Inbox' || q.state === 'available' ? value || 0 : '—'}</strong><span>${name}</span></div>`,
 )}</div>`
}
function jobs() {
  return h`<section class="panel">
 ${heading('Worker status', link('integrations/queue', 'Queue settings'))}
 <div class="body">
 <div id="counts">${counts()}</div>
 <label class="checkbox poll"><input type="checkbox" id="automatic" ${automatic ? h`checked` : ''}>Refresh local jobs every 5 seconds</label>
 </div></section>
 <section class="panel">${heading('Comparisons and latest 50 imports', button('diagnostics', 'Diagnostics', '', 'download'))}
 <div id="latestJobs">${jobsContent()}</div>
 </section>
 <p class="footnote">Diagnostics include counts and check results only. To retry a failed import, fix the cause, find its full ID with <code>odrm queue --config queue.json status</code> and use <code>retry JOB_ID</code> on the worker.</p>`
}

let automatic = true,
  reading = false
async function pollJobs() {
  if (working || reading || !apiLive || !automatic || section !== 'jobs' || document.hidden) return
  const panel = $('latestJobs')
  reading = true
  try {
    const current = await request('jobs')
    if (panel !== $('latestJobs') || working || !automatic) return
    if (JSON.stringify(current) !== JSON.stringify(activity)) {
      activity = current
      put($('counts'), counts())
      put(panel, jobsContent())
    }
  } catch {
    if (panel !== $('latestJobs') || working) return
    automatic = false
    $('automatic').checked = false
    notice('Automatic refresh stopped. Refresh Admin to reconnect.', true)
  } finally {
    reading = false
  }
}
setInterval(pollJobs, 5000)

function field(k, key, values) {
  const svc = services[k],
    optional = svc.hook && ['endpoint', 'token', 'username', 'password'].includes(key)
  if (key === 'standalone')
    return h`<label class="checkbox wide"><input type="checkbox" name="standalone" required ${values.standalone ? h`checked` : ''}>These files have no downstream importer.</label>`
  const secret = secrets.has(key)
  const numeric = ['ttl', 'attempts', 'delay', 'channel'].includes(key)
  let [name, placeholder] = labels[key]
  if (key === 'root' && k === 'queue') name = 'Manual import root'
  if (key === 'endpoint' && svc.example) placeholder = svc.example
  if (key === 'token' && svc.hook) name = 'API key'
  if (key === 'token' && k === 'peertube') name = 'Access token'
  if (key === 'labels' && svc.fields.includes('standalone')) name = 'Allowed categories'
  if (key === 'endpoint' && k === 's3') name = 'S3 endpoint'
  const full = ['endpoint', 'signing_pem', 'maps'].includes(key) || k === 'stream'
  return h`<label class="${full ? 'wide' : ''}"><span>${name}</span>
 <input name="${key}" type="${secret ? 'password' : 'text'}" ${optional ? '' : h`required`} ${numeric ? h`inputmode="numeric" pattern="[1-9][0-9]*"` : ''}
 autocapitalize="off" autocomplete="${secret ? 'new-password' : 'off'}" spellcheck="false" placeholder="${placeholder}" value="${secret ? '' : values[key] || ''}"></label>`
}
function form(k) {
  const svc = services[k],
    details = state(k).fields
  const fields = svc.fields.split(' ')
  const initial = { ...state('local').fields, ...svc.defaults, ...details }
  return h`<form id="profile" autocomplete="off">
 <div class="fields">${fields.map((key) => h`${key === 'endpoint' && svc.hook ? h`<div class="wide subheading"><h3>Server check <small>Optional</small></h3><p>Leave these fields empty to test just the event rule.${k === 'sabnzbd' ? ' A server check also looks for sabnzbd.sh.' : ''}</p></div>` : ''}${field(k, key, initial)}`)}</div>
 <div class="remember"><label class="checkbox"><input type="checkbox" id="remember">Save an encrypted copy in this browser</label>
 <p>Session only by default. Saving a copy requires a passphrase.</p></div>
 <div class="actions">${button('test', k === 'queue' ? 'Test paths' : 'Test settings', '', 'activity')}
 <button type="submit" class="primary">${k === 'queue' || k === 'local' || k === 'companion' ? 'Save settings' : svc.hook ? 'Check & save' : 'Verify & connect'}</button>${state(k).configured ? button('cancelEdit', 'Cancel', 'quiet') : ''}</div>
 <p class="formNote" role="status" id="formNote"></p>
 </form>`
}
function editor() {
  const k = selected,
    svc = services[k],
    current = state(k),
    stored = !!saved(k)
  const options = section === 'destinations' ? destinations : integrations
  const env = k === 'stream' && current.source === 'environment'
  const display = Object.entries(current.fields).filter(([key, v]) => v && key !== 'standalone')
  return h`<div class="split"><label class="mobileProfiles">${section === 'destinations' ? 'Destination' : 'Integration'}<select id="mobileChoice"> ${options.map((t) => h`<option value="${t}" ${selected === t ? h`selected` : ''}>${services[t].title} · ${statusText[status(t)]}</option>`)}</select></label><section class="panel choices" aria-label="${sections[section][0]}">${options.map(listing)}</section>
 <div class="stack"><section class="panel editor" aria-labelledby="editTitle">
 <div class="editorTop"><div class="profileTitle">${tile(k)}<div><h2 id="editTitle">${svc.title}</h2><div class="meta">${badge(svc.experimental ? 'Experimental' : 'Supported', svc.experimental ? 'warn' : 'support')}${label(k)}${preferred === k ? badge('Default', 'default') : ''}</div></div></div>
 <p>${current.desktop ? 'Watch and signed storage start with this app and stop when you quit. Both are available only on this computer.' : svc.description}</p></div>
 ${
   current.configured
     ? h`<div class="current">
 ${k === 'stream' ? h`<p><strong>${env ? 'Environment' : 'Session'}</strong> · Account ending in ${current.hint}</p>` : ''}
 ${!editing && display.length ? h`<dl>${display.map(([key, v]) => h`<div><dt>${key === 'labels' && svc.fields.includes('standalone') ? 'Categories' : labels[key][0]}</dt><dd>${v}</dd></div>`)}</dl>` : ''}
 ${current.desktop?.alternate ? h`<p>A default port was busy. Use the addresses above for this session. Links depend on both addresses.</p>` : ''}
 ${current.note ? h`<p class="${current.status === 'error' ? 'problem' : ''}">${current.note}</p>` : ''}
 ${current.checked ? h`<small>Last checked ${dateTime(current.checked)}</small>` : ''}
 ${
   !editing
     ? h`<div class="actions">${button('recheck', svc.hook && !current.fields.endpoint ? 'Check rule' : k === 'queue' ? 'Check paths' : 'Check connection', '', 'activity')}${button('edit', k === 'stream' ? 'Change token' : 'Edit settings')}
 ${destinations.includes(k) && preferred !== k && current.status !== 'error' ? button('default', 'Set as default', 'quiet') : ''}
 ${!env ? button('clear', k === 'local' ? 'Reset defaults' : 'Clear session', 'quiet danger') : ''}</div>`
     : ''
 }
 </div>`
     : ''
 }
 ${editing || !current.configured ? form(k) : h`<div class="shortcut">${current.desktop && current.status === 'verified' ? h`<a class="textlink" href="${current.fields.watch}/" target="_blank" rel="noopener noreferrer">Open Watch${icon('go')}</a>` : ''}${link('setup/' + k, 'Open setup instructions')}</div>`}
 </section>
 <section class="panel vault">${heading('Encrypted backup', icon('lock'))}
 <div class="body"><p>${stored ? 'This browser holds an encrypted copy. Unlock it to replace the session settings.' : 'Keep an encrypted copy to reuse the settings on another device or after a restart.'}</p>
 <div class="actions">${stored ? button('unlock', 'Unlock & check') : ''}${stored ? button('download', 'Download', '', 'download') : ''}${button('import', 'Import backup')}${stored ? button('forget', 'Forget copy', 'quiet danger') : ''}</div>
 <input type="file" id="backup" hidden accept="${k === 'stream' ? '.odrmstream' : '.odrmprofile'}"></div>
 </section></div></div>`
}

function quoted(value) {
  return "'" + String(value).replaceAll("'", "'\\''") + "'"
}
function commands(title, lines) {
  return h`<div class="command"><div><h3>${title}</h3>${button('copy', 'Copy', 'quiet', 'copy')}</div><pre tabindex="0"><code>${lines.join('\n')}</code></pre></div>`
}
function delivery(k) {
  const { watch, storage, ttl, maps } = state(k).fields
  const encode = 'odrm encode input.mp4 --store objects --key-out movie.odrk'
  const target = `--watch ${quoted(watch)} --storage ${quoted(storage)} --ttl ${ttl}`
  if (k === 'local')
    return h`${state(k).desktop
      ? h`<p>Install the VEIL CLI separately. Use <code>${state(k).desktop.folder}</code> as the working directory. The app already created <code>objects</code> and <code>signing.key</code>. Keep the signing key private.</p>
 <p>Use a fresh input and output names. These links work only on this computer while the app is running at the same addresses.</p>`
      : h`<p>Use the signing key and objects folder of your deployed store. Watch must trust that origin. A fresh store needs a signing key from <code>odrm init-signer --out signing.key</code>.</p>`}
 ${commands('Encode and issue a separate-key link', ['umask 077', encode + ' &&', `odrm share --key movie.odrk --signing-key signing.key ${target} --out watch.link`])}
 <p>Send the link and viewing key separately. Expiry cannot revoke downloaded copies.</p>`
  if (k === 'queue' || services[k].hook) {
    const hook = services[k].hook
    return h`${
      hook
        ? h`<p>Choose <code>${hook}</code> for ${services[k].fields.includes('standalone') ? 'successful standalone post-processing' : 'successful imports and upgrades'}. Set <code>ODRM_BIN</code> to the absolute path of <code>odrm-submit</code> and <code>ODRM_QUEUE_CONFIG</code> to the exported configuration path in that service.</p>
  ${commands('Build the isolated submission scripts', ['python deploy/hooks.py build/odrm-hooks'])}`
        : ''
    }
  ${
    state('queue').configured
      ? h`<p>Place queue.json on the worker. Create the private owner directory with mode 0700. Keep the input roots read-only, with a writable inbox and separate output.</p>
  ${commands('Check status and start the worker', ['odrm queue --config queue.json status', 'odrm queue --config queue.json work --follow'])}`
      : link('integrations/queue', 'Configure the queue')
  }`
  }
  const library = `odrm library library/input.mp4 --store objects --key movie.odrk --signing-key signing.key ${target}`
  if (k === 'jellyfin')
    return h`<p>Use the original at library/input.mp4. Install the Watch plugin separately. Map the private directory read-only into Jellyfin as <code>/odrm-maps</code>. Replace the example library path with the path inside Jellyfin.</p>
 ${commands('Plugin environment', [`ODRM_MAP_DIR=/odrm-maps`, `ODRM_WATCH_ORIGIN=${watch}`, `ODRM_STORAGE_ORIGIN=${storage}`])}
 ${commands('Map an encoded item', [`${library} --maps ${quoted(maps)} --as-path '/media/input.mp4'`])}`
  if (k === 'companion')
    return h`<p>Keep the handoff outside the source library. Put the original at library/input.mp4 and use the matching movie key and store signing key.</p>${commands('Create a private page for an encoded item', [`${library} --companion open.html`])}`
  if (!matchesBackup(k))
    return h`<p>For CLI delivery, save an encrypted copy as you connect or unlock the saved copy you want to use. This ensures the download matches the current connection.</p>${link('destinations/' + k, 'Review connection')}`
  const file = filename(k)
  const settings = `--settings ${file}`
  return h`<p>Put <code>${file}</code> in a private folder with input.mp4. The CLI asks for the passphrase in your terminal. Upload commands can incur provider charges.</p>
 <div class="actions">${button('download', 'Download encrypted profile', '', 'download')}</div>
 ${
   k === 's3'
     ? h`${commands('Encrypt the original', ['umask 077', encode])}
 <p>Replace <code>OBJECT_ID</code> with the ID from the encoder. Use the Watch build that trusts this bucket origin. If the upload result is unclear, check with <code>--existing</code> first.</p>
 ${commands('Upload and verify signed playback', [`odrm s3 objects/OBJECT_ID.odrb ${settings} --key movie.odrk --watch ${quoted(watch)} --upload --out watch.link`])}`
     : h`${commands('Build the Grid carrier', ['umask 077', 'python -m destinations grid input.mp4 --out grid.mp4 --proof owner.odrg'])}
 ${commands('Upload one private carrier', [`python -m destinations publish grid.mp4 --proof owner.odrg --receipt receipt.json ${settings} --confirm-private-upload`])}
 ${commands('Verify the recovered original', [`python -m destinations recover --proof owner.odrg --receipt receipt.json ${settings} --out restored.mp4`])}
 <p>Keep owner.odrg private. Preserve the receipt and check the existing asset before retrying an upload.</p>`
 }`
}
function setup() {
  const k = selected,
    current = state(k)
  const hooks = integrations.filter((t) => services[t].hook && state(t).configured)
  return h`<div class="setupGrid">
 <section class="panel">${heading('Setup instructions')}
 <div class="body guide">
 <label>Profile<select id="setupKind">${[destinations, integrations].map((options) => h`<optgroup label="${sections[where(options[0])][0]}">${options.map((t) => h`<option value="${t}" ${k === t ? h`selected` : ''}>${services[t].title}${preferred === t ? ' · Default' : ''}</option>`)}</optgroup>`)}</select></label>
 ${current.configured && current.status !== 'error' ? delivery(k) : h`<p>${current.status === 'error' ? current.note : `Connect or unlock ${services[k].title} to prepare its configuration.`}</p>`}
 ${link(where(k) + '/' + k, 'Open settings')}</div></section>
 <div class="stack"><section class="panel">${heading('Import queue')}
 <div class="body guide"><p>${state('queue').configured ? `Includes manual imports${hooks.length ? ' and ' + hooks.map((t) => services[t].title).join(', ') : ''}. The file includes paths and scope rules. Keep it private.` : 'Configure the worker and any import rules first.'}</p>
 ${state('queue').configured ? button('export', 'Export queue.json', '', 'download') : ''}
 ${link('integrations/queue', 'Queue settings')}</div></section>
 <section class="panel">${heading('Before running')}<div class="body guide">
 <p>These examples use the VEIL CLI in a POSIX shell. Grid and hook commands require the source checkout. Start in a private working directory with fresh output names.</p>
 <p>Copying commands does not run them. The default only selects the initial setup. The comparison button always targets Cloudflare Stream.</p>
 </div></section></div>
 </div>`
}
function currentRoute() {
  const [name, k] = location.hash.slice(1).split('/')
  const chosen = Object.hasOwn(sections, name) ? name : 'overview'
  const focus =
    chosen === 'setup'
      ? kinds.includes(k)
        ? k
        : preferred
      : chosen === 'integrations'
        ? integrations.includes(k)
          ? k
          : 'queue'
        : destinations.includes(k)
          ? k
          : preferred
  return [chosen, focus]
}
function render() {
  ;[section, selected] = currentRoute()
  // Keep the selected editor visible when clearing a former default.
  if (section === 'destinations' || section === 'integrations') {
    history.replaceState(null, '', route(selected))
  }
  document.title = `${sections[section][0]} · VEIL Admin`
  $('title').textContent = sections[section][0]
  $('summary').textContent = sections[section][1]
  put(
    $('navigation'),
    h`${Object.entries(sections).map(([key, [title]]) => h`<a href="#${key}" ${section === key ? h`aria-current="page"` : ''}>${icon(key)}${title}</a>`)}`,
  )
  put(
    $('content'),
    section === 'overview'
      ? overview()
      : section === 'jobs'
        ? jobs()
        : section === 'setup'
          ? setup()
          : editor(),
  )
  dirty = false
}

function matchesBackup(k) {
  const record = saved(k),
    instance = state(k).instance
  try {
    return !!(
      instance &&
      record &&
      localStorage.getItem(storageKey(k) + '.session') === `${instance}.${record.salt}.${record.iv}`
    )
  } catch {
    return false
  }
}
function ask(title, info, yes, mode = '') {
  const dialog = $('prompt')
  $('prompt-title').textContent = title
  $('prompt-info').textContent = info
  $('prompt-error').textContent = ''
  $('continue').textContent = yes
  $('answer').reset()
  const entry = (name, caption) =>
    h`<label>${caption}<input name="${name}" type="password" autocomplete="new-password" required></label>`
  put(
    $('questions'),
    h`${mode ? entry('password', 'Passphrase') : ''}${mode === 'new' ? entry('again', 'Confirm passphrase') : ''}`,
  )
  return new Promise((resolve) => {
    let result = null
    dialog.onclose = () => {
      put($('questions'), '')
      resolve(result)
    }
    $('cancel').onclick = () => dialog.close()
    $('answer').onsubmit = (e) => {
      e.preventDefault()
      const fields = $('answer').elements
      if (
        mode === 'new' &&
        (fields.password.value.trim().length < 12 || fields.password.value !== fields.again.value)
      ) {
        $('prompt-error').textContent = 'Enter the same passphrase twice, at least 12 characters long.'
        return
      }
      result = mode ? fields.password.value : true
      dialog.close()
    }
    dialog.showModal()
    ;($('questions').querySelector('input') || $('cancel')).focus()
  })
}
async function openRecord(k, record, imported = false) {
  const pw = await ask(
    imported ? 'Open encrypted backup' : 'Unlock ' + services[k].title,
    imported
      ? 'Review the decrypted settings before connecting.'
      : 'The app will verify this profile again. Your passphrase stays in this browser.',
    imported ? 'Review settings' : 'Unlock & check',
    'unlock',
  )
  if (!pw) return null
  try {
    const values = await (k === 'stream'
      ? MovieCrypto.openConnection(record, pw)
      : MovieCrypto.openProfile(k, record, pw))
    const allowed = services[k].fields.split(' ')
    if (
      !values ||
      typeof values !== 'object' ||
      Array.isArray(values) ||
      Object.keys(values).some(
        (f) =>
          !allowed.includes(f) ||
          (f === 'standalone' ? values[f] !== true : typeof values[f] !== 'string'),
      )
    )
      throw Error()
    return values
  } catch {
    throw new Feedback('Could not unlock this backup. Check its type and passphrase.')
  }
}
async function save(k, values, store, record = null) {
  const prior = saved(k)
  if (record && JSON.stringify(record) !== JSON.stringify(prior))
    throw new Feedback('This backup changed in another tab. Reopen it before continuing.')
  if (store) {
    const pw = await ask(
      'Save encrypted settings',
      `${prior ? 'This replaces the previous backup after verification. ' : ''}Choose a passphrase of at least 12 characters. Keep it separately. There is no password reset.`,
      'Encrypt & save',
      'new',
    )
    if (!pw) return
    try {
      record = await (k === 'stream'
        ? MovieCrypto.sealConnection(values.account, values.token, pw)
        : MovieCrypto.sealProfile(k, values, pw))
    } catch {
      throw new Feedback(
        'Encryption failed. Check browser support and the profile size. No settings were changed.',
      )
    }
  }
  feedback('Checking settings…')
  snapshot = await request('save', { kind: k, fields: values })
  let failed = false
  if (record)
    try {
      if (JSON.stringify(prior) !== JSON.stringify(saved(k))) throw Error()
      if (store) localStorage.setItem(storageKey(k), JSON.stringify(record))
      localStorage.setItem(
        storageKey(k) + '.session',
        `${state(k).instance}.${record.salt}.${record.iv}`,
      )
    } catch {
      failed = true
    }
  editing = false
  render()
  notice(
    failed
      ? 'Settings applied to this session. Check browser storage or changes in another tab before saving an encrypted copy.'
      : store
        ? 'Session updated and encrypted backup saved.'
        : record
          ? 'Backup unlocked and settings checked.'
          : 'Settings applied for this session.',
    failed,
  )
  if (k === 'queue') await reloadJobs()
}
function feedback(message, bad = false) {
  const node = $('formNote')
  if (!node) return notice(message, bad)
  node.textContent = message
  node.classList.toggle('problem', bad)
  if (node.getBoundingClientRect().bottom > innerHeight) node.scrollIntoView({ block: 'nearest' })
}
async function confirmLeave() {
  return (
    !dirty ||
    (await ask(
      'Discard changes?',
      'Your edits have not been saved. The active profile will remain unchanged.',
      'Discard changes',
    ))
  )
}
async function run(task) {
  if (working) return
  working = true
  $('content').setAttribute('aria-busy', 'true')
  $('refresh').disabled = true
  notice()
  try {
    await task()
  } catch (error) {
    feedback(
      error instanceof Feedback
        ? error.message
        : 'Could not finish this action. Refresh Admin and check the session before retrying.',
      true,
    )
  } finally {
    if ($('profile')) $('profile').inert = false
    $('content').removeAttribute('aria-busy')
    working = false
    $('refresh').disabled = false
  }
}
async function reloadJobs() {
  activity = await request('jobs')
  if (section === 'jobs' || section === 'overview') render()
}
async function navigate(hash) {
  if (!(await confirmLeave())) return
  editing = false
  history.replaceState(null, '', hash)
  render()
  if (section === 'jobs' || section === 'overview') await reloadJobs()
  $('main').focus({ preventScroll: true })
  window.scrollTo(0, 0)
}
async function handle(action, target) {
  const k = selected,
    name = services[k].title,
    formEl = $('profile')
  if (action === 'test' || action === 'save') {
    if (!formEl.reportValidity()) return
    formEl.inert = true
    const values = {}
    for (const key of services[k].fields.split(' ')) {
      const input = formEl.elements.namedItem(key)
      values[key] =
        input.type === 'checkbox' ? input.checked : key === 'password' ? input.value : input.value.trim()
    }
    if (k === 'stream') values.account = values.account.toLowerCase()
    if (action === 'save') return save(k, values, $('remember').checked)
    feedback('Testing settings…')
    const result = await request('test', { kind: k, fields: values })
    feedback(result.note + ' No settings changed.')
    return
  }
  if (action === 'recheck') {
    notice('Checking ' + name + '…')
    snapshot = await request('recheck', { kind: k })
    render()
    const profile = state(k)
    notice(profile.note, profile.status === 'error')
    if (k === 'queue') await reloadJobs()
  } else if (action === 'default') {
    setDefault(k)
    render()
    notice(`${name} is the default in Setup. Upload to Stream still uses Cloudflare.`)
  } else if (action === 'edit' || action === 'cancelEdit') {
    if (!(await confirmLeave())) return
    editing = action === 'edit'
    render()
    if (editing) $('profile').querySelector('input').focus()
  } else if (action === 'clear') {
    if (
      !(await ask(
        k === 'local' ? 'Reset local storage?' : `Clear ${name}?`,
        k === 'local'
          ? 'Restore the local addresses selected at startup. Stored objects and keys stay unchanged.'
          : 'Remove the session settings only. Encrypted backups, jobs and remote services stay unchanged.' +
              (k === 'stream' ? ' Any environment binding becomes active again.' : ''),
        k === 'local' ? 'Reset' : 'Clear session',
      ))
    )
      return
    snapshot = await request('clear', { kind: k })
    editing = false
    if (preferred === k && !state(k).configured) {
      preferred = 'local'
      try {
        localStorage.removeItem(sessionDefault)
      } catch {}
    }
    render()
    notice(k === 'local' ? 'Local addresses reset.' : 'Session settings cleared.')
    if (k === 'queue') await reloadJobs()
  } else if (action === 'unlock') {
    if (!(await confirmLeave())) return
    const record = saved(k)
    const values = await openRecord(k, record)
    if (values) await save(k, values, false, record)
  } else if (action === 'forget') {
    if (
      !(await confirmLeave()) ||
      !(await ask(
        'Forget encrypted backup?',
        'Remove this browser’s copy only. The active session and any files you downloaded are unchanged.',
        'Forget backup',
      ))
    )
      return
    localStorage.removeItem(storageKey(k))
    localStorage.removeItem(storageKey(k) + '.session')
    editing = false
    render()
    notice('Encrypted copy removed from this browser.')
  } else if (action === 'download') {
    const record = saved(k)
    if (!record || (section === 'setup' && !matchesBackup(k)))
      throw new Feedback('Unlock the backup again before downloading.')
    download(filename(k), record)
    notice('Encrypted backup downloaded. Keep the passphrase separately.')
  } else if (action === 'import') $('backup').click()
  else if (action === 'export') {
    const doc = await request('export')
    download('queue.json', doc)
    notice('Queue configuration exported. Only paths, scopes and retry settings are included.')
  } else if (action === 'copy') {
    const value = target.closest('.command').querySelector('code').textContent
    try {
      await navigator.clipboard.writeText(value)
      notice('Copied to clipboard. Nothing has run.')
    } catch {
      throw new Feedback('Select the command and copy it manually.')
    }
  } else if (action === 'diagnostics') {
    const statuses = Object.fromEntries(
      kinds.map((id) => [id, { status: state(id).status, checked: state(id).checked }]),
    )
    const { queue, comparisons } = activity
    const counts = {}
    for (const j of comparisons) counts[j.state] = (counts[j.state] || 0) + 1
    download('odrm-diagnostics.json', {
      profiles: statuses,
      queue: { state: queue.state, totals: queue.totals, inbox: queue.inbox },
      comparisons: counts,
    })
    notice('Saved a report with check results and job counts.')
  }
}
async function importBackup(file) {
  if (!file || !(await confirmLeave())) return
  const k = selected
  let record
  try {
    if (file.size > 65536) throw Error()
    record = parseProfile(k, await file.text())
  } catch {
    throw new Feedback(`Choose an encrypted ${services[k].title} backup.`)
  }
  const values = await openRecord(k, record, true)
  if (!values) return
  editing = true
  render()
  for (const key of services[k].fields.split(' ')) {
    const input = $('profile').elements.namedItem(key)
    if (key === 'standalone') input.checked = values[key] === true
    else input.value = values[key] || ''
  }
  dirty = true
  notice(
    'Review the server, scope and settings before connecting. No request has been sent to the service.',
  )
}
function closeAdmin() {
  if (parent === window) location.replace('/')
  else parent.postMessage('odrm-close-admin', location.origin)
}
$('back').onclick = () =>
  run(async () => {
    if (await confirmLeave()) closeAdmin()
  })
$('refresh').onclick = () =>
  run(async () => {
    if (!(await confirmLeave())) return
    await refresh()
    editing = false
    render()
    notice('Local status refreshed. No provider was contacted.')
  })
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || $('prompt').open) return
  e.preventDefault()
  if (!working) $('back').click()
})
document.addEventListener('click', (e) => {
  const a = e.target.closest('a')
  if (a?.hash === '#main') {
    e.preventDefault()
    $('main').focus()
    return
  }
  if (a && a.hash) {
    e.preventDefault()
    run(() => navigate(a.hash))
    return
  }
  const btn = e.target.closest('[data-action]')
  if (btn) {
    e.preventDefault()
    run(() => handle(btn.dataset.action, btn))
  }
})
$('content').addEventListener('input', (e) => {
  if (e.target.closest('#profile')) {
    dirty = true
    $('formNote').textContent = ''
  }
})
$('content').addEventListener('change', (e) => {
  if (e.target.id === 'automatic') {
    automatic = e.target.checked
    return
  }
  if (e.target.id === 'mobileChoice') {
    const next = e.target.value
    e.target.value = selected
    run(() => navigate(route(next)))
  }
  if (e.target.id === 'setupKind') run(() => navigate('#setup/' + e.target.value))
  if (e.target.id === 'backup') {
    const file = e.target.files[0]
    e.target.value = ''
    run(() => importBackup(file))
  }
})
$('content').addEventListener('submit', (e) => {
  e.preventDefault()
  run(() => handle('save', e.target))
})
window.addEventListener('hashchange', () => {
  if (apiLive && !working && location.hash !== '#main') run(() => navigate(location.hash))
})
run(async () => {
  await refresh()
  render()
  if (parent !== window) parent.postMessage('odrm-admin-ready', location.origin)
})
