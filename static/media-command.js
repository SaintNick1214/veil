// SPDX-License-Identifier: MIT
// Copyright (c) 2026 VEIL contributors. See packaging/codecs/worker-LICENSE.txt.
'use strict';
// A disposable process per invocation. Only the selected Blob and CLI arguments cross.
function mediaCommand(file, argv, progress = () => {}) {
  return new Promise((resolve, reject) => {
    const worker = new Worker('/ffmpeg-command.js');
    function finish(bytes) {
      worker.terminate();
      if (bytes instanceof Uint8Array) resolve(bytes);
      else reject(new Error('The browser encoder could not read this clip. Try an H.264 MP4 or WebM.'));
    }
    worker.onmessage = ({data}) => {
      if (Number.isFinite(data.time)) progress(data.time);
      else finish(data.bytes);
    };
    worker.onerror = e => { e.preventDefault(); finish(); };
    worker.onmessageerror = () => finish();
    try { worker.postMessage({file, argv}); }
    catch { finish(); }
  });
}
