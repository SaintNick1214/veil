async () => {
  // Synthetic signal only. Use a silent sink and a small canvas in the page.
  // Presentation clocks describe this browser, not a device's speaker latency.
  movie.pause()
  movie.currentTime = 0
  const audio = new AudioContext()
  const source = audio.createMediaElementSource(movie)
  const analyser = audio.createAnalyser()
  analyser.fftSize = 512
  const gain = audio.createGain()
  gain.gain.value = 0
  source.connect(analyser).connect(gain).connect(audio.destination)
  const samples = new Float32Array(analyser.fftSize)
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 1
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const metrics = {picture:null,tone:null,cue:null}
  let finished = false
  const report = name => {
    if (metrics[name] === null) {
      metrics[name] = Math.round(movie.currentTime * 1000)
      metrics[name + 'At'] = Math.round(performance.now() - start)
    }
  }
  function frame() {
    if (finished) return
    ctx.drawImage(movie,40,40,1,1,0,0,1,1)
    if (ctx.getImageData(0,0,1,1).data[0] > 200) report('picture')
    movie.requestVideoFrameCallback(frame)
  }
  const start = performance.now()
  movie.requestVideoFrameCallback(frame)
  movie.muted = false
  await audio.resume()
  await movie.play()
  while (movie.currentTime < 4.2 && performance.now() - start < 10000) {
    analyser.getFloatTimeDomainData(samples)
    if (samples.some(x => Math.abs(x) > 0.15)) report('tone')
    if (movie.textTracks[0]?.activeCues?.[0]?.text === 'Signal') report('cue')
    await new Promise(resolve => setTimeout(resolve,4))
  }
  finished = true
  movie.pause()
  await audio.close()
  return metrics
}
