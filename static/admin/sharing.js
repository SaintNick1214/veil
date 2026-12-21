'use strict'
// Reuse the console's escaping, CSRF, session revision and confirmation dialog.
const Sharing = (() => {
  let model = null
  const send = (operation, payload = {}) => request('sharing', { operation, payload })
  const short = (id) => id?.slice(0, 8) || '—'
  const name = (list, id) => list.find((item) => item.id === id)?.name || short(id)
  const when = (time) => (time ? new Date(time * 1000).toLocaleString() : 'No expiry')
  const expired = (item) => item.expires && item.expires <= model.now
  const state = (item) =>
    item.revoked ? 'Revoked' : item.used ? 'Used' : expired(item) ? 'Expired' : ''
  const action = (op, text, id = '', asset = '') =>
    h`<button type="button" data-sharing="${op}" data-id="${id}" data-asset="${asset}">${text}</button>`
  const card = (title, body, extra = '') =>
    h`<section class="panel">${heading(title, extra)}<div class="body shareBody">${body}</div></section>`
  const line = (title, note, button = '') =>
    h`<div class="shareLine"><div><strong>${title}</strong><p>${note}</p></div>${button}</div>`
  const field = (title) => h`<label>${title}<input name="name" maxlength="80" required></label>`
  const form = (op, fields, submit) => h`<form id="share-${op}" autocomplete="off" class="fields">
    ${fields}<button class="primary">${submit}</button></form>`
  const options = (list, type = '') =>
    list.map(
      (item) => h`<option value="${type}${item.id}">${item.name} · ${short(item.id)}</option>`,
    )
  function panel() {
    if (model?.issuer !== snapshot.issuer) model = null
    if (!snapshot.issuer)
      return card(
        'Connect your grant service',
        h`
      <p>Verify the issuer with the service operator before entering credentials. Only this service receives keys you register. Its address and token stay in this local session until cleared or restarted.</p>
      ${form(
        'connect',
        h`<label>Issuer origin<input name="issuer" type="url" placeholder="https://grants.example.org" required></label>
        <label>Admin token<input type="password" name="token" autocomplete="new-password" required></label>`,
        'Validate and connect',
      )}
      <p>Use HTTPS outside loopback. Recipients need a trusted player and a reachable issuer for every new session. For Watch, attach a media link to the video before enrollment.</p>`,
      )
    const service = card(
      snapshot.issuer,
      h`<p>${model ? 'Last checked ' + when(model.now) : 'Reload sharing to read the current grants.'} · Revocation stops new key requests. Existing playback, saved keys and copies can continue.</p>`,
      h`<div>${action('status', 'Reload sharing')} ${action('clear', 'Clear session')}</div>`,
    )
    if (!model) return service
    const { assets, collections, members, grants, scope, invites, devices, audit } = model
    const enabled = assets.filter((a) => !a.disabled)
    const encrypt = snapshot.media && model.canManage ? card(
      'Encrypt a video',
      h`<p>Choose an MP4 you own. The original and audio stay encrypted in your private local store. Only the connected issuer receives the new video key. Keep a backup of the original and issuer.</p>
      ${form('media', h`${field('Video label')}
        <label>Video · MP4 up to 2 GiB<input name="video" type="file" accept="video/mp4,.mp4" required></label>
        <label>Optional captions · UTF-8 WebVTT up to 4 MiB<input name="captions" type="file" accept="text/vtt,.vtt"></label>
        <label>Signed media access · days<input name="days" type="number" min="1" max="365" value="30" required></label>
        <label class="checkbox"><input name="carrier" type="checkbox" checked>Build an encrypted MP4 and create a local preview URL for this session. This can take several minutes.</label>
        <label class="checkbox"><input name="matchDuration" type="checkbox">Match the original duration for direct playback in a library or custom player. Requires Grid, up to three minutes and 8 MiB encrypted. A video too dense for the available frames needs a smaller source.</label>
        <label class="checkbox"><input name="largeCells" type="checkbox">Use a second Grid layer for direct playback with ten repair frames. Maximum 1.5 MB including captions. Short carriers repeat to last at least 13.6 seconds. Library controls require the original and carrier durations to match.</label>`,
         'Encrypt and register')}
      <p>Larger in-page movies require an indexed H.264 MP4 with supported audio. Local grants work while this computer’s storage and issuer are reachable. Media access can expire before the grant. The carrier is for VEIL recovery tests. YouTube playback is unsupported.</p>
      <p id="mediaProgress" role="status"></p>`,
    ) : ''
    const videos = card(
      'Videos',
      h`
      <p>Import the private ODRK2 file for a new or existing encrypted video. Original keys and manual playback stay usable. Keep labels free of links and secrets.</p>
      ${form('asset', h`${field('Video label')}<label>Viewing key file<input type="file" name="key" required></label><label class="wide">Optional separate-key Watch link for automatic playback<input name="link" type="password" maxlength="14000" autocomplete="off"></label>`, 'Register video')}
      ${assets.map((a) => line(a.name, a.id, a.disabled ? 'Disabled' : h`<div>${model.exports?.[a.id] ? h`<a class="textlink" href="/api/admin/exports/${a.id}.mp4" download>Download encrypted MP4</a> <a class="textlink" target="_blank" rel="noopener noreferrer" href="${model.exports[a.id]}">Open encrypted carrier</a>` : ''}${model.renewable?.includes(a.id) ? action('renew-local', 'Renew local access · 30 days', a.id) : ''}${action('locator', a.linked ? 'Renew link' : 'Attach link', a.id)} ${action('disable', 'Disable', a.id)}</div>`))}`,
    )
    const libraries = card(
      'Library fallback · Jellyfin or local Plex Web',
      h`<p>Optional for direct frames. Pair a silent, timed carrier for signed storage playback when frame reading is unavailable. Use the Jellyfin item ID or the public handle from the Plex publishing helper. The recipient learns the origin and public identifier. Use only trusted Direct Play libraries. A changed pairing needs a new invite. Removal stops future paired opens and leaves the independent grant intact.</p>
      ${enabled.some(a => a.linked) ? form('pair', h`
        <label>Video<select name="asset">${options(enabled.filter(a => a.linked))}</select></label>
        <label>Exact library origin<input name="origin" type="url" maxlength="255" required placeholder="https://library.example"></label>
        <label>Public item ID or Plex handle<input name="item" maxlength="36" required></label>
        <label>Presentation duration in milliseconds<input name="durationMs" type="number" min="1" max="86400000" required></label>`, 'Pair item') : 'Register a video with a playback link first.'}
      ${(model.jellyfin || []).map(j => line(name(assets,j.asset), j.origin + ' · ' + j.item + ' · ' + j.durationMs + ' ms', action('unpair','Remove pairing',j.id)))}`,
    )
    const groups = card(
      'Collections',
      h`
      ${form('collection', field('Collection name'), 'Create collection')}
      ${
        collections.length && enabled.length
          ? form(
              'add',
              h`<label>Collection<select name="collection">${options(collections)}</select></label>
        <label>Video<select name="asset">${options(enabled)}</select></label>`,
              'Add video',
            )
          : ''
      }
      ${collections.map(
        (c) => h`<div><h3>${c.name} · ${short(c.id)}</h3>
        ${members.filter((m) => m.collection === c.id).map((m) => line(name(assets, m.asset), short(m.asset), action('remove', 'Remove', c.id, m.asset)))}</div>`,
      )}`,
    )
    const access = card(
      'Grants',
      h`
      ${
        enabled.length
          ? form(
              'grant',
              h`${field('Recipient label')}
        <label>Video or collection<select name="target" id="shareTarget"><optgroup label="Videos">${options(enabled, 'asset:')}</optgroup>
        <optgroup label="Collections">${options(collections, 'collection:')}</optgroup></select></label>
        <label>Optional expiry · local time<input type="datetime-local" name="until"></label>
        <label class="checkbox"><input type="checkbox" id="shareLive" disabled>Include future additions and follow removals. By default a collection grant keeps today’s selection.</label>`,
              'Create grant',
            )
          : 'Register a video to start sharing.'
      }
      ${grants.map((g) => {
        const ids = g.live
          ? members.filter((m) => m.collection === g.collection)
          : scope.filter((m) => m.grant_id === g.id)
        const prefix = g.collection
          ? name(collections, g.collection) + (g.live ? ' · Live' : ' · Snapshot') + ' · '
          : ''
        return line(
          g.name + ' · ' + short(g.id),
          prefix +
            (ids.map((m) => name(assets, m.asset)).join(', ') || 'Empty') +
            ' · ' +
            when(g.expires),
          state(g) || action('revoke', 'Revoke grant', g.id),
        )
      })}`,
    )
    const active = grants.filter((g) => !state(g))
    const codes = card(
      'One-time invites',
      h`
      <p>Send one grant link privately per browser profile. Paste it into Watch or the extension to accept and save access. Never put it on a media page.</p>
      ${
        active.length
          ? form(
              'invite',
              h`<label>Grant<select name="id">${options(active)}</select></label>
      ${snapshot.issuer.startsWith('https://') ? h`<label class="checkbox"><input type="checkbox" name="standard" ${model.jellyfin?.length ? h`checked` : ''}>Standard extension · Include the issuer, storage and approved library addresses. Requires HTTPS. A direct carrier can use an imported video without a separate store. Collections require one store. Clear for older players.</label>
      <label>Direct video sites · optional<input name="frames" type="text" maxlength="6600" autocomplete="off" placeholder="https://video.example https://library.example"></label>
      <p>For an individual video, list trusted HTTPS origins separated by spaces. This enables reading visible Grid frames there, without item mapping. Include a paired site here to try direct frames before its library fallback. Recipients review the addresses before enabling access. Leave blank for existing store or library playback.</p>` : ''}
      <label>Expires after · minutes<input name="minutes" type="number" min="1" max="10080" value="60" required></label>`,
              'Create invite',
            )
          : 'Create an active grant first.'
      }
      ${invites.map((i) => line(name(grants, i.grant_id) + ' · ' + short(i.id), when(i.expires), state(i) || action('cancel', 'Cancel invite', i.id)))}`,
    )
    const clients = card(
      'Devices',
      devices.length
        ? devices.map((d) =>
            line(
              name(grants, d.grant_id) + ' · ' + short(d.id),
              'Invite ' +
                short(d.invite) +
                ' · Joined ' +
                when(d.created) +
                ' · ' +
                (d.last_issued ? 'Last key ' + when(d.last_issued) : 'No keys issued'),
              state(d) ||
                state(grants.find((g) => g.id === d.grant_id)) ||
                action('disconnect', 'Revoke device', d.id),
            ),
          )
        : 'No devices enrolled yet.',
    )
    const history = card(
      'Recent activity',
      audit.length
        ? audit.map((a) =>
            line(
              a.event + ' · ' + a.outcome,
              when(a.at) +
                ' · ' +
                short(a.target) +
                (a.device ? ' · Device ' + short(a.device) : ''),
            ),
          )
        : 'No events yet.',
    )
    const management = h`${encrypt}<div class="sharePair">${videos}${groups}</div>${libraries}${access}<div class="sharePair">${codes}${clients}</div>`
    return h`${service}${model.canManage ? management : h`<p>Read-only service credential</p><fieldset disabled>${management}</fieldset>`}${history}`
  }
  async function reload() {
    model = await send('status')
    render()
  }
  async function act(button) {
    const { sharing: op, id, asset } = button.dataset
    if (op === 'status') return reload()
    if (op === 'unpair') {
      if (await ask('Remove this library pairing?', 'Future paired sessions will be refused. Grant access remains independent.', 'Remove pairing')) await send(op, {id})
      return reload()
    }
    if (op === 'locator') {
      const done = ask(
        'Media link · ' + short(id),
        'Paste a separate-key Watch link for this video. Leave empty to remove it. Renew expired signed reads here.',
        'Apply',
      )
      put(
        $('questions'),
        h`<label>Watch link<input id="mediaLocator" type="password" maxlength="14000" autocomplete="off"></label>`,
      )
      const field = $('mediaLocator')
      field.focus()
      if (!(await done)) return
      await send(op, { id, link: field.value.trim() })
      return reload()
    }
    if (op === 'clear') {
      snapshot = await send('clear')
      model = null
      return render()
    }
    if (
      !(await ask(
        button.textContent + '?',
        op === 'renew-local'
          ? 'Replace the attached media link with 30 days of local storage access. Grant and device checks still apply.'
          : 'This changes access for ' + short(id) + '. Already issued keys remain usable.',
        button.textContent,
      ))
    )
      return
    await send(op, op === 'remove' ? { collection: id, asset } : { id })
    await reload()
    notice('Access updated.')
  }
  async function playbackTime(file) {
    // Local, detached metadata probe only. Never expose the original to a
    // publication or store, and release the blob URL on every exit.
    const media = document.createElement('video')
    const source = URL.createObjectURL(file)
    let timer
    try {
      media.preload = 'metadata'
      await new Promise((resolve, reject) => {
        const fail = () => reject(new Feedback('Could not read the original MP4 duration. Try another video or clear clock matching.'))
        timer = setTimeout(fail, 12000)
        media.onloadedmetadata = resolve
        media.onerror = fail
        media.src = source
      })
      const ms = Math.round(media.duration * 1000)
      if (!Number.isSafeInteger(ms) || ms < 1 || ms > 180000)
        throw new Feedback('Clock matching supports finite videos up to three minutes.')
      return ms
    } finally {
      clearTimeout(timer)
      media.onloadedmetadata = media.onerror = null
      media.removeAttribute('src')
      media.load()
      URL.revokeObjectURL(source)
    }
  }
  async function submit(node) {
    const op = node.getAttribute('id').slice(6)
    const data = Object.fromEntries(new FormData(node))
    if (op === 'connect') {
      node.elements.token.value = ''
      const result = await send(op, { issuer: data.issuer.trim(), token: data.token.trim() })
      snapshot = result.view
      model = result.sharing
      render()
      return notice('Service and credentials verified.')
    }
    if (op === 'media') {
      if (!data.video.size || data.video.size > 2 ** 31)
        throw new Feedback('Choose a nonempty MP4 up to 2 GiB.')
      if (data.captions.size > 4 * 1024 ** 2)
        throw new Feedback('Choose UTF-8 WebVTT captions up to 4 MiB.')
      if (data.largeCells && (!data.carrier || data.video.size + data.captions.size > 1500000))
        throw new Feedback('Enable the encrypted MP4 and use up to 1.5 MB total for the second layer.')
      if (data.matchDuration && !data.carrier)
        throw new Feedback('Enable the encrypted MP4 to match the original duration.')
      const playbackMs = data.matchDuration && await playbackTime(data.video)
      const status = $('mediaProgress')
      status.textContent = data.carrier ? 'Encrypting and creating your carrier. Keep this window open.' : 'Encrypting your video…'
      const response = await fetch('/api/admin/media', {
        method: 'POST',
        redirect: 'error',
        cache: 'no-store',
        headers: {
          'Content-Type': 'video/mp4',
          'X-ODRM': csrf,
          'X-Veil-Label': encodeURIComponent(data.name.trim()),
          'X-Veil-Revision': snapshot.revision,
          'X-Veil-Days': data.days,
          ...(playbackMs ? {'X-Veil-Playback-Ms': String(playbackMs)} : {}),
          ...(data.captions.size ? {'X-Veil-Caption-Bytes': String(data.captions.size)} : {}),
          'X-Veil-Carrier': data.carrier ? (data.largeCells ? '2' : '1') : '0',
        },
        body: data.captions.size ? new Blob([data.video, data.captions], {type:'video/mp4'}) : data.video,
      }).finally(() => {status.textContent = ''})
      const result = await response.json()
      if (!response.ok) throw new Feedback(result.error || 'Check your video and service connection.')
      await reload()
      $('shareTarget').value = 'asset:' + result.id
      $('share-grant').elements.name.focus()
      return notice('Encrypted and registered. Create a grant for the selected video.')
    }
    if (op === 'asset') {
      node.elements.key.value = node.elements.link.value = ''
      data.link = data.link.trim()
      if (data.key.size > 256) throw new Feedback('Choose an ODRK2 viewing key file.')
      data.key = (await data.key.text()).trim()
      if (!/^ODRK2\.[a-f0-9]{32}\.[a-zA-Z0-9_-]{43}$/.test(data.key))
        throw new Feedback('Choose an ODRK2 viewing key file.')
    }
    if (op === 'pair') {
      if (!/^(?:[0-9a-f]{32}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$/i.test(data.item))
        throw new Feedback('Enter the public library item ID only.')
      data.item = data.item.toLowerCase().replaceAll('-', '')
      data.durationMs = Number(data.durationMs)
    }
    if (op === 'grant') {
      const [kind, id] = data.target.split(':')
      data[kind] = id
      data.live = kind === 'collection' && $('shareLive').checked
      if (data.until) {
        data.expires = Math.floor(new Date(data.until).getTime() / 1000)
        if (!Number.isSafeInteger(data.expires) || data.expires <= model.now)
          throw new Feedback('Choose a valid future time for this grant.')
      }
      delete data.until
      delete data.target
    }
    if (op === 'invite') {
      if (node.elements.standard?.checked) data.standard = true
      else delete data.standard
      if (data.frames?.trim()) {
        if (!data.standard) throw new Feedback('Select Standard extension for direct video sites.')
        if (model.grants.find(g => g.id === data.id)?.collection) throw new Feedback('Choose an individual video grant for direct video sites.')
        const sites = [...new Set(data.frames.trim().split(/\s+/))].sort()
        if (sites.length > 24 || !sites.every(site => {
          try {
            const u = new URL(site)
            return u.protocol === 'https:' && u.origin === site && site !== snapshot.issuer &&
              site.length <= 255 && !u.hostname.endsWith('.') && u.port !== '0' &&
              !/(^|\.)(youtube\.com|youtube-nocookie\.com|youtu\.be|googlevideo\.com|plex\.tv)$/.test(u.hostname)
          } catch { return false }
        })) throw new Feedback('Use up to 24 supported HTTPS origins without paths, accounts or query strings. Keep the issuer separate.')
        data.frames = sites
      } else delete data.frames
      data.ttl = Number(data.minutes) * 60
      delete data.minutes
    }
    if (
      op === 'add' &&
      model.grants.some((g) => g.live && g.collection === data.collection && !state(g))
    ) {
      if (
        !(await ask(
          'Expand live grants?',
          'All active live grants for this collection will include this video immediately.',
          'Add to live grants',
        ))
      )
        return
    }
    const result = await send(op, data)
    if (op === 'invite') {
      const done = ask(
        'Share this one-time grant link',
        'Shown once. Expires ' +
          when(result.expires) +
          '. Paste only into the recipient’s trusted VEIL player.',
        'Done',
      )
      put(
        $('questions'),
        h`<label>Private grant link<input id="inviteCode" type="password" autocomplete="off" readonly></label>
        <button type="button" id="copyInvite">Copy grant link</button>`,
      )
      const [version, issuer, token] = result.invite.split(' ')
      if (version !== 'VEIL1' || issuer !== snapshot.issuer || !/^[a-zA-Z0-9_-]{43}$/.test(token))
        throw new Feedback('The issuer returned an invalid invite. Reload sharing and cancel the invite.')
      if (data.standard) {
        const match = /^veil:\/\/grant\/v2#([A-Za-z0-9_-]{1,10000})!([A-Za-z0-9_-]{43})$/.exec(result.standard)
        const descriptor = match && JSON.parse(atob(match[1].replaceAll('-', '+').replaceAll('_', '/')))
        if (!match || match[2] !== token || descriptor.issuer !== issuer ||
            JSON.stringify(descriptor.frames) !== JSON.stringify(data.frames))
          throw new Feedback('The issuer does not support this invitation. Cancel it and check the deployment version.')
      }
      $('inviteCode').value = data.standard ? result.standard : 'veil://grant/v1#' + encodeURIComponent(issuer) + '!' + token
      $('copyInvite').onclick = async () => {
        try {
          await navigator.clipboard.writeText($('inviteCode').value)
          $('copyInvite').textContent = 'Copied'
        } catch {
          $('inviteCode').select()
          $('prompt-error').textContent = 'Use your keyboard to copy the selected invite.'
        }
      }
      await done
    }
    await reload()
    notice('Sharing updated.')
  }
  document.addEventListener('change', (event) => {
    if (event.target.id === 'shareTarget') {
      $('shareLive').checked = false
      $('shareLive').disabled = !event.target.value.startsWith('collection:')
    }
  })
  return { panel, act, submit }
})()
