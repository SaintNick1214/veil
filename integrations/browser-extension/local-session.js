'use strict';
// Only the private, top-level creator tab may add its completed output.
// It never receives vault contents, an unlock capability or a reveal port.
const localTabs = new Set();
function lockLocalTabs() {
  for (const port of localTabs) {
    try { port.postMessage({open:false}); } catch {}
  }
}

api.runtime.onConnect.addListener(port => {
  if (port.name !== 'veil-local') return;
  const from = port.sender;
  const root = api.runtime.getURL('local.html');
  if (from?.id !== api.runtime.id || !Number.isInteger(from.tab?.id) || from.frameId !== 0 ||
      ![root, root + '#access'].includes(from.url)) return port.disconnect();
  localTabs.add(port);
  let saving = false;
  port.onDisconnect.addListener(() => localTabs.delete(port));
  function send(data) {
    if (localTabs.has(port)) {
      try { port.postMessage(data); } catch {}
    }
  }
  port.onMessage.addListener(async msg => {
    await startup;
    if (msg?.action === 'state') {
      const open = await Vault.current();
      send({open, session:open ? Vault.session() : null});
      return;
    }
    if (msg?.action === 'activity') return idle.activity();
    if (saving || !['create', 'open'].includes(msg?.action)) return;
    saving = true;
    const valid = () => localTabs.has(port) && Vault.session() === msg.session && Vault.unlocked();
    try {
      if (!valid() || !isID(msg.id) || typeof msg.key !== 'string' || msg.key.length !== 82)
        throw Error();
      const item = VeilAccess.parse(msg.key);
      if (item.type !== 'key' || item.id !== msg.id || item.key !== msg.key) throw Error();
      await VeilAccess.importKey(item.id, item.key);
      if (!await Vault.current() || !valid()) throw Error();
      const previous = Vault.get(item.id);
      if (previous) {
        if (msg.action === 'open' && previous.offline && previous.key === item.key)
          return send({saved:item.id, existing:true});
        return send({error:'The vault already contains different access for this video. Review it in My vault first.'});
      }
      await Vault.change(item.id, {
        offline:true, key:item.key, ...(msg.action === 'create' ? {generated:true} : {}),
      }, true);
      if (!await Vault.current() || !valid()) throw Error();
      send({saved:item.id});
    } catch {
      send({error:'Couldn’t save the key. Check vault access and available extension storage, then try again.'});
    } finally {
      msg.key = '';
      saving = false;
    }
  });
});
