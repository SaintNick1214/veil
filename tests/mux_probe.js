// Synthetic, loopback-only probe. Never included in the Watch build.
'use strict'
;(() => {
  let recovered = null
  const original = URL.createObjectURL
  URL.createObjectURL = function (blob) {
    recovered = blob.arrayBuffer()
      .then(bytes => crypto.subtle.digest('SHA-256', bytes))
      .then(hash => Array.from(new Uint8Array(hash), v => v.toString(16).padStart(2, '0')).join(''))
    return original.call(URL, blob)
  }
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
  const wait = async (condition, ms = 90000) => {
    const end = performance.now() + ms
    while (!condition()) {
      if (performance.now() > end) throw Error('timeout')
      await sleep(30)
    }
  }
  document.addEventListener('DOMContentLoaded', async () => {
    const config = await (await fetch('/case')).json()
    const movie = document.getElementById('movie')
    movie.muted = true
    const failed = () => document.getElementById('status').textContent
    const cause = () => {
      const msg = failed()
      if (/expired|denied/i.test(msg)) return 'denied'
      if (/range/i.test(msg)) return 'range'
      if (/authentica|key|integrity/i.test(msg)) return 'integrity'
      if (/CORS|unavailable/i.test(msg)) return 'network'
      if (/WebCodecs|decoder|pixels|decode this|could not play/i.test(msg)) return 'codec'
      return 'other'
    }
    const send = (stage, fields = {}) => fetch('/measure', {
      method: 'POST',
      body: JSON.stringify({
        stage, run: config.run,
        ms: Math.round(performance.now()),
        hidden: movie.hidden,
        hashRemoved: !location.hash,
        blobIssued: !!recovered,
        ...fields
      })
    })
    try {
      await send('launch')
      await wait(() => !movie.hidden || failed())
      if (failed()) {
        await send('rejected', {reason: cause()})
        return
      }
      const ms = Math.round(performance.now())
      const match = (await recovered) === config.sha
      await send('first', {ms, match, width: movie.videoWidth, height: movie.videoHeight})
      if (!match) throw Error('digest')
      await movie.play()
      await wait(() => movie.currentTime > 0.3, 8000)
      const audio = () => ({
        audioTracks: movie.audioTracks?.length ?? -1,
        audioEnabled: movie.audioTracks?.[0]?.enabled ?? false,
        audioDecoded: movie.webkitAudioDecodedByteCount > 0,
        frames: movie.getVideoPlaybackQuality?.().totalVideoFrames ?? -1
      })
      await send('playing', audio())
      const target = Math.floor(movie.duration * 0.8)
      const start = performance.now()
      movie.currentTime = target
      await wait(() => !movie.seeking && movie.currentTime >= target && movie.readyState >= 2, 12000)
      const seekMs = Math.round(performance.now() - start)
      await wait(() => movie.currentTime >= target + 0.35, 8000)
      await send('seek', {seekMs, target, ...audio()})
      movie.pause()
      document.getElementById('another').click()
      await send('complete')
    } catch (error) {
      await send('failed', {reason: cause(), stageReason: error.message === 'timeout' ? 'timeout' : 'exception'})
    }
  }, {once: true})
})()
