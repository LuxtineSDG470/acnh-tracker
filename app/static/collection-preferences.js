/* Restore collection filters before cards can paint. Ordinary navigation uses
 * an explicit filtered URL, avoiding the former unfiltered page + reload. */
(function () {
  'use strict';
  const filterFields = new Set(['q','month','status','season','sort','hemisphere','location','rarity','size','movement','type','kind','sources']);
  function categoryOf(path) {
    return /^\/collections\/(fish|bugs|deepsea|fossil|art|diy)$/.exec(path)?.[1];
  }
  function filterQuery(search) {
    const params = new URLSearchParams(search);
    for (const key of [...params.keys()]) if (!filterFields.has(key)) params.delete(key);
    return params.size ? '?' + params.toString() : '';
  }
  function start(config) {
    if (!config.filterInstall || !config.filterUser) return;
    const prefix = `acnh-tracker:filters:${config.filterInstall}:${config.filterUser}:`;
    function saved(category) {
      try { return filterQuery(localStorage.getItem(prefix + category) || ''); }
      catch (_) { return ''; }
    }
    function remember(url) {
      const category = categoryOf(url.pathname);
      if (!category || !url.search || url.origin !== location.origin) return;
      const query = filterQuery(url.search);
      if (!query) return;
      try { localStorage.setItem(prefix + category, query); } catch (_) {}
    }
    function restore(url) {
      const category = categoryOf(url.pathname);
      if (url.origin === location.origin && category && !url.search && !url.hash) url.search = saved(category);
      return url;
    }
    function updateLinks() {
      for (const link of document.querySelectorAll('a[href]')) {
        // Track links that originally had no filters, so later edits update
        // those links, but never rewrite deliberately filtered links.
        if (!link.dataset.savedFilterLink) {
          const url = new URL(link.href, location.href);
          if (url.origin !== location.origin || !categoryOf(url.pathname) || url.search || url.hash) continue;
          link.dataset.savedFilterLink = url.pathname;
        }
        link.href = restore(new URL(link.dataset.savedFilterLink, location.origin)).href;
      }
    }
    // On collection pages only, run synchronously in <head>. If a saved URL
    // is needed, suppress the stale collection layout before it exists.
    if (config.filterCategory) {
      const current = new URL(location.href);
      const target = restore(new URL(current.href));
      let clockCorrection = false;
      try {
        const zone = config.clockMode === 'manual' ? config.clockZone : Intl.DateTimeFormat().resolvedOptions().timeZone;
        const month = Number(new Intl.DateTimeFormat('en-US',{timeZone:zone,month:'numeric'}).format(new Date()));
        function writeCookie(name, value, maxAge) {
          const pair = name + '=' + encodeURIComponent(value);
          const present = () => document.cookie.split(/;\s*/).includes(pair);
          if (present()) return false;
          document.cookie = `${pair}; Path=/; Max-Age=${maxAge}; SameSite=Lax${location.protocol==='https:'?'; Secure':''}`;
          return present();
        }
        if (zone && config.clockMode !== 'manual') {
          const changed = writeCookie('acnh_device_timezone',zone,31536000);
          clockCorrection = changed && zone !== config.clockZone;
        }
        if (zone) {
          const changed = writeCookie('acnh_clock_month',zone+'|'+month,3600);
          clockCorrection ||= changed && Boolean(config.clockMonth) && Number(config.clockMonth)!==month;
        }
      } catch (_) { /* Use the server clock if browser clock/cookies fail. */ }
      if (target.href !== current.href || clockCorrection) {
        document.documentElement.classList.add('collection-redirect');
        location.replace(target.href);
        return;
      }
      remember(current);
    }
    window.acnhCollectionPreferences = {save(url) { remember(new URL(url,location.origin)); updateLinks(); }};
    document.addEventListener('DOMContentLoaded', updateLinks);
    // Covers new links inserted after an AJAX update and bfcache restoration.
    document.addEventListener('acnh:collection-updated',updateLinks);
    window.addEventListener('pageshow',updateLinks);
  }
  if (typeof module !== 'undefined') module.exports={categoryOf,filterQuery,start};
  else start(document.currentScript.dataset);
})();
