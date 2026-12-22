'use strict';
// Web Crypto only. No cleartext key, grant, object index or passphrase in storage.
const Vault = (() => {
  const bytes = new TextEncoder();
  const random = n => crypto.getRandomValues(new Uint8Array(n));
  const aad = bytes.encode('VEIL local vault v1 / PBKDF2-SHA256-600000 / AES-256-GCM');
  const read = async () => (await api.storage.local.get('vault')).vault;
  let state = null, epoch = 0, active = () => true;
  function lock() { state = null; ++epoch; }
  async function derive(passphrase, salt) {
    const material = bytes.encode(passphrase);
    try {
      const base = await crypto.subtle.importKey('raw', material, 'PBKDF2', false, ['deriveKey']);
      return await crypto.subtle.deriveKey(
        {name:'PBKDF2', hash:'SHA-256', salt, iterations:600000}, base,
        {name:'AES-GCM', length:256}, false, ['encrypt','decrypt']
      );
    } finally { material.fill(0); }
  }
  async function save(snapshot, entries) {
    const iv = random(12);
    const data = bytes.encode(JSON.stringify(entries));
    try {
      const cipher = await crypto.subtle.encrypt(
        {name:'AES-GCM', iv, additionalData:aad}, snapshot.key, data
      );
      if (epoch !== snapshot.epoch) throw Error();
      const sealed = {v:1, salt:[...snapshot.salt], iv:[...iv],
        box:btoa(Array.from(new Uint8Array(cipher), b => String.fromCharCode(b)).join(''))};
      await api.storage.local.set({vault:sealed});
      if (epoch !== snapshot.epoch) throw Error();
      state = {...snapshot, entries, box:sealed.box};
    } finally { data.fill(0); }
  }
  async function unlock(password, create) {
    lock();
    const current = epoch;
    await navigator.locks.request('veil-vault', async () => {
      const record = await read();
      if (create !== (record === undefined) || password.length < 12 || password.length > 512) throw Error();
      if (!create && (record?.v !== 1 || record.salt?.length !== 16 ||
          record.iv?.length !== 12 || typeof record.box !== 'string')) throw Error();
      const salt = create ? random(16) : new Uint8Array(record.salt);
      const key = await derive(password, salt);
      const snapshot = {key,salt,epoch:current};
      if (create) return save(snapshot, {});
      const clear = new Uint8Array(await crypto.subtle.decrypt(
        {name:'AES-GCM', iv:new Uint8Array(record.iv), additionalData:aad}, key,
        Uint8Array.from(atob(record.box), c => c.charCodeAt(0))
      ));
      try {
        const entries = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(clear));
        if (current !== epoch || !Object.keys(entries).every(isID)) throw Error();
        state = {...snapshot, entries, box:record.box};
      } finally { clear.fill(0); }
    });
  }
  async function change(id, entry) {
    const snapshot = state;
    await navigator.locks.request('veil-vault', async () => {
      if (!active() || !snapshot || !isID(id) || (await read())?.box !== snapshot.box || snapshot !== state) throw Error();
      const entries = {...snapshot.entries};
      if (entry) entries[id] = entry;
      else delete entries[id];
      await save(snapshot, entries);
    });
  }
  return {
    lock, unlock, change,
    guard: check => { active = check; },
    exists: async () => (await read()) !== undefined,
    current: async () => !!state && active() && (await read())?.box === state?.box && !!state && active(),
    unlocked: () => !!state && active(),
    get: id => isID(id) && active() && state?.entries[id],
    ids: () => active() ? Object.keys(state?.entries ?? {}) : [],
  };
})();
