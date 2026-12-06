/* Browser clock drives catch badges; server receives a validated IANA zone for
 * seasonal filtering, checklist dates and no-JS fallback. No account changes. */
(function () {
  'use strict';
  const {deviceZone, activeZone, partsFor, writeCookie} = typeof module !== 'undefined' ? require('./clock-utils.js') : globalThis.acnhClock;
  function eligible(schedule, month, minute) {
    return Array.isArray(schedule) && Array.isArray(schedule[month-1]) && schedule[month-1].some(([start,end])=>start<=minute && minute<end);
  }
  function eventStatus(start,end,today) {
    return today<start?'upcoming':today>end?'past':'active';
  }
  function updateEvents(today) {
    const calendar=document.getElementById('event-calendar');
    if (!calendar) return;
    if (calendar.dataset.renderedDate===today) return;
    calendar.dataset.renderedDate=today;
    const mode=calendar.dataset.eventStatus;
    let count=0;
    document.querySelectorAll('[data-event-start][data-event-end]').forEach(card=>{
      const status=eventStatus(card.dataset.eventStart,card.dataset.eventEnd,today);
      const tag=card.querySelector('[data-event-state]');
      tag.classList.remove('active','upcoming','past'); tag.classList.add(status);
      tag.textContent={active:'Current',upcoming:'Upcoming',past:'Ended'}[status];
      card.hidden=(mode==='active'&&status!=='active')||(mode==='upcoming'&&status==='past');
      if (!card.hidden) count++;
    });
    const empty=document.getElementById('event-empty'); if(empty) empty.hidden=count>0;
    const label=document.getElementById('event-count'); if(label) label.textContent=`${count} event windows`;
  }
  function start() {
    const body = document.body;
    if (!body.dataset.user) return;
    const manual = body.dataset.clockMode === 'manual';
    function syncZone() {
      try {
        const zone = deviceZone();
        if (!zone || zone === body.dataset.deviceZone) return false;
        const changed = writeCookie(document,location,'acnh_device_timezone',zone,31536000);
        if (changed && !manual && zone !== body.dataset.clockZone) { location.reload(); return true; }
        if (document.cookie.split(/;\s*/).includes('acnh_device_timezone='+encodeURIComponent(zone))) body.dataset.deviceZone = zone;
      } catch (_) { /* Browser cookies/Intl unavailable; retain server fallback. */ }
      return false;
    }
    function update() {
      if (syncZone()) return;
      try {
        const zone = activeZone(body.dataset);
        const date = new Date();
        const p = partsFor(date,zone);
        const minute = Number(p.hour)*60+Number(p.minute);
        updateEvents(`${p.year}-${p.month}-${p.day}`);
        if (document.getElementById('island-today')) document.dispatchEvent(new CustomEvent('acnh:clock-tick', {detail:{day:`${p.year}-${p.month}-${p.day}`,month:Number(p.month),minute}}));
        // A device clock may cross midnight or differ from the host's clock.
        // Keep automatic month filtering aligned without changing explicit filters.
        try { if (zone === body.dataset.clockZone) {
          if (writeCookie(document,location,'acnh_clock_month',zone+'|'+Number(p.month),3600)) {
            const shown = document.getElementById('collection-results')?.dataset.clockMonth;
            if (shown && Number(shown)!==Number(p.month)) { location.reload(); return; }
          }
        }
        } catch (_) { /* Cookie access is optional for live badges. */ }
        document.querySelectorAll('[data-catch-schedule]').forEach(tag=>{
          try { tag.hidden = !eligible(JSON.parse(tag.dataset.catchSchedule), Number(p.month), minute); } catch (_) { tag.hidden=true; }
        });
        const formatted = new Intl.DateTimeFormat(undefined,{timeZone:zone,year:'numeric',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'}).format(date);
        const offset = new Intl.DateTimeFormat('en-US',{timeZone:zone,timeZoneName:'longOffset'}).formatToParts(date).find(v=>v.type==='timeZoneName')?.value || '';
        document.querySelectorAll('[data-clock-readout]').forEach(el=>el.textContent=`${formatted} · ${zone || 'Device local time'} (${offset})`);
        document.querySelectorAll('[data-clock-source]').forEach(el=>el.textContent=manual?'Manual zone override · device clock':'Automatic · this device’s clock and time zone');
      } catch (_) { /* Keep server-rendered values if Intl is unsupported. */ }
    }
    update();
    setInterval(update,1000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)update();});
    window.addEventListener('focus',update);
    document.addEventListener('acnh:collection-updated',update);
  }
  if (typeof module !== 'undefined') module.exports={partsFor,eligible,eventStatus};
  else document.addEventListener('DOMContentLoaded',start);
})();
