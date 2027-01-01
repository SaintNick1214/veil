'use strict';
// Only a validated message from the extension player can open a surface.
(() => {
  if (window.top !== window || globalThis.veilSlotInstalled) return;
  const ext = globalThis.browser ?? chrome;
  if (globalThis.veilMediaOrigin.rendered && !globalThis.veilMediaOrigin.standard && !globalThis.veilMediaOrigin.surfaces[location.origin]?.includes(location.origin)) return;
  if (!globalThis.veilMediaOrigin.pairings && !globalThis.veilMediaOrigin.surfaces?.[location.origin]) return;
  globalThis.veilSlotInstalled = true;
  let slot;
  function close() {
    if (!slot) return;
    const {video,wrapper,prior,priority,watch,changed,clock,events} = slot;
    events.abort();
    globalThis.veilSlotActive = false;
    slot = undefined;
    watch.disconnect();
    wrapper.remove();
    if (clock && changed && ['0','1'].includes(video.style.opacity)) {
      if (prior) video.style.setProperty('opacity',prior,priority);
      else video.style.removeProperty('opacity');
    } else if (!clock && changed && video.style.getPropertyValue('display') === 'none') {
      if (prior) video.style.setProperty('display',prior,priority);
      else video.style.removeProperty('display');
    }
  }

  // A custom player's video may be inset, centered or scaled inside its
  // parent. Change only the extension surface. Keep host controls above it.
  function fitVideo(ticket) {
    const {video,wrapper,frame}=ticket;
    if (!video.isConnected || !wrapper.isConnected || !frame.isConnected ||
        video.closest('.ad-showing,.ad-interrupting') || video.webkitKeys || video.mediaKeys ||
        video.srcObject || video.hidden || document.pictureInPictureElement===video) return false;
    if(ticket.waiting) return true;
    const b=video.getBoundingClientRect(), parent=wrapper.offsetParent;
    if (!b.width || !b.height || !parent) return false;
    const a=parent.getBoundingClientRect();
    const sx=parent.offsetWidth?a.width/parent.offsetWidth:1;
    const sy=parent.offsetHeight?a.height/parent.offsetHeight:1;
    if (!Number.isFinite(sx) || !Number.isFinite(sy) || sx<=0 || sy<=0) return false;
    const x=(b.left-a.left)/sx+parent.scrollLeft-parent.clientLeft;
    const y=(b.top-a.top)/sy+parent.scrollTop-parent.clientTop;
    const style=[x,y,b.width/sx,b.height/sy].map(n=>Math.round(n*1000)/1000+'px');
    const key=style.join(',');
    if (key!==ticket.lastFit) {
      [wrapper.style.left,wrapper.style.top,wrapper.style.width,wrapper.style.height]=style;
      ticket.lastFit=key;
    }
    const actual=frame.getBoundingClientRect();
    return ['x','y','width','height'].every(k=>Math.abs(b[k]-actual[k])<=.5);
  }
  async function eligible(id,pair) {
    const config = globalThis.veilActiveConfig;
    // A pairing selected in the extension must still match the exact live
    // library item, duration and any visible public Grid identity.
    const paired = !!(pair && config?.standard && config.issuerOnly);
    const seen = paired && globalThis.veilGrid?.match();
    if (seen && seen.id !== id) return null;
    const match = await readEvidence(paired ? {...config,rendered:false} : config,location.origin,true);
    if ((pair || match?.pair) && (!pair || !match?.pair || match.pair.item !== pair.item ||
        match.pair.origin !== pair.origin || match.pair.durationMs !== pair.durationMs)) return null;
    return match?.id === id && match.video?.isConnected && !match.video.mediaKeys ? match : null;
  }
  // The public optical schedules have a fixed tail (five seconds for a
  // wide HD stamp, three otherwise). Bind it to the matched Grid slot.
  // A generic Grid, a pairing or a Panel Grid keeps the original clock.
  function tail(match,follow,progressive,pair) {
    const grid=match.grid;
    if (!follow || !progressive || pair || grid?.panels!==true || grid.step!==8 ||
        grid.progressive!==true) return 0;
    if (grid.transcode==='wide') return 5;
    return ['compact','stripe'].includes(grid.transcode) ? 3 : 0;
  }
  async function stage(id,tag,pair,grid) {
    if (slot) return false;
    const match = await eligible(id,pair);
    if (!match || slot || match.grid?.tag !== grid) return false;
    const {video,clock,plexRoute} = match;
    const progressive=!!(globalThis.veilMediaOrigin.progressive && match.grid?.progressive && (clock || video.controls));
    const follow=!!(grid && clock && globalThis.veilMediaOrigin.standard);
    const prop = clock ? 'opacity' : 'display';
    const wrapper = document.createElement('div');
    const root = wrapper.attachShadow({mode:'closed'});
    const frame = document.createElement('iframe');
    frame.title = 'VEIL private video';
    frame.style.cssText = 'border:0;display:block;width:100%;height:100%';
    frame.referrerPolicy = 'no-referrer';
    frame.src = ext.runtime.getURL('surface.html')+'#'+tag;
    root.append(frame);
    wrapper.style.setProperty('display','none','important');
    // The host controls its own playback credentials. Keep only the public
    // direct route for a catalog item, and never forward it to the issuer.
    const source=()=>clock || grid ? video.currentSrc.split(/[?#]/,1)[0] : video.currentSrc;
    const src = source();
    const watch = new MutationObserver(() => {
      if (!video.isConnected || !wrapper.isConnected || source() !== src ||
          video.mediaKeys || video.srcObject || video.hidden || (!clock && !video.controls) || wrapper.previousSibling !== video) close();
    });
    slot = {id,tag,pair,plexRoute,grid,progressive,follow,tail:tail(match,follow,progressive,pair),locationAtStart: grid ? location.href : null,video,wrapper,watch,src,source,frame,clock,events:new AbortController(),
      prior:video.style.getPropertyValue(prop),
      priority:video.style.getPropertyPriority(prop)};
    if (plexRoute) window.addEventListener('hashchange',close,{signal:slot.events.signal});
    if (grid) {
      // A single-page app can change route without a load or popstate
      // event. Do not keep a private view bound to a previous video.
      const pinned=slot;
      const timer=setInterval(()=>{
        if (slot!==pinned) return;
        if (pinned.follow && pinned.visible && !fitVideo(pinned)) return close();
        if (pinned.progressive && pinned.visible && !pinned.waiting) {
          const a=video.getBoundingClientRect(), b=frame.getBoundingClientRect();
          if (pinned.clock===video.controls || !a.width || !a.height ||
              ['x','y','width','height'].some(k=>Math.abs(a[k]-b[k])>.5)) return close();
        }
        if (location.href!==pinned.locationAtStart || source()!==src ||
            video.mediaKeys || video.webkitKeys || video.srcObject || video.error || video.closest('.ad-showing,.ad-interrupting') ||
            document.pictureInPictureElement===video) close();
      },250);
      slot.events.signal.addEventListener('abort',()=>clearInterval(timer),{once:true});
    }
    video.after(wrapper);
    watch.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['src','hidden','controls']});
    // The private reader can reject an overlong carrier as soon as it
    // authenticates the movie index. Keep the live checks at commit and
    // during playback even when these initial clocks appear to match.
    if (progressive && follow && !pair && Number.isFinite(video.duration))
      return {hostSeconds:video.duration-slot.tail};
    return true;
  }
  async function commit(id,tag,duration) {
    if (slot?.tag !== tag || slot.id !== id || slot.visible) return false;
    const {video,wrapper,frame,src,source,clock,events} = slot;
    const match = await eligible(id,slot.pair);
    if (slot?.tag !== tag) return false;
    if (match?.plexRoute !== slot.plexRoute || match?.video !== video || match.grid?.tag !== slot.grid || !!match.clock !== !!clock || source() !== src) {close();return false;}
    if (slot.tail!==tail(match,slot.follow,slot.progressive,slot.pair)) {close();return false;}
    const end=duration+slot.tail;
    const css = getComputedStyle(video), box = video.getBoundingClientRect();
    const aligned = slot.grid && clock && ['static','relative','absolute','fixed'].includes(css.position) && slot.locationAtStart===location.href;
    if ((!aligned && !['static','relative'].includes(css.position)) || (!clock && !video.controls) ||
        (slot.grid && (slot.locationAtStart!==location.href || (clock && !aligned))) ||
        (!slot.follow && css.transform !== 'none')) {close();return false;}
    const display = css.display;
    if (document.pictureInPictureElement === video) {
      close(); return false;
    }
    wrapper.style.cssText = 'padding:0;border:0;box-sizing:border-box';
    for (const prop of ['margin','verticalAlign','position','top','left','right','bottom','alignSelf','gridArea','order'])
      wrapper.style[prop] = css[prop];
    wrapper.style.width=box.width+'px';
    wrapper.style.height=box.height+'px';
    wrapper.style.display=display === 'inline' ? 'inline-block' : display;
    slot.changed = !slot.progressive && !slot.follow;
    globalThis.veilSlotActive = true;
    if (slot.progressive && !clock) {
      // Keep the carrier's original element, box and clock intact while
      // rows arrive. Only the private frame is positioned. No player patch.
      Object.assign(wrapper.style,{position:'absolute',inset:'auto',margin:'0',
        top:'0',left:'0',display:'block'});
      const start=wrapper.getBoundingClientRect();
      wrapper.style.left=box.x-start.x+'px';
      wrapper.style.top=box.y-start.y+'px';
    } else if (clock) {
      // The original video remains the source of Jellyfin's native timing
      // and transport controls. Keep its rectangle and all OSD layers intact.
      if (!Number.isFinite(duration) || Math.abs(video.duration-end) > .25) {
        close();return false;
      }
      wrapper.style.cssText='position:absolute;inset:0;pointer-events:none;padding:0;margin:0;border:0';
      frame.tabIndex=-1;
      if (slot.follow) {
        wrapper.style.cssText='position:absolute;display:block;pointer-events:none;padding:0;margin:0;border:0;overflow:hidden;box-sizing:border-box';
        wrapper.style.zIndex=String(Math.max(0,parseInt(css.zIndex,10)||0));
        const active=slot;
        const track=()=>{
          if (slot!==active || events.signal.aborted) return;
          if (source()!==src || location.href!==active.locationAtStart || !fitVideo(active)) return close();
          active.animation=requestAnimationFrame(track);
        };
        if (!fitVideo(active)) {close();return false;}
        active.animation=requestAnimationFrame(track);
        events.signal.addEventListener('abort',()=>cancelAnimationFrame(active.animation),{once:true});
      } else if (!slot.progressive) video.style.setProperty('opacity','0','important');
    } else video.style.setProperty('display','none','important');
    const actual = frame.getBoundingClientRect();
    if (['x','y','width','height'].some(k=>Math.abs(box[k]-actual[k])>.5)) {
      close(); return false;
    }
    slot.visible = true;
    if (!clock) {
      if (!slot.progressive && !video.paused) video.pause();
      return {native:true};
    }
    // At commit the host is already several frames into the carrier.
    // Play the original from zero and retain that lead as a read buffer.
    // Once authenticated, seek the silent carrier back exactly once. A
    // viewer seek always wins. Only touch the same authorized, live slot.
    let lead = slot.grid ? video.currentTime : 0;
    // Panel Grid matches the source duration. Leave its lead intact so
    // verified final samples keep playing after the carrier's ended event.
    const independent=!!(slot.grid && slot.progressive && slot.follow && !slot.pair &&
      match.grid?.panels===true && match.grid.step===8 && match.grid.progressive===true);
    const panelClock=independent ? gridPanelClock(video) : null;
    const state = (jump=false) => {
      const refilling=!!panelClock?.hold(jump);
      return {independent,jump:independent && jump,exhausted:independent && video.ended,
        time:independent ? Math.min(duration,video.currentTime) : Math.max(0,video.currentTime-lead),
        paused:video.paused || video.ended || refilling,refilling:refilling && !video.paused,
        rate:video.playbackRate,muted:video.muted,volume:video.volume};
    };
    const report = event => {
      if (slot?.tag !== tag) return;
      const validRoute=slot.grid ? slot.locationAtStart===location.href :
        slot.plexRoute ? slot.plexRoute===location.hash : /^#\/?video(?:\?|$)/.test(location.hash);
      if (!globalThis.veilActiveConfig?.surfaces[location.origin]?.includes(location.origin) || !validRoute) return close();
      if (slot.follow && !fitVideo(slot)) return close();
      const a=video.getBoundingClientRect(),b=frame.getBoundingClientRect();
      if (!a.width || !a.height || ['x','y','width','height'].some(k=>Math.abs(a[k]-b[k])>.5)) return close();
      if (source() !== src || video.mediaKeys || video.srcObject || (video.ended && !slot.grid) ||
          !Number.isFinite(video.duration) || Math.abs(video.duration-end) > .25) return close();
      ext.runtime.sendMessage({type:'surface-clock',tag,state:state(event?.type==='seeked')}).catch(close);
    };
    for (const event of ['play','pause','seeked','timeupdate','volumechange','ratechange','ended'])
      video.addEventListener(event,report,{signal:events.signal});
    slot.state=state;
    if (independent) slot.align=()=>{
      if (panelClock.verified()) report();
    };
    else if (slot.grid) {
      video.addEventListener('seeking',()=>{lead=0;},{signal:events.signal});
      slot.align=()=>{
        if (!lead || video.seeking) return;
        if (slot?.tag!==tag || slot.locationAtStart!==location.href || !video.isConnected ||
            video.mediaKeys || video.srcObject || video.error || source()!==src ||
            !Number.isFinite(video.duration) || Math.abs(video.duration-duration)>.25) return close();
        const t=state().time;
        lead=0;
        try { video.currentTime=t; } catch { close(); }
      };
      if (!slot.progressive) slot.align();
      if (slot?.tag!==tag) return false;
    }
    return {clock:state()};
  }
  ext.runtime.onMessage.addListener((msg,sender,respond) => {
    if (!fromPlayer(sender, ext) ||
        msg?.origin!==location.origin || !/^[a-f0-9]{64}$/.test(msg.tag)) return;
    if (msg.type==='surface-close') {
      if (slot?.tag===msg.tag) close();
      respond(true);
      return;
    }
    if (slot?.visible && slot.clock && slot.tag===msg.tag && slot.id===msg.id) {
      const current=slot;
      if (msg.type==='surface-verified' && current.progressive && current.grid) {
        current.align();
        respond(slot===current);
        return;
      }
      if (msg.type==='surface-prompt' && !current.waiting) {
        current.waiting=true;
        current.resume=!current.video.paused;
        current.video.pause();
        // Web's transparent transport layer receives clicks above the
        // video. Expose only the real Play button in the same rectangle.
        // Keep the same frame, document and port. The rest of the stock
        // controls continue to receive pointer input.
        const frame=current.frame, box=current.video.getBoundingClientRect();
        current.css=frame.style.cssText;
        try {
          frame.popover='manual';
          Object.assign(frame.style,{position:'fixed',inset:'auto',top:box.y+'px',left:box.x+'px',
            margin:'0',padding:'0',boxSizing:'border-box',width:box.width+'px',height:box.height+'px',
            pointerEvents:'auto',clipPath:'inset(max(0px, 50% - 34px) max(0px, 50% - 94px) round 34px)'});
          frame.tabIndex=0;
          frame.showPopover();
          const r=frame.getBoundingClientRect();
          if (['x','y','width','height'].some(k=>Math.abs(r[k]-box[k])>.5)) throw Error();
          if (!current.follow && !current.progressive) current.video.style.setProperty('opacity','1','important');
          respond(true);
        } catch {
          close();
          respond(false);
        }
        return;
      }
      if (msg.type==='surface-resume' && current.waiting) {
        current.waiting=false;
        if (current.frame.matches(':popover-open')) current.frame.hidePopover();
        current.frame.removeAttribute('popover');
        current.frame.style.cssText=current.css;
        current.frame.tabIndex=-1;
        if (!current.follow && !current.progressive) current.video.style.setProperty('opacity','0','important');
        const resume=current.resume ? current.video.play() : Promise.resolve();
        resume.then(()=>respond(slot===current && current.state()),()=>respond(false));
        return true;
      }
    }
    if (!['surface-stage','surface-commit'].includes(msg.type)) return;
    const access = globalThis.veilMediaOrigin.standard
      ? ext.runtime.sendMessage({type:'veil-can-observe'})
      : ext.storage.local.get('enabled').then(record => !!record.enabled?.[location.origin]);
    access.then(allowed=>{
      if (!allowed || (globalThis.veilMediaOrigin.standard && !globalThis.veilObserver)) return false;
      return msg.type==='surface-stage' ? stage(msg.id,msg.tag,msg.pair,msg.grid) : commit(msg.id,msg.tag,msg.duration);
    }).then(respond,()=>respond(false));
    return true;
  });
  ext.storage.onChanged.addListener((changes,area)=>{
    if (area==='local' && changes.directItems && slot?.pair) close();
    if (area!=='local') return;
    if (globalThis.veilMediaOrigin.standard) {
      if (changes.detectionPaused?.newValue || changes.siteAccessEpoch) close();
    } else if (changes.enabled && !changes.enabled.newValue?.[location.origin]) close();
  });
  window.addEventListener('pagehide',close);
  window.addEventListener('resize',()=>{
    if (!slot?.follow || (slot.visible && !fitVideo(slot))) close();
  });
  for (const event of ['popstate','hashchange']) window.addEventListener(event,()=>{
    if (slot?.grid && location.href!==slot.locationAtStart) close();
  });
  for (const event of ['loadstart','emptied','encrypted','enterpictureinpicture','play'])
    document.addEventListener(event,e=>{if (slot?.visible && slot.video===e.target && (!slot.clock || event!=='play')) close();},true);
})();
