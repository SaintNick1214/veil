// One worker per operation. The private extension tab terminates it on
// cancellation, lock, navigation or failure, including during the KDF.
import {LocalError, encryptMovie, openAccess} from './local-crypto.mjs';
import {carrier} from './local-grid.mjs';

let last = -1;
function progress(stage, fraction) {
  const percent = Math.floor(fraction * 100);
  if (last !== percent) postMessage({stage, percent});
  last = percent;
}

self.onmessage = async ({data}) => {
  self.onmessage = null;
  let result;
  try {
    if (data.action === 'open') {
      progress('Unlocking the access file', 0.05);
      result = await openAccess(data.file, data.password);
    } else if (data.action === 'create') {
      progress('Protecting the viewing key', 0.01);
      result = await encryptMovie(data.file, data.password,
        part => progress('Encrypting the original video', 0.05 + (data.objectOnly ? 0.92 : 0.23) * part));
      data.password = '';
      if (!data.objectOnly) {
        const outputs = await carrier(result.object, data.duration,
          part => progress('Building the encrypted MP4', 0.29 + 0.68 * part));
        Object.assign(result, outputs);
      }
    } else throw Error();
    data.password = '';
    // Dedicated worker channel, never a window or website message.
    postMessage({result}, [result.raw.buffer]);
  } catch (error) {
    if (result?.raw.byteLength) result.raw.fill(0);
    const message = error instanceof LocalError ? error.message :
      ['NotFoundError','NotReadableError'].includes(error.name) ?
        'Couldn’t read the file. Check that it hasn’t moved or changed and try again.' :
        'Couldn’t finish locally. Check available memory and disk space, then retry with a smaller file.';
    postMessage({error:message});
  } finally {
    data.password = '';
    self.close();
  }
};
