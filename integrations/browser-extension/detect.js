'use strict';
// Only the background owns playback. Chrome's worker can omit the sender
// URL, Firefox supplies its generated event page. Never accept a tab,
// including an embedded extension frame, as a playback controller.
function fromPlayer(sender, api) {
  if (sender?.id !== api.runtime.id || sender.tab || sender.frameId > 0) return false;
  const worker = api.runtime.getManifest().background.service_worker;
  if (worker) return !sender.url || sender.url === api.runtime.getURL(worker);
  return sender.url === api.runtime.getURL('_generated_background_page.html');
}

// Self-contained for scripting.executeScript. Return only a public candidate ID.
function readMarkedItem() {
  const ids = new Set();
  const accept = value => { if (/^[a-f0-9]{32}$/.test(value ?? '')) ids.add(value); };
  const visible = el => el.getClientRects().length &&
    (!el.checkVisibility || el.checkVisibility({visibilityProperty: true, opacityProperty: true}));
  for (const video of document.querySelectorAll('video')) {
    if (!visible(video)) continue;
    accept(video.dataset.veilId);
    const src = video.currentSrc || video.getAttribute('src');
    if (!src) continue;
    try {
      const url = new URL(src, location.href);
      if (/^https?:$/.test(url.protocol)) accept(url.pathname.match(/\/([a-f0-9]{32})\.odrb$/)?.[1]);
    } catch {}
  }
  const headings = 'h1, h2, [role="heading"], .detailPagePrimaryContainer .itemName';
  for (const heading of document.querySelectorAll(headings)) {
    if (!visible(heading)) continue;
    const title = (heading.innerText ?? heading.textContent).trim();
    accept(title.match(/(?:^|\s)\[VEIL:([a-f0-9]{32})\]$/)?.[1]);
  }
  return ids.size === 1 ? [...ids][0] : null;
}

// Runs only in an isolated world. Never fetch a page URL, read media bytes,
// serialize a resource entry, or return a URL to the extension.
async function readEvidence(config, expectedOrigin, withElement = false, receipt = false) {
  const store = config?.store;
  const publishers = config?.surfaces?.[location.origin] ?? [];
  const candidates = [];
  let needsLibraryGrant = false;
  // A format-only signal can update the badge, never authorize a player.
  const partial = withElement || receipt ? null : 'partial';
  if (expectedOrigin && location.origin !== expectedOrigin) return null;
  if (window.top !== window || !store || (!isSecureContext && !config.standard)) return null;
  if (config.rendered) {
    // This function also runs by value in the isolated world for revalidation.
    const observer = globalThis.veilGrid;
    const match = observer?.match();
    if (!publishers.includes(location.origin)) return null;
    if (match) {
      if (receipt) return {id:match.id,grid:match.grid};
      return withElement ? match : match.id;
    }
    if (!config.standard || !observer) return null;
    if (observer.panelHint?.()) return withElement || receipt ? null : 'panel-size';
    if (observer.pending()) {
      // Only an existing, exact owner association may identify this video
      // after playback skipped the first group. Never infer an ID from
      // later rows or retry an already identified Grid through the store.
      if (!observer.missingPrefix?.()) return null;
      if (!config.issuerOnly || !isSecureContext) return partial;
      needsLibraryGrant = true;
    }
  }
  // An HTTP page can present a visible carrier. Never let an insecure
  // response or metadata identify a trusted library or network endpoint.
  if (!isSecureContext) return null;
  const ids = new Set();
  for (const video of document.querySelectorAll('video')) {
    if (!video.currentSrc || video.mediaKeys || video.srcObject ||
        video.closest('[hidden]') || !video.getClientRects().length ||
        (video.checkVisibility && !video.checkVisibility({visibilityProperty:true, opacityProperty:true}))) continue;
    const r = video.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0 || r.bottom <= 0 || r.right <= 0 ||
        r.top >= innerHeight || r.left >= innerWidth) continue;
    let url;
    try { url = new URL(video.currentSrc); } catch { continue; }
    if (!/^https?:$/.test(url.protocol) || (publishers.length ? !publishers.includes(url.origin) : url.origin !== store) || url.username || url.password) continue;
    // Stock Web uses custom controls. Only an owner-pinned direct item may
    // supply the presentation clock. Never use or forward its query string.
    const catalog = config.jellyfin?.[location.origin];
    // Local Plex Web, owner-paired Direct Play only. Never forward the Plex
    // URL, its token, or its server identifier. The grant uses a domain-
    // separated 128-bit item handle compatible with the RC direct-v1 schema.
    if (config.issuerOnly && catalog && url.origin === location.origin &&
        !video.controls && location.pathname === '/web/index.html' &&
        video.matches('[class*="Player-fullPlayerContainer-"] > div > video[class*="HTMLMedia-mediaElement-"]') &&
        /^\/library\/parts\/[1-9]\d*\/[1-9]\d*\/file\.mp4$/.test(url.pathname)) {
      const route = location.hash;
      const page = /^#!\/server\/([a-f0-9]{40})\/details\?(.+)$/.exec(route);
      const keys = page && new URLSearchParams(page[2]).getAll('key');
      const key = keys?.length === 1 && /^\/library\/metadata\/([1-9]\d*)$/.exec(keys[0]);
      if (!key || video.readyState < 1 || !Number.isFinite(video.duration)) continue;
      const input = ['veil-plex-web-direct-v1',page[1],key[1],url.pathname].join('\n');
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(input)));
      const handle = Array.from(hash.slice(0,16),n=>n.toString(16).padStart(2,'0')).join('');
      const item = catalog[handle];
      if (item && Math.abs(video.duration*1000-item.ms) <= 125 &&
          location.hash === route && video.isConnected && !video.mediaKeys && !video.srcObject &&
          video.currentSrc.split(/[?#]/,1)[0] === url.origin+url.pathname) {
        ids.add(item.id);
        candidates.push({id:item.id,video,clock:true,plexRoute:route,
          pair:{origin:location.origin,item:handle,durationMs:item.ms}});
      }
      continue;
    }
    if (catalog && url.origin === location.origin && !video.controls &&
        video.matches('.videoPlayerContainer > video.htmlvideoplayer') &&
        /^#\/?video(?:\?|$)/.test(location.hash)) {
      const match = /^\/Videos\/([0-9a-f]{32}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})\/stream(?:\.mp4)?$/i.exec(url.pathname);
      const item = match && catalog[match[1].replaceAll('-','').toLowerCase()];
      if (item && video.readyState >= 1 && Number.isFinite(video.duration) &&
          Math.abs(video.duration * 1000 - item.ms) <= 125) {
        ids.add(item.id);
        candidates.push({id:item.id, video, clock:true,
            pair:config.issuerOnly ? {origin:location.origin,item:match[1].replaceAll('-','').toLowerCase(),durationMs:item.ms} : null});
      }
      continue;
    }
    // A site enrolled as a library cannot promote arbitrary IDs by
    // attaching response metadata to an unrelated native video.
    if (config.issuerOnly) continue;
    url.hash = '';
    const entry = performance.getEntriesByName(url.href, 'resource')
      .filter(e => e.initiatorType === 'video').at(-1);
    // Only an owner-operated, non-redirecting store may declare a binding.
    // For cross-origin resources the browser must expose the timing metric.
    if (!entry || entry.workerStart || entry.redirectStart ||
        (entry.responseStatus && ![200,206].includes(entry.responseStatus))) continue;
    const signals = entry.serverTiming?.filter(metric => metric.name === 'veil');
    if (signals?.length !== 1) continue;
    const id = /^odrb2\.([a-f0-9]{32})$/.exec(signals[0].description)?.[1];
    if (id) {
      ids.add(id);
      if (publishers.includes(url.origin)) candidates.push({id,video});
    }
  }
  if (config.standard && config.issuerOnly && candidates.length) {
    const observer=globalThis.veilGrid;
    const seen=observer?.match();
    if (seen && candidates.some(c=>c.id!==seen.id || c.video!==seen.video)) return null;
    // A format signal on one player must never select a different player.
    const partialVideo=observer?.missingPrefix?.();
    if (partialVideo && candidates.some(c=>!observer.missingPrefix(c.video))) return null;
    if (needsLibraryGrant && (seen || !partialVideo)) return null;
  }
  if (receipt) return ids.size===1 && candidates.length===1 ?
    {id:candidates[0].id,pair:candidates[0].pair || null,
      ...(needsLibraryGrant ? {needsLibraryGrant:true} : {})} : null;
  if (withElement) return candidates.length === 1 && ids.size === 1 ? candidates[0] : null;
  if (publishers.length && candidates.length > 1) return 'multiple';
  return ids.size > 1 ? 'multiple' : [...ids][0] || (needsLibraryGrant ? partial : null);
}

async function mediaConfig(config, origin) {
  if (!config.pairings || config.surfaces[origin]) return config;
  const {directItems} = await (globalThis.browser ?? chrome).storage.local.get('directItems');
  const items = directItems?.[origin];
  const frame = config.standard && config.rendered;
  const scoped = {store:config.standard ? origin : config.store, surfaces:{[origin]:[origin]},
    ...(frame ? {standard:true, rendered:true, progressive:config.progressive} : {})};
  if (!items || !Object.keys(items).length) return config.standard ? scoped : null;
  return {...scoped, jellyfin:{[origin]:items}, issuerOnly:true};
}
