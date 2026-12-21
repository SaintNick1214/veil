'use strict'
// Loaded only by Watch and the private extension player. No page messaging.
// The signed media link supplies an object ID, never an issuer or device.
const DeviceAccess = (() => {
  const bytes = new TextEncoder()
  const encode = (data) =>
    btoa(String.fromCharCode(...new Uint8Array(data)))
      .replaceAll('+', '-')
      .replaceAll('/', '_')
      .replaceAll('=', '')
  const decode = (text) =>
    Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0))
  const message = (...parts) => bytes.encode(JSON.stringify(['VEIL/1', ...parts]))
  const sign = async (key, data) => encode(await crypto.subtle.sign('Ed25519', key, data))
  const byId = (id) => document.getElementById(id)
  const standard = typeof VEIL_SURFACE !== 'undefined' && VEIL_SURFACE.standard === true
  let pairing
  const approved = (issuer, binding) => standard
    ? (validDeployment(binding) || directBinding(binding)) && binding.issuer === issuer
    : ODRM_ISSUERS.includes(issuer) && new URL(issuer).origin === issuer

  // The descriptor comes only from a user-pasted invitation or the private
  // device database. No fetch, digest lookup or page message can create it.
  function validDeployment(info) {
    const exact = (s) => {
      try {
        if (typeof s !== 'string' || s.length > 255 || !/^https:\/\/[a-z0-9.-]+(?::[1-9][0-9]{0,4})?$/.test(s)) return false
        const u = new URL(s)
        return u.origin === s && u.port !== '0' && !u.hostname.endsWith('.')
      } catch { return false }
    }
    if (!info || !['issuer,origins,store','frames,issuer,origins,store'].includes(Object.keys(info).sort().join()) ||
        !Array.isArray(info.origins)) return false
    if ('frames' in info && (!Array.isArray(info.frames) || !info.frames.length ||
        !info.frames.every((s,i) => exact(s) && s !== info.issuer && (!i || s > info.frames[i-1])))) return false
    const noStore = info.store === null && info.frames && !info.origins.length
    const all = noStore ? [info.issuer] : [info.issuer, info.store, ...info.origins]
    return all.every(exact) && new Set(all).size === all.length &&
      info.origins.every((s,i) => !i || s > info.origins[i-1])
  }
  // Only a locally confirmed legacy code can create a direct binding.
  // V2 links still pass through validDeployment and the issuer's reply.
  function directBinding(b) {
    if (!b || b.legacy !== true || b.store !== null || !Array.isArray(b.origins) || b.origins.length ||
        !Array.isArray(b.frames) || b.frames.length !== 1 || typeof b.issuer !== 'string') return false
    try {
      const u=new URL(b.issuer), s=new URL(b.frames[0])
      return u.origin === b.issuer && u.port !== '0' && !u.hostname.endsWith('.') &&
        (u.protocol === 'https:' || (u.protocol === 'http:' && ['127.0.0.1','localhost'].includes(u.hostname))) &&
        s.origin === b.frames[0] && s.protocol === 'https:' && s.origin !== b.issuer &&
        s.port !== '0' && !s.hostname.endsWith('.')
    } catch { return false }
  }
  function standardInvite(text) {
    const match = /^veil:\/\/grant\/v2#([A-Za-z0-9_-]{1,10000})!([A-Za-z0-9_-]{43})$/.exec(text)
    if (!match) return null
    try {
      const data = decode(match[1])
      const binding = JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(data))
      if (validDeployment(binding) && encode(bytes.encode(JSON.stringify(binding))) === match[1])
        return {issuer:binding.issuer, token:match[2], binding, link:true}
    } catch {}
    throw new AccessError('Invalid deployment. Ask the owner for an HTTPS invitation.')
  }
  const denied =
    'Access denied or expired. Check the selected grant with the owner. A revoked device needs a new invite.'
  const unavailable =
    'Grant service unreachable. Check the connection, issuer and Watch permissions, then try again.'
  class AccessError extends Error {}
  let current = async () => true

  async function request(issuer, op, fields, signal, binding, site) {
    if (!approved(issuer, binding))
      throw new AccessError('Untrusted issuer. Verify the address with the owner.')
    if (standard && !await pairing.authorized(binding, op === 'enroll' ? pairing.sites(binding.origins,binding) : site ? [site] : []))
      throw new AccessError('Restore the approved site permissions in your browser or enroll again.')
    const control = new AbortController()
    const cancel = () => control.abort()
    signal?.throwIfAborted()
    signal?.addEventListener('abort', cancel, { once: true })
    const timer = setTimeout(cancel, 12000)
    try {
      const result = await fetch(issuer + '/v1/device/' + op, {
        method: 'POST',
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        redirect: 'error',
        cache: 'no-store',
        signal: control.signal,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ issuer, ...fields }),
      })
      if (result.status === 429)
        throw new AccessError('Too many requests. Wait a minute and try again.')
      if (result.status === 409 && op === 'enroll')
        throw new AccessError('The deployment changed. Ask the owner to check the addresses and send a new invitation.')
      if (result.status === 403) {
        if (op === 'enroll')
          throw new AccessError(
            'Invite expired, already used or cancelled. Ask the owner for a fresh invite.',
          )
        throw new AccessError(denied)
      }
      if (!result.ok || Number(result.headers.get('Content-Length')) > 16384) throw Error()
      const reader = result.body.getReader()
      const output = new Uint8Array(16384)
      let size = 0
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        if (value.length > output.length - size) { await reader.cancel(); throw Error() }
        output.set(value, size)
        size += value.length
      }
      return JSON.parse(new TextDecoder().decode(output.subarray(0,size)))
    } catch (error) {
      if (error instanceof AccessError) throw error
      throw new AccessError(unavailable)
    } finally {
      clearTimeout(timer)
      signal?.removeEventListener('abort', cancel)
    }
  }

  // IndexedDB structured-clones non-exportable CryptoKeys. Device credentials
  // are local to this exact web origin or installed extension/profile.
  async function vault(mode, action) {
    const db = await new Promise((resolve, reject) => {
      const open = indexedDB.open('veil-device', 1)
      open.onupgradeneeded = () => open.result.createObjectStore('devices', { keyPath: 'id' })
      open.onsuccess = () => resolve(open.result)
      open.onerror = () => reject(open.error)
    })
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction('devices', mode)
        const operation = action(tx.objectStore('devices'))
        tx.oncomplete = () => resolve(operation.result)
        tx.onabort = () => reject(tx.error)
      })
    } finally {
      db.close()
    }
  }

  function parseInvite(text) {
    text = text.trim()
    if (standard && typeof VeilAccess !== 'undefined') {
      const parsed = VeilAccess.parse(text)
      if (parsed.type === 'key') return {offline:parsed,site:pairing.directSite()}
      if (parsed.type === 'watch') throw new AccessError('This Watch link needs the matching ODRK2 key. Paste them together.')
      text = parsed.text
      if (text.startsWith('veil://grant/v1#')) {
        const [encoded,token]=text.split('#')[1].split('!')
        const issuer=decodeURIComponent(encoded)
        const target=pairing.directSite()
        if (!target) throw new AccessError('Open VEIL from the toolbar on the intended video page before accepting this legacy invite.')
        const binding={issuer,store:null,origins:[],frames:[target],legacy:true}
        if (!directBinding(binding)) throw new AccessError('Check the issuer and the playback site.')
        return {issuer,token,binding,link:true}
      }
    }
    const next = standardInvite(text)
    if (next && (standard || (approved(next.issuer) && ODRM_STORES.includes(next.binding.store)))) return next
    if (standard) throw new AccessError('Paste a standard HTTPS grant from Admin. Verify every address before accepting.')
    const link = /^veil:\/\/grant\/v1#([^!]+)!([-_a-zA-Z0-9]{43})$/.exec(text)
    let parts = text.split(' ')
    if (link) {
      try {
        const origin = decodeURIComponent(link[1])
        if (encodeURIComponent(origin) === link[1]) parts = ['VEIL1', origin, link[2]]
      } catch {}
    }
    const [, issuer, token] = parts
    if (
      parts.length !== 3 ||
      parts[0] !== 'VEIL1' ||
      !/^[-_a-zA-Z0-9]{43}$/.test(token) ||
      !approved(issuer)
    )
      throw new AccessError(
        'Invalid invite or untrusted issuer. Verify this player’s issuer with the owner.',
      )
    return { issuer, token, link: !!link }
  }

  async function enroll(text, prepare, origins) {
    const { issuer, token, link, binding } = parseInvite(text)
    if (
      !link && !confirm(
        'Trust ' +
          issuer +
          ' to authorize playback? Only continue if you verified this address with the owner.',
      )
    )
      return
    if (!(await current()) && !(prepare && await prepare()))
      throw new AccessError('Enter your vault passphrase first. New vaults also need a matching confirmation.')
    const proof = await crypto.subtle.generateKey('Ed25519', false, ['sign', 'verify'])
    const wrap = await crypto.subtle.generateKey(
      {
        name: 'RSA-OAEP',
        modulusLength: 3072,
        publicExponent: new Uint8Array([1, 0, 1]),
        hash: 'SHA-256',
      },
      false,
      ['wrapKey', 'unwrapKey'],
    )
    const signing = encode(await crypto.subtle.exportKey('raw', proof.publicKey))
    const wrapping = encode(await crypto.subtle.exportKey('spki', wrap.publicKey))
    const signature = await sign(
      proof.privateKey,
      message(issuer, 'enroll', token, signing, wrapping),
    )
    if (!(await current())) throw new AccessError('Unlock your device vault first.')
    const optIn = typeof VEIL_SURFACE !== 'undefined' && VEIL_SURFACE.pairings
    const { id, grant, asset, jellyfin, deployment } = await request(issuer, 'enroll', {
      token, signing, wrapping, signature, ...(optIn && !binding?.legacy ? { jellyfin: 'direct-v1', origins } : {}),
      ...(standard && !binding.legacy ? {deployment:binding} : {}),
    }, undefined, binding)
    if (standard && binding.legacy && (!directBinding(binding) || deployment !== undefined ||
        typeof asset !== 'string' || !/^[0-9a-f]{32}$/.test(asset)))
      throw new AccessError('This legacy enrollment has no single video ID. Use a current direct grant or the matching viewing key.')
    if (standard && !binding.legacy && (!validDeployment(deployment) || deployment.issuer !== binding.issuer ||
        deployment.store !== binding.store || JSON.stringify(deployment.origins) !== JSON.stringify(binding.origins) ||
        JSON.stringify(deployment.frames) !== JSON.stringify(binding.frames) ||
        !pairing.validate(jellyfin, binding, asset)))
      throw new AccessError('The issuer returned unexpected sites or storage. Revoke the device in Admin.')
    if (![id, grant].every((x) => /^[0-9a-f]{32}$/.test(x))) throw Error()
    try {
      await vault('readwrite', (s) =>
        s.add({
          id, grant, issuer, signing: proof.privateKey, wrapping: wrap.privateKey,
          ...(standard ? { binding, ...(asset ? {asset} : {}) } : {}),
          ...(optIn && jellyfin ? { jellyfin } : {}),
          ...((byId('deviceShared') || (typeof VEIL_SURFACE !== 'undefined' && VEIL_SURFACE.rendered)) && typeof asset === 'string' && /^[0-9a-f]{32}$/.test(asset)
            ? { asset } : {}),
        }),
      )
    } catch {
      throw new AccessError(
        'Could not save this device. Ask the owner to revoke it and issue another invite.',
      )
    }
    return id
  }

  async function issue(asset, signal, selected, resolveLink = false, pair = null, frameSite = null) {
    try {
      if (!(await current())) throw new AccessError('Unlock your device vault first.')
      const device = selected || byId('deviceChoice').value
      const item = await vault('readonly', (s) => s.get(device))
      if (!item) throw new AccessError('Enroll this browser with a one-time invite first.')
      const { issuer, signing, wrapping, binding } = item
      if (standard && (!approved(issuer,binding) || (item.asset && item.asset !== asset) ||
          (pair && !binding.origins.includes(pair.origin)) ||
          (frameSite && (pair || resolveLink || !binding.frames?.includes(frameSite) || item.asset !== asset))))
        throw new AccessError(denied)
      if (standard && binding.legacy && !frameSite) throw new AccessError(denied)
      const directProof = !!frameSite && !binding?.legacy
      const site = frameSite || pair?.origin
      const { nonce } = await request(issuer, 'challenge', { device, asset }, signal, binding, site)
      if (!/^[-_a-zA-Z0-9]{43}$/.test(nonce)) throw Error()
      const extra = pair ? ['jellyfin-direct-v1', pair.origin, pair.item, pair.durationMs] : directProof ? ['frames-v1'] : []
      const label = message(issuer, 'issue', device, asset, nonce, ...extra)
      const signature = await sign(signing, label)
      if (!(await current())) throw new AccessError('Unlock your device vault first.')
      const { wrapped, link } = await request(
        issuer,
        'issue',
        { device, asset, nonce, signature, ...(pair ? { jellyfin: pair } : {}),
          ...(directProof ? {transport:'frames-v1'} : {}) },
        signal, binding, site,
      )
      if (directProof && link !== undefined) throw new AccessError(denied)
      if (standard && !frameSite) {
        const parsed = ByteWatch.parse(link, [binding.store])
        if (parsed.id !== asset || parsed.key !== undefined || new URL(parsed.url).origin !== binding.store)
          throw new AccessError('The media link does not match this approved store.')
      }
      if (!/^[-_a-zA-Z0-9]{512}$/.test(wrapped)) throw Error()
      signal.throwIfAborted()
      const key = await crypto.subtle.unwrapKey(
        'raw',
        decode(wrapped),
        wrapping,
        { name: 'RSA-OAEP', label },
        'AES-GCM',
        false,
        ['decrypt'],
      )
      if (resolveLink && !link)
        throw new AccessError(
          'VEIL video recognized. Ask the owner to attach a media link or enter a separate-key link.',
        )
      return resolveLink ? { key, link, store:binding?.store } : key
    } catch (err) {
      if (err instanceof AccessError) throw err
      throw new AccessError(
        'Device authorization failed. Check your device and ask the owner for a new invite.',
      )
    }
  }

  async function mount(check, prepare, callbacks) {
    pairing = callbacks
    if (typeof ODRM_ISSUERS === 'undefined' || (!standard && !ODRM_ISSUERS.length) || window.top !== window) return
    if (check) current = check
    byId('devicePanel').hidden = false
    const select = byId('deviceChoice'),
      input = byId('deviceInvite'),
      note = byId('deviceNote')
    const join = byId('deviceJoin'),
      forget = byId('deviceForget')
    byId('issuers').textContent = standard ? 'Only accept addresses you recognize.' : ODRM_ISSUERS.join(', ')
    async function list(selected) {
      const records = await vault('readonly', (s) => s.getAll())
      const trusted = records.filter(r => approved(r.issuer, r.binding))
      if (pairing) await pairing.publish(trusted.map(r => r.jellyfin || []), trusted.map(r => r.binding))
      select.replaceChildren()
      for (const item of records) {
        if (!approved(item.issuer, item.binding)) continue
        select.add(
          new Option(
            item.issuer + ' · Grant ' + item.grant.slice(0, 8) + ' · Device ' + item.id.slice(0, 8),
            item.id,
          ),
        )
      }
      if (selected) select.value = selected
      select.disabled = forget.disabled = byId('devicePlay').hidden = !select.length
      if (!select.length) select.add(new Option('No devices enrolled', ''))
      const shared = byId('deviceShared')
      const direct = new Set(records.filter((r) => r.asset).map((r) => r.id))
      if (shared) {
        select.onchange = () => {
          shared.hidden = !direct.has(select.value)
        }
        select.onchange()
      }
    }
    let previewId = 0, approvedSites = null, displayed = null
    async function preview() {
      const attempt = ++previewId
      approvedSites = displayed = null
      if (pairing) join.disabled = true
      join.textContent = 'Accept and save'
      if (!input.value.trim()) return
      if (standard) note.textContent = ''
      try {
        const { issuer, token, binding, offline, site } = parseInvite(input.value)
        if (standard && offline) {
          displayed='key:'+offline.id+'@'+site
          join.disabled=false
          join.textContent=site?'Save key and enable '+site:'Save key to vault'
          note.textContent='Offline viewing key · '+offline.id+'\n'+
            (site ? 'Enable visible frames on '+site+'. ' : 'No new site will be enabled. ')+
            'This key works across enabled sites. It cannot be revoked by the issuer.'
          return
        }
        if (standard) {
          displayed = JSON.stringify(binding)
          approvedSites = binding.origins
          join.disabled = false
          join.textContent = 'Trust and save · ' + issuer
          note.textContent = ['Verify with the owner before accepting.', 'Issuer · ' + issuer,
            ...(binding.store ? [(binding.frames && !binding.origins.length ?
              'Storage reference (no read permission requested) · ' : 'Encrypted store · ') + binding.store] :
              ['Direct carrier only · no storage address']),
            ...pairing.sites(approvedSites, binding).map(site =>
              (binding.frames?.includes(site) ? (binding.origins.includes(site) ? 'Visible frames and library fallback · ' :
                'Visible frames · ') : 'Playback site · ') + site),
            'The browser may request access for all ports on each listed host. VEIL checks exact origins.'].join('\n')
          return
        }
        if (pairing) {
          note.textContent = 'Checking approved library origins…'
          const digest = encode(await crypto.subtle.digest('SHA-256', bytes.encode(token)))
          const { origins } = await request(issuer, 'libraries', { digest })
          if (attempt !== previewId) return
          if (!Array.isArray(origins) || !origins.every(pairing.valid)) throw new AccessError('Unapproved library origin.')
          approvedSites = origins
          join.disabled = false
          join.textContent = 'Accept and save · ' + issuer
          const sites = pairing.sites(origins)
          note.textContent = sites.length
            ? 'Accepting enables automatic playback on these sites. Check each address. ' + sites.join(' · ')
            : 'Verify this issuer before accepting. Only this browser profile will be enrolled.'
          return
        }
        join.textContent = 'Accept and save · ' + issuer
        note.textContent = 'Verify this issuer before accepting. Only this browser profile will be enrolled.'
      } catch (error) {
        if (attempt === previewId) note.textContent = error.message
      }
    }
    // A password field otherwise deletes line breaks, joining the issuer
    // to its code in a multiline VEIL1 invite. Preserve the separators on
    // an intentional paste. This needs no clipboard permission.
    if (standard) input.addEventListener('paste',event=>{
      if (!event.isTrusted || !event.clipboardData || input.disabled) return
      const value=event.clipboardData.getData('text/plain')
      if (!/[\r\n]/.test(value)) return
      event.preventDefault()
      const text=value.replace(/[\r\n]+/g,' ')
      const before=input.value.slice(0,input.selectionStart)
      const after=input.value.slice(input.selectionEnd)
      if (before.length+text.length+after.length>input.maxLength) {
        note.textContent='The pasted text is too long. Paste one grant or key.'
        return
      }
      input.setRangeText(text,input.selectionStart,input.selectionEnd,'end')
      void preview()
    })
    input.addEventListener('input', preview)
    join.onclick = async () => {
      const text = input.value
      let parsed
      if (standard) {
        try { parsed=parseInvite(text) } catch { return }
        if (parsed.offline) {
          if (displayed!=='key:'+parsed.offline.id+'@'+parsed.site) return
          input.disabled=join.disabled=true
          try {
            await pairing.saveKey(parsed.offline,parsed.site)
            input.value=''
            note.textContent=parsed.site?'Viewing key saved. Play the original upload on the enabled site.':
              'Viewing key saved. You can enable visible frames from the VEIL toolbar on your video page.'
          } catch {
            note.textContent='The key was not saved. Check the site permission and vault passphrase.'
          } finally {
            input.disabled=false
            if (!input.value) { join.disabled=true; displayed=null }
            else join.disabled=false
          }
          return
        }
      }
      const origins = approvedSites
      if (pairing && !origins) return
      const binding = standard ? parsed.binding : null
      if (standard && displayed !== JSON.stringify(binding)) return
      let granted = false
      input.disabled = true
      input.value = ''
      join.disabled = true
      note.textContent = 'Preparing device…'
      try {
        if (pairing && !await pairing.permit(pairing.sites(origins,binding), binding)) throw new AccessError('Permission declined. This invitation is still unused.')
        granted = true
        const id = await enroll(text, prepare, origins)
        if (id) await list(id)
        if (id && pairing) {
          try { await pairing.enable(pairing.sites(origins,binding)) }
          catch { throw new AccessError('Grant saved. Site registration did not finish. Check browser permissions.') }
        }
        if (!id) note.textContent = 'Enrollment cancelled.'
        else if (check) note.textContent = 'Device enrolled. Grant saved. Return to the enabled site to watch.'
        else if (!byId('deviceShared')?.hidden) note.textContent = 'Device enrolled. Choose Play shared video.'
        else note.textContent = 'Device enrolled. Open a separate-key link and choose Play with device.'
      } catch (error) {
        note.textContent =
          error instanceof AccessError
            ? error.message
            : 'Enrollment failed. Use a current browser with secure storage and Web Crypto enabled.'
      } finally {
        if (standard && granted) await prune(binding, false).catch(() => {})
        input.disabled = false
        join.disabled = false
        preview()
      }
    }
    forget.onclick = async () => {
      if (!(await current())) {
        note.textContent = 'Unlock your device vault first.'
        return
      }
      if (
        !confirm(
          'Forget this local device? Rejoining needs a new invite. Ask the owner to revoke the old device.',
        )
      )
        return
      try {
        const previous = await vault('readonly', (s) => s.get(select.value))
        await vault('readwrite', (s) => s.delete(select.value))
        await list()
        if (standard && previous?.binding) await prune(previous.binding)
        note.textContent = 'Device forgotten on this browser.'
      } catch {
        note.textContent = 'Could not update local device storage.'
      }
    }
    window.addEventListener('pagehide', () => {
      input.value = ''
    })
    try {
      await list()
    } catch {
      note.textContent = 'Enable local storage for this player to enroll a device.'
    }
  }
  // Do not discard a host permission shared with an approved issuer or
  // enrolled store when disabling a manually enabled detection site.
  async function retainsSite(pattern) {
    if (!standard || !pairing) return true
    const records = await vault('readonly', (s) => s.getAll())
    return records.some(r => approved(r.issuer, r.binding) && pairing.patterns(r.binding).includes(pattern))
  }
  async function prune(binding, forgotten = true) {
    const all = await vault('readonly', (s) => s.getAll())
    await pairing.release(binding, all.filter(r => approved(r.issuer,r.binding)).map(r => r.binding), forgotten)
  }
  // An exact local publication can match even while another issuer is
  // selected in the UI. Never probe unrelated owners or fan out on conflict.
  async function resolve(asset, signal, pair = null, origin = null, rendered = false) {
    const device = byId('deviceChoice').value
    const records = await vault('readonly', (s) => s.getAll())
    if (standard) {
      // A public Grid header can identify an asset, never an issuer. For
      // frames, require a locally enrolled individual video and approved site.
      // Unrelated owners, collections and ambiguous issuers receive no probes.
      const candidates = records.filter(r => approved(r.issuer,r.binding) && (rendered
        ? !pair && r.asset === asset && r.binding.frames?.includes(origin)
        : pair ? pair.origin === origin && r.binding.origins.includes(origin) && r.jellyfin?.some(row =>
          row.origin === origin && row.item === pair.item && row.durationMs === pair.durationMs && row.asset === asset)
        : !r.binding.origins.length && !r.binding.frames && origin === r.binding.store && (r.asset === asset || (!r.asset && r.id === device))))
      if (new Set(candidates.map(r => r.issuer)).size !== 1) throw new AccessError(denied)
      for (const r of candidates) {
        try {
          if (rendered) return {key: await issue(asset, signal, r.id, false, null, origin)}
          return await issue(asset, signal, r.id, true, pair)
        } catch (error) { if (error.message !== denied) throw error }
      }
      throw new AccessError(denied)
    }
    const selected = records.find((record) => record.id === device)
    if (!selected)
      throw new AccessError('VEIL video recognized. Enroll a device or enter a viewing key.')
    for (const item of [
      selected,
      ...records.filter((r) => r.id !== device && r.issuer === selected.issuer),
    ]) {
      try {
        // Only try a direct enrollment for this exact public object. Ignore
        // any optional locator. Rendered playback cannot fall back to it.
        if (rendered) {
          if (pair || item.asset !== asset) continue
          return {key: await issue(asset, signal, item.id)}
        }
        if (pair && !item.jellyfin?.some(row => row.asset === asset && row.origin === pair.origin &&
          row.item === pair.item && row.durationMs === pair.durationMs)) continue
        return await issue(asset, signal, item.id, true, pair)
      } catch (error) {
        if (error.message !== denied) throw error
      }
    }
    throw new AccessError(denied)
  }
  async function shared(signal) {
    const device = byId('deviceChoice').value
    const item = await vault('readonly', (s) => s.get(device))
    if (!item?.asset) throw new AccessError('Select a linked video grant.')
    const { key, link } = await issue(item.asset, signal, device, true)
    const parsed = ByteWatch.parse(link)
    if (parsed.id !== item.asset || parsed.key !== undefined)
      throw new AccessError('The media link does not match the enrolled grant.')
    return { key, link: parsed }
  }
  return { mount, issue, resolve, shared, retainsSite, AccessError }
})()
