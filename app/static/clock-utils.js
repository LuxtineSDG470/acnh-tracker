/* Shared browser clock and cookie rules, including the pre-render filter check. */
(function () {
  'use strict';
  const deviceZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;
  const activeZone = (config) => config.clockMode === 'manual' ? config.clockZone : deviceZone();
  const formatters = new Map();
  function partsFor(date, zone) {
    if (!formatters.has(zone)) formatters.set(zone, new Intl.DateTimeFormat('en-US', {timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}));
    return Object.fromEntries(formatters.get(zone).formatToParts(date).map(p=>[p.type,p.value]));
  }
  function writeCookie(doc, loc, name, value, maxAge) {
    const pair = name + '=' + encodeURIComponent(value);
    const present = () => doc.cookie.split(/;\s*/).includes(pair);
    if (present()) return false;
    doc.cookie = `${pair}; Path=/; Max-Age=${maxAge}; SameSite=Lax${loc.protocol==='https:'?'; Secure':''}`;
    return present();
  }
  const windowActive = (windows, minute) => Array.isArray(windows) && windows.some(([start,end])=>start<=minute && minute<end);
  const api = {deviceZone, activeZone, partsFor, writeCookie, windowActive};
  if (typeof module !== 'undefined' && typeof require === 'function') module.exports = api;
  else globalThis.acnhClock = api;
})();
