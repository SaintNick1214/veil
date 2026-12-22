'use strict';
(() => {
  const ext = globalThis.browser ?? chrome;
  const origin = location.origin;
  const standard = globalThis.veilMediaOrigin.standard;
  if (window.top !== window || globalThis.veilObserver || globalThis.veilWatching) return;

  // Static website access does not need a persistent list of visited hosts.
  // A document without a video gets only passive event listeners.
  let revision = 0, starting = false;
  async function activate() {
    if (globalThis.veilObserver || starting) return;
    if (standard && (document.hidden || !document.querySelector('video'))) return;
    const at = revision;
    starting = true;
    try {
      const allowed = standard
        ? await ext.runtime.sendMessage({type:'veil-can-observe'})
        : (await ext.storage.local.get('enabled')).enabled?.[origin];
      if (!allowed || at !== revision) return;
      const config = await mediaConfig(globalThis.veilMediaOrigin,origin);
      if (config && at === revision && !globalThis.veilObserver) observe(config);
    } catch { /* The extension or its site access may have been removed. */ }
    finally {
      starting = false;
      if (revision !== at) void activate();
    }
  }
  if (standard) {
    globalThis.veilWatching = true;
    for (const event of ['loadstart','loadedmetadata','loadeddata','playing','pageshow','DOMContentLoaded'])
      window.addEventListener(event, activate, {capture:true,passive:true});
    document.addEventListener('visibilitychange', activate);
    ext.storage.onChanged.addListener((changes, area) => {
      if (area !== 'local' || !(changes.detectionPaused || changes.siteAccessEpoch)) return;
      revision++;
      globalThis.veilObserver?.abort();
      if (!changes.detectionPaused?.newValue) void activate();
    });
  }
  void activate();

  function observe(config) {
    globalThis.veilActiveConfig = config;
    const controller = new AbortController();
    const {signal} = controller;
    globalThis.veilObserver = controller;
    let previous = null, timer;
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
      if (!standard && changes.enabled && !changes.enabled.newValue?.[origin]) {
        controller.abort();
        return;
      }
      if (changes.directItems) {
        previous = null;
        globalThis.veilActiveConfig = null;
        void mediaConfig(globalThis.veilMediaOrigin,origin).then(next => {
          if (!signal.aborted) { globalThis.veilActiveConfig = next; schedule(); }
        });
      }
    }
    signal.addEventListener('abort', () => {
      report(null);
      clearTimeout(timer);
      observer.disconnect();
      timing.disconnect();
      ext.storage.onChanged.removeListener(changed);
      delete globalThis.veilObserver;
      delete globalThis.veilGrid;
      delete globalThis.veilActiveConfig;
    }, {once:true});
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
      if (!document.hidden) { previous = null; schedule(); }
    }, {signal});
    schedule();
  }
})();
