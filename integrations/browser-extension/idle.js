'use strict';
const lockChoices = [1, 5, 15, 30, 60];
const minutesFor = value => lockChoices.includes(value) ? value : 15;

// Use elapsed time as well as a timer. Background tabs can be throttled,
// suspended, or restored after the computer has slept.
function idleLock(expire, report) {
  let minutes = 15, timer, start = null, monotonic;
  function stop() {
    clearTimeout(timer);
    timer = undefined;
    start = null;
  }
  function remaining() {
    return minutes * 60000 - Math.max(Date.now() - start, performance.now() - monotonic);
  }
  function check() {
    if (start === null || remaining() > 0) return true;
    stop();
    expire();
    return false;
  }
  // Keep the toolbar's default tooltip current during a bounded session.
  // An interrupted browser process always comes back locked.
  function schedule() {
    if (start !== null) timer = setTimeout(() => {
      if (check()) {
        report(Math.ceil(remaining() / 1000));
        schedule();
      }
    }, Math.min(15000, Math.max(1, remaining())));
  }
  function begin() {
    start = Date.now();
    monotonic = performance.now();
    if (timer === undefined) schedule();
  }
  function activity() {
    if (start !== null && check()) begin();
  }
  function configure(value) {
    check();
    minutes = minutesFor(value);
    if (check() && start !== null) {
      clearTimeout(timer);
      report(Math.ceil(remaining() / 1000));
      schedule();
    }
  }
  return {begin, activity, configure, check, stop, minutes:() => minutes};
}
