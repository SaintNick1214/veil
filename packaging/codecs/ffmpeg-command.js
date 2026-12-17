// SPDX-License-Identifier: MIT
// A one-shot file adapter for an unmodified FFmpeg command. See worker-LICENSE.txt.
'use strict';
importScripts('/ffmpeg-cli.js');
self.onmessage = async ({data: {file, argv}}) => {
  try {
    if (!(file instanceof Blob) || !Array.isArray(argv) ||
        argv.some(s => typeof s !== 'string' || s.includes('\0'))) throw Error();
    const output = argv.at(-1);
    if (!/^[a-z0-9_-]+\.[a-z0-9]+$/i.test(output)) throw Error();
    const command = await FFmpegCLI({
      locateFile: () => new URL('/ffmpeg-cli.wasm', self.location.href).href,
      printErr: () => {},
      print: line => {
        const match = /^out_time_us=(\d+)$/.exec(line);
        if (match) self.postMessage({time: Number(match[1])});
      }
    });
    const fs = command.FS;
    fs.mkdir('/input');
    fs.mount(command.WORKERFS, {blobs: [{name: 'source', data: file}]}, '/input');
    const status = command.callMain(['-nostdin', '-nostats', '-progress', 'pipe:1', ...argv]);
    if (status !== 0) throw Error();
    const bytes = fs.readFile(output);
    self.postMessage({bytes}, [bytes.buffer]);
  } catch {
    // Decoder logs can contain private file metadata.
    self.postMessage({failed: true});
  } finally {
    self.close();
  }
};
