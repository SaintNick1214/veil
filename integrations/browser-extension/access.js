'use strict'
// Credential recognition only. No network or clipboard access, no storage writes.
// The extension's original enrollment implementation verifies each issuer.
const VeilAccess = (() => {
  class InvalidAccess extends Error {}
  const fail = (s = 'Paste a valid VEIL grant or a viewing key.') => { throw new InvalidAccess(s) }
  const utf8 = new TextDecoder('utf-8', {fatal:true})
  function bytes(value) {
    if (typeof value !== 'string' || !/^[A-Za-z0-9_-]+$/.test(value)) return fail()
    const raw = atob(value.replace(/-/g, '+').replace(/_/g, '/'))
    if (btoa(raw).split('=')[0].replace(/\+/g, '-').replace(/\//g, '_') !== value) return fail()
    return Uint8Array.from(raw, c=>c.charCodeAt(0))
  }
  function manual(text) {
    const m = /^ODRK2\.([0-9a-f]{32})\.([A-Za-z0-9_-]{43})$/.exec(text)
    if (!m) return fail()
    const k = bytes(m[2])
    try {
      if (k.length !== 32) return fail()
      return {type:'key', id:m[1], key:text}
    } finally { k.fill(0) }
  }
  function origin(url) {
    const u = new URL(url)
    if (u.username || u.password || u.hostname.endsWith('.') ||
       !(u.protocol === 'https:' || (u.protocol === 'http:' &&
          ['127.0.0.1','localhost','[::1]'].includes(u.hostname)))) return fail()
    return u
  }
  function watch(value) {
    const u = origin(value)
    const block = u.hash.match(/^#odrm=([A-Za-z0-9_-]{1,16000})$/)
    if (!block) return fail()
    const d = JSON.parse(utf8.decode(bytes(block[1])))
    if (!d || d.v !== 2 || typeof d.id !== 'string' || !/^[0-9a-f]{32}$/.test(d.id) ||
        typeof d.url !== 'string' || ('key' in d && typeof d.key !== 'string')) return fail()
    const storage = origin(d.url)
    if (storage.hash || !storage.pathname.endsWith('/'+d.id+'.odrb')) return fail()
    if ('key' in d) {
      const k = manual(d.key)
      if (k.id !== d.id) return fail('The video and the viewing key do not match.')
      return k
    }
    return {type:'watch', id:d.id, link:value}
  }
  function invite(issuer, token) {
    if (origin(issuer).origin !== issuer || token.length !== 43 || bytes(token).length !== 32) return fail()
    return {type:'invite', text:'veil://grant/v1#'+encodeURIComponent(issuer)+'!'+token}
  }
  function parse(input) {
    try {
      if (typeof input !== 'string' || input.length > 65536) return fail()
      const text = input.trim()
      const matches = []
      // Ignore prose and simple quotation or Markdown characters. A URL
      // containing a token as a query parameter is never a grant.
      const pattern = /(?:^|[\s<'"\x60(\[{“‘])((?:ODRK2\.[A-Za-z0-9_.-]+)|(?:VEIL1\s+[^\s]+\s+[-_a-zA-Z0-9]+)|(?:veil:\/\/grant\/v[0-9]+#[^\s<>"’”'\x60)\]}]+)|(?:https?:\/\/[^\s<>"’”'\x60)\]}]+#odrm=[A-Za-z0-9_-]+))(?=$|[\s.,;:!?'"’”\x60\])}>])/g
      for (const hit of text.matchAll(pattern)) {
        const value = hit[1].replace(/[.,;:!?]+$/g,'')
        let result
        if (value.startsWith('ODRK2.')) result = manual(value)
        else if (value.startsWith('VEIL1')) {
          const [,issuer,token] = value.split(/\s+/)
          result = invite(issuer,token)
        } else if (value.startsWith('veil:')) {
          const v1 = /^veil:\/\/grant\/v1#([^!]+)!([A-Za-z0-9_-]{43})$/.exec(value)
          if (v1) {
            result = invite(decodeURIComponent(v1[1]),v1[2])
            if (result.text !== value) return fail()
          } else if (value.startsWith('veil://grant/v1#')) return fail()
          else result = {type:'invite',text:value}
        } else result = watch(value)
        if (!matches.some(x=>x.type===result.type && x.key===result.key &&
              x.text===result.text && x.link===result.link)) matches.push(result)
        if (matches.length > 2) break
      }
      if (matches.length===1) return matches[0]
      if (matches.length===2) {
        const key=matches.find(m=>m.type==='key'), link=matches.find(m=>m.type==='watch')
        if (key && link && key.id===link.id) return key
      }
      if (matches.length) return fail('This contains different grants or video IDs. Paste one video at a time.')
      return fail()
    } catch (err) {
      if (err instanceof InvalidAccess) throw err
      return fail()
    }
  }
  async function importKey(id, text) {
    const {id:expected} = manual(text)
    if (expected !== id) return fail('This key belongs to a different video.')
    const raw = bytes(text.split('.')[2])
    try { return await crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['decrypt']) }
    finally { raw.fill(0) }
  }
  return Object.freeze({parse, importKey, InvalidAccess})
})()
