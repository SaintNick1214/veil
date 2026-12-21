'use strict';
(async () => {
  const ext = globalThis.browser ?? chrome;
  const origin = location.origin;
  if (globalThis.veilObserver || window.top !== window ||
      !(await ext.storage.local.get('enabled')).enabled?.[origin] || globalThis.veilObserver) return;
  const config = await mediaConfig(globalThis.veilMediaOrigin,origin);
  if (!config || globalThis.veilObserver) return;
  globalThis.veilActiveConfig = config;
  const controller = new AbortController();
  const {signal} = controller;
  globalThis.veilObserver = controller;
  let previous, timer;
  function report(id) {
    if (previous === id) return;
    previous = id;
    ext.runtime.sendMessage({type:'veil-evidence', id}).catch(() => {});
  }
  async function scan() {
    timer = undefined;
    if (signal.aborted || document.hidden || globalThis.veilSlotActive) return;
    const active = globalThis.veilActiveConfig;
    const found = await readEvidence(active).catch(()=>null);
    if (!signal.aborted && !document.hidden && active === globalThis.veilActiveConfig &&
        !globalThis.veilSlotActive) report(found);
  }
  function schedule() {
    if (!timer && !document.hidden) timer = setTimeout(scan, 240);
  }
  function changed(changes, area) {
    if (area !== 'local') return;
    // A changed registration or scope ends the old reader. Never reuse the
    // old document's sampling permission on another host or port.
    const scopeChanged = changes.frameSites &&
      changes.frameSites.oldValue?.[origin] !== changes.frameSites.newValue?.[origin];
    if (!scopeChanged && (!changes.enabled || changes.enabled.newValue?.[origin])) {
      if (changes.directItems) {
        previous = undefined;
        globalThis.veilActiveConfig = null;
        void mediaConfig(globalThis.veilMediaOrigin,origin).then(next => {
          if (!signal.aborted) { globalThis.veilActiveConfig = next; schedule(); }
        });
      }
      return;
    }
    report(null);
    controller.abort();
    clearTimeout(timer);
    observer.disconnect();
    timing.disconnect();
    ext.storage.onChanged.removeListener(changed);
    delete globalThis.veilObserver;
    delete globalThis.veilGrid;
    delete globalThis.veilActiveConfig;
  }
  if (config.rendered) globalThis.veilGrid = startGridObserver(config,signal,report,schedule);
  const timing = new PerformanceObserver(list => {
    if (list.getEntries().some(e => e.initiatorType === 'video')) schedule();
  });
  timing.observe({entryTypes:['resource']});
  const observer = new MutationObserver(schedule);
  observer.observe(document.documentElement, {subtree:true, childList:true,
    attributes:true, attributeFilter:['src','hidden','class','style','width','height']});
  ext.storage.onChanged.addListener(changed);
  for (const event of ['loadstart','loadedmetadata','emptied','error','encrypted','scroll','resize','pageshow','hashchange','playing'])
    window.addEventListener(event, schedule, {capture:true,passive:true,signal});
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) { previous = undefined; schedule(); }
  }, {signal});
  schedule();
})();
