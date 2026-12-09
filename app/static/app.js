/* Progressive enhancement: the Flask forms continue working without JavaScript.
   Keep the server authoritative for saved collection state and filter results. */
document.addEventListener('DOMContentLoaded', () => {
  // Mobile navigation is independent of the page's collection widgets.
  const mobileToggle = document.querySelector('#mobile-menu-toggle');
  const mobileMenu = document.querySelector('#mobile-menu');
  const mobileBackdrop = document.querySelector('#mobile-menu-backdrop');
  const mobileClose = document.querySelector('#mobile-menu-close');
  function setMobileMenu(open) {
    if (!mobileToggle || !mobileMenu || !mobileBackdrop) return;
    mobileMenu.hidden = !open;
    mobileBackdrop.hidden = !open;
    mobileToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    mobileToggle.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
    if (open) mobileClose?.focus();
    else mobileToggle.focus();
  }
  mobileToggle?.addEventListener('click', () => setMobileMenu(mobileMenu.hidden));
  mobileBackdrop?.addEventListener('click', () => setMobileMenu(false));
  mobileClose?.addEventListener('click', () => setMobileMenu(false));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && mobileMenu && !mobileMenu.hidden) setMobileMenu(false);
  });

  // Last-known checkmarks are scoped by account and collection to this browser.
  // This allows an OPEN collection page to remain usable if the Pi disconnects.
  // Unsynced changes are explicitly marked pending until the server confirms them.
  const offlineUser = document.body.dataset.user;
  const offlineInstall = document.body.dataset.install;
  const offlinePrefix = offlineUser && offlineInstall ? `acnh-tracker:offline:${offlineInstall}:${offlineUser}:` : null;
  const pendingKey = offlinePrefix ? `${offlinePrefix}pending` : null;
  const offlineStatus = document.querySelector('#offline-status');
  const offlineStatusMessage = document.querySelector('#offline-status-message');
  const offlineRetry = document.querySelector('#offline-retry');
  let syncing = false;
  function getStored(key) {
    if (!key) return {};
    try {
      const saved = JSON.parse(localStorage.getItem(key) || '{}');
      return saved && typeof saved === 'object' && !Array.isArray(saved) ? saved : {};
    } catch (_) { return {}; }
  }
  function setStored(key, value) {
    if (!key) return false;
    try {
      localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (_) { return false; }
  }
  function markOffline(message) {
    if (!offlineStatus) return;
    offlineStatus.hidden = false;
    if (offlineStatusMessage) offlineStatusMessage.textContent = message;
  }
  function markOnline() {
    if (offlineStatus) offlineStatus.hidden = true;
  }
  function cardSnapshotKey(category) { return offlinePrefix ? `${offlinePrefix}${category}` : null; }
  function changeCard(card, owned, stamp, label) {
    if (!card) return;
    const previousOwned = card.dataset.itemOwned === '1';
    if (previousOwned !== owned && card.dataset.fossilGroup) {
      for (const group of document.querySelectorAll('[data-skeleton]')) {
        if (group.dataset.skeleton !== card.dataset.fossilGroup) continue;
        const progress = group.querySelector('progress');
        const count = group.querySelector('[data-skeleton-count]');
        if (progress && count) {
          progress.value = Math.min(progress.max, Math.max(0, progress.value + (owned ? 1 : -1)));
          count.textContent = `${progress.value} / ${progress.max} pieces${progress.value === progress.max ? ' · Complete' : ''}`;
        }
      }
    }
    card.dataset.itemOwned = owned ? '1' : '0';
    card.classList.toggle('is-owned', owned);
    if (stamp !== undefined) {
      card.dataset.changedAt = stamp == null ? '' : String(stamp);
      const date = card.querySelector('[data-collection-date]');
      if (date && 'hidden' in date) {
        date.textContent = label || (stamp ? localChangeLabel(owned, stamp) : '');
        date.hidden = !date.textContent;
      }
    }
    const input = card.querySelector('input[name="have"]');
    const button = card.querySelector('.collect-button');
    if (input) input.value = owned ? '0' : '1';
    if (button) {
      button.classList.toggle('collected', owned);
      button.setAttribute('aria-pressed', owned ? 'true' : 'false');
      button.textContent = card.dataset.itemCategory === 'miles'
        ? (owned ? '✓ Complete' : '○ Incomplete')
        : ['villagers','special_npcs'].includes(card.dataset.itemCategory)
          ? (owned ? '✓ Met' : '+ Mark met')
          : card.dataset.itemCategory === 'construction'
            ? (owned ? '✓ Built' : '+ Mark built')
            : card.dataset.itemCategory === 'house_exteriors'
              ? (owned ? '✓ Used' : '+ Mark used')
              : card.dataset.itemCategory === 'paradise'
                ? (owned ? '✓ Complete' : '+ Mark complete')
            : (owned ? '✓ Collected' : '+ Mark collected');
    }
  }
  function localChangeLabel(owned, stamp) {
    const zone = globalThis.acnhClock?.activeZone(document.body.dataset);
    const formatted = new Date(stamp).toLocaleString(undefined, {timeZone:zone || undefined,
      year:'numeric',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'});
    return `${owned ? 'Collected' : 'Uncollected'} · ${formatted} (pending)`;
  }
  const undoPanel = document.querySelector('#collection-undo');
  const undoButton = document.querySelector('#collection-undo-button');
  const undoMessage = document.querySelector('#collection-undo-message');
  let lastChange = null, undoTimer;
  function hideUndo() {
    lastChange = null;
    if (undoPanel) undoPanel.hidden = true;
    if (undoTimer !== undefined) clearTimeout(undoTimer);
  }
  function offerUndo(category, name, before, stamp, confirmed) {
    if (!undoPanel || !stamp) return;
    hideUndo();
    lastChange = {category,name,before,stamp,confirmed};
    undoMessage.textContent = `${name} ${before ? 'uncollected' : 'collected'}${confirmed ? '' : ' (pending sync)'}`;
    undoPanel.hidden = false;
    undoTimer = setTimeout(hideUndo, 12000);
  }
  undoButton?.addEventListener('click', async () => {
    const action = lastChange;
    if (!action) return;
    const card = [...document.querySelectorAll('.item-card[data-item-name]')].find(c =>
      c.dataset.itemCategory === action.category && c.dataset.itemName === action.name);
    const pending = getStored(pendingKey)[queuedId(action.category, action.name)];
    // A newer pending action must not be reversed by an older notification.
    if (pending && pending.changed_at !== action.stamp) { hideUndo(); return; }
    if (!queueLocalChange(card, action.before, Math.max(Date.now(), action.stamp+1), action,
        pending ? undefined : action.stamp)) {
      alert('Undo could not be stored. Please change the item again manually.'); return;
    }
    hideUndo();
    if (navigator.onLine) await syncOfflineQueue();
  });
  document.querySelector('#collection-undo-dismiss')?.addEventListener('click',hideUndo);
  const milestonePanel = document.querySelector('#collection-milestone');
  let milestoneTimer;
  function showMilestones(messages) {
    if (!milestonePanel || !Array.isArray(messages) || !messages.length) return;
    document.querySelector('#milestone-message').textContent = '🏆 ' + messages.join(' · ');
    milestonePanel.hidden = false;
    clearTimeout(milestoneTimer);
    milestoneTimer = setTimeout(() => {milestonePanel.hidden = true;}, 10000);
  }
  document.querySelector('#milestone-dismiss')?.addEventListener('click', () => {milestonePanel.hidden = true; clearTimeout(milestoneTimer);});
  function saveCardSnapshot(card) {
    if (!card || !offlinePrefix) return;
    const {itemCategory: category, itemName: name} = card.dataset;
    if (!category || !name) return;
    const key = cardSnapshotKey(category);
    const records = getStored(key);
    records[name] = card.dataset.itemOwned === '1';
    setStored(key, records);
  }
  function cacheVisibleCards() {
    if (!offlinePrefix) return;
    const batches = new Map();
    for (const card of document.querySelectorAll('.item-card[data-item-name]')) {
      const {itemCategory: category, itemName: name, itemOwned} = card.dataset;
      if (!category || !name) continue;
      const key = cardSnapshotKey(category);
      if (!batches.has(key)) batches.set(key, getStored(key));
      batches.get(key)[name] = itemOwned === '1';
    }
    for (const [key, records] of batches) setStored(key, records);
  }
  function queuedId(category, name, variant) { return `${category}\u0000${name}` + (variant ? `\u0000${variant}` : ''); }
  function variationForms() {
    return [...document.querySelectorAll('form.variation-option[data-variant-id]')].filter(form => form.dataset.variantId);
  }
  function variationRef(form) {
    return {category:form.dataset.itemCategory, name:form.dataset.itemName, variant_id:form.dataset.variantId};
  }
  function changeVariation(form, owned, stamp) {
    form.dataset.variantOwned = owned ? '1' : '0';
    if (stamp !== undefined) form.dataset.changedAt = stamp == null ? '' : String(stamp);
    const input = form.querySelector('input[name="have"]');
    const button = form.querySelector('.collect-button');
    if (input) input.value = owned ? '0' : '1';
    if (button) {
      button.classList.toggle('collected', owned);
      button.setAttribute('aria-pressed', String(owned));
      button.textContent = (owned ? '✓ ' : '+ ') + form.dataset.variantLabel;
    }
    const forms = variationForms();
    const count = forms.filter(f => f.dataset.variantOwned === '1').length;
    const label = document.querySelector('[data-variation-count]');
    const progress = document.querySelector('#variations progress');
    if (label) label.textContent = `${count} / ${forms.length}`;
    if (progress) progress.value = count;
  }
  function applyOfflineQueueToCards() {
    const queued = getStored(pendingKey);
    document.querySelectorAll('.item-card[data-item-name]').forEach(card => {
      const {itemCategory: category, itemName: name} = card.dataset;
      const entry = queued[queuedId(category, name)];
      if (entry && typeof entry.owned === 'boolean') changeCard(card, entry.owned, entry.changed_at);
    });
    for (const form of variationForms()) {
      const ref = variationRef(form);
      const entry = queued[queuedId(ref.category,ref.name,ref.variant_id)];
      if (entry && typeof entry.owned === 'boolean') changeVariation(form, entry.owned, entry.changed_at);
    }
  }
  function queueLocalChange(card, owned, stamp=Date.now(), ref=null, expected=undefined) {
    if (!offlinePrefix || (!card && !ref)) return false;
    const {category,name,variant_id} = ref || {category:card.dataset.itemCategory,name:card.dataset.itemName};
    if (!category || !name) return false;
    const queued = getStored(pendingKey);
    queued[queuedId(category, name, variant_id)] = {category, name, variant_id, owned, changed_at:stamp, expected_changed_at:expected};
    if (!setStored(pendingKey, queued)) return false;
    if (variant_id) {
      if (card) changeVariation(card, owned, stamp);
    } else {
      changeCard(card, owned, stamp);
      saveCardSnapshot(card);
    }
    markOffline('Your checkmark is saved in this browser and is waiting to sync with the Pi.');
    return true;
  }
  function restoreCachedCheckmarks() {
    document.querySelectorAll('.item-card[data-item-name]').forEach(card => {
      const {itemCategory: category, itemName: name} = card.dataset;
      const cached = getStored(cardSnapshotKey(category));
      if (typeof cached[name] === 'boolean') changeCard(card, cached[name]);
    });
    applyOfflineQueueToCards();
  }
  async function syncOfflineQueue() {
    if (syncing || !pendingKey || !navigator.onLine) return;
    const queued = getStored(pendingKey);
    if (!Object.keys(queued).length) return;
    syncing = true;
    let completed = 0, conflicts = 0;
    const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
    try {
      if (!csrf) return;
      for (const [id, entry] of Object.entries(queued)) {
        if (!entry || !entry.category || !entry.name || typeof entry.owned !== 'boolean') continue;
        const form = new FormData();
        form.append('_csrf', csrf);
        form.append('category', entry.category);
        form.append('name', entry.name);
        form.append('have', entry.owned ? '1' : '0');
        form.append('offline_user', offlineUser);
        form.append('offline_install', offlineInstall);
        if (entry.variant_id) form.append('variant_id', entry.variant_id);
        if (entry.changed_at) form.append('changed_at', String(entry.changed_at));
        if (entry.expected_changed_at) form.append('expected_changed_at', String(entry.expected_changed_at));
        let response;
        try {
          response = await fetch(entry.variant_id ? '/collection/variation' : '/collection/set', {
            method:'POST', body:form, credentials:'same-origin',
            headers:{'Accept':'application/json'},
            signal:typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(10000) : undefined
          });
        } catch (_) { break; }
        if (!response.ok) {
          // Keep unrecognized/invalid variation actions for review; do not
          // let one removed or invalid choice block other queued checkmarks.
          if (entry.variant_id && [400,404].includes(response.status)) continue;
          break;
        }
        let result;
        try { result = await response.json(); }
        catch (_) { break; /* An expired login can return an HTML page. */ }
        if (!result.ok) break;
        showMilestones(result.milestones);
        // A change may have been edited in another tab while syncing. Never
        // remove a newer pending state that differs from this request.
        const latest = getStored(pendingKey);
        if (latest[id] && latest[id].owned === entry.owned && latest[id].changed_at === entry.changed_at) {
          if (result.conflict) conflicts++;
          if (!entry.variant_id && lastChange && lastChange.category === entry.category && lastChange.name === entry.name && lastChange.stamp === entry.changed_at) {
            if (result.conflict) hideUndo();
            else { lastChange.stamp = result.changed_at; lastChange.confirmed = true; undoMessage.textContent = `${entry.name} ${entry.owned ? 'collected' : 'uncollected'}`; }
          }
          if (entry.variant_id) {
            for (const form of variationForms()) {
              const ref = variationRef(form);
              if (queuedId(ref.category,ref.name,ref.variant_id) === id) changeVariation(form, Boolean(result.owned), result.changed_at);
            }
          } else {
            for (const card of document.querySelectorAll('.item-card[data-item-name]')) {
              if (card.dataset.itemCategory === entry.category && card.dataset.itemName === entry.name) {
                changeCard(card, Boolean(result.owned), result.changed_at, result.history_label); saveCardSnapshot(card);
              }
            }
          }
          delete latest[id];
          if (setStored(pendingKey, latest)) completed += 1;
          else break;
        }
      }
      const remaining = Object.keys(getStored(pendingKey)).length;
      if (remaining) markOffline(`${remaining} local checkmark change(s) pending. Retry after the Pi is reachable and you are signed in.`);
      else {
        markOnline();
        if (completed && results) await replaceCollectionResults(location.href);
      }
      if (completed) document.dispatchEvent(new Event('acnh:progress-synced'));
      if (conflicts) alert('A newer collection change was already saved on another device. Your current collection has been kept.');
    } finally { syncing = false; }
  }
  offlineRetry?.addEventListener('click', () => syncOfflineQueue());
  window.addEventListener('online', () => syncOfflineQueue());
  document.querySelector('#clear-offline-cache')?.addEventListener('click', () => {
    if (!offlinePrefix) return;
    if (!window.confirm('Clear offline checkmarks and pending changes for this account on this browser? Unsynced changes will be lost.')) return;
    if (syncing) { alert('A sync is in progress. Try again when it finishes.'); return; }
    try {
      for (const key of Object.keys(localStorage)) {
        if (key.startsWith(offlinePrefix)) localStorage.removeItem(key);
      }
    } catch (_) { alert('Browser storage is unavailable. The cache could not be cleared.'); return; }
    markOnline();
    alert('Browser-local offline data cleared. Your saved Pi data has not been changed.');
  });
  if (offlinePrefix) {
    // Cache states that the server rendered, then overlay any pending offline
    // changes. Never replace an unsynced user action with an older server value.
    cacheVisibleCards();
    applyOfflineQueueToCards();
    if (Object.keys(getStored(pendingKey)).length) {
      markOffline('Local checkmark changes are waiting to sync with your Pi.');
      setTimeout(syncOfflineQueue, 700);
    }
    setInterval(() => {
      if (!document.hidden && Object.keys(getStored(pendingKey)).length) syncOfflineQueue();
    }, 20000);
  }

  // Choose the browser's IANA zone without reading the server clock.
  document.querySelector('#detect-timezone')?.addEventListener('click', () => {
    const field = document.querySelector('#timezone-field');
    const zone = globalThis.acnhClock.deviceZone();
    if (field && zone) { field.value = ''; field.focus(); }
    else alert('Your browser did not provide a time zone. Enter an IANA zone manually.');
  });

  // An open automatic checklist should not show yesterday's tasks after midnight.
  const dailyChecklist = document.querySelector('#daily-checklist[data-reset-mode="automatic"]');
  if (dailyChecklist) {
    const checkNewDay = () => {
      if (document.hidden) return;
      try {
        const values = globalThis.acnhClock.partsFor(new Date(), dailyChecklist.dataset.timezone);
        const today = `${values.year}-${values.month}-${values.day}`;
        if (today !== dailyChecklist.dataset.day) window.location.reload();
      } catch (_) { /* Server timezone remains authoritative. */ }
    };
    document.addEventListener('visibilitychange', checkNewDay);
    setInterval(checkNewDay, 60000);
  }

  const filters = document.querySelector('#filters[data-category][data-user]');
  const filterDrawerToggle = document.querySelector('#filter-drawer-toggle');
  const filterDrawerBackdrop = document.querySelector('#filter-drawer-backdrop');
  const filterDrawerClose = document.querySelector('#filter-drawer-close');
  if (filters && filterDrawerToggle && filterDrawerBackdrop) {
    // CSS hides the drawer from the first paint. Initialize its closed
    // state and controls before making the trigger available.
    function setFilterDrawer(open, focusTrigger = false) {
      filters.classList.toggle('is-open', open);
      filterDrawerToggle.classList.toggle('is-open', open);
      filterDrawerToggle.setAttribute('aria-expanded', String(open));
      filterDrawerToggle.setAttribute('aria-label', open ? 'Close collection filters' : 'Open collection filters');
      filterDrawerToggle.title = open ? 'Hide filters' : 'Show filters';
      filterDrawerBackdrop.hidden = !open;
      filters.toggleAttribute('inert', !open);
      filters.setAttribute('aria-hidden', String(!open));
      document.body.classList.toggle('filter-drawer-open', open);
      if (open) filterDrawerClose?.focus({preventScroll: true});
      else if (focusTrigger) filterDrawerToggle.focus({preventScroll: true});
    }
    setFilterDrawer(false);
    filterDrawerToggle.addEventListener('click', () => {
      setFilterDrawer(filterDrawerToggle.getAttribute('aria-expanded') !== 'true', true);
    });
    filterDrawerClose?.addEventListener('click', () => setFilterDrawer(false, true));
    filterDrawerBackdrop.addEventListener('click', () => setFilterDrawer(false, true));
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && filterDrawerToggle.getAttribute('aria-expanded') === 'true') {
        setFilterDrawer(false, true);
      }
    });
    document.body.classList.add('filter-drawer-ready');
  }
  let results = document.querySelector('#collection-results');
  let inFlight = null;
  let requestSerial = 0;
  let debounce = null;

  async function replaceCollectionResults(url, {updateUrl = false, push = false} = {}) {
    if (!results) return false;
    if (inFlight) inFlight.abort();
    inFlight = new AbortController();
    const currentRequest = ++requestSerial;
    results.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(url, {
        credentials: 'same-origin', headers: {'Accept':'text/html'},
        signal: inFlight.signal
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      const nextResults = doc.querySelector('#collection-results');
      if (!nextResults) {
        // In particular, a timed-out session redirects to /login.
        window.location.assign(response.url || url);
        return false;
      }
      if (currentRequest !== requestSerial) return false;
      results.replaceWith(nextResults);
      results = nextResults;
      document.dispatchEvent(new Event('acnh:collection-updated'));
      cacheVisibleCards();
      applyOfflineQueueToCards();
      if (!Object.keys(getStored(pendingKey)).length) markOnline();
      const nextProgress = doc.querySelector('#collection-progress');
      const progress = document.querySelector('#collection-progress');
      if (nextProgress && progress) progress.replaceWith(nextProgress);
      if (updateUrl) {
        const stateUrl = new URL(url, location.origin);
        if (push) history.pushState(null, '', stateUrl);
        else history.replaceState(null, '', stateUrl);
        window.acnhCollectionPreferences?.save(stateUrl.href);
      }
      return true;
    } catch (error) {
      if (error.name === 'AbortError') return false;
      console.warn('Collection refresh failed:', error);
      if (results) results.setAttribute('data-refresh-error', 'true');
      restoreCachedCheckmarks();
      markOffline('Collection page unavailable. Showing saved browser checkmarks; the Pi may be offline.');
      return false;
    } finally {
      if (currentRequest === requestSerial && results) {
        results.setAttribute('aria-busy', 'false');
      }
    }
  }

  function urlFromFilters() {
    const url = new URL(filters.action || location.pathname, location.origin);
    const data = new FormData(filters);
    for (const [key, value] of data.entries()) {
      if (value !== '') url.searchParams.append(key, value);
    }
    return url;
  }

  if (filters && results) {
    const applyFilters = () => replaceCollectionResults(urlFromFilters().href, {updateUrl:true});
    filters.addEventListener('submit', event => { event.preventDefault(); clearTimeout(debounce); applyFilters(); });
    filters.addEventListener('input', event => {
      if (!event.target.matches('input[type="search"], input[name="q"]')) return;
      clearTimeout(debounce);
      debounce = setTimeout(applyFilters, 320);
    });
    filters.addEventListener('change', event => {
      if (event.target.name === 'q') return;
      if (event.target.name === 'sort' && ['collected_recent','collected_oldest','changed_recent'].includes(event.target.value)) {
        for (const [key,value] of Object.entries({status:event.target.value === 'changed_recent' ? 'all' : 'owned',month:'all',season:'all'})) {
          const field=filters.querySelector(`[name="${key}"]`); if(field) field.value=value;
        }
      }
      clearTimeout(debounce);
      applyFilters();
    });
    window.addEventListener('popstate', () => window.location.reload());
  }

  // A manually deleted/corrupt image should not leave a broken-image icon.
  document.addEventListener('error', event => {
    const img = event.target;
    if (!(img instanceof HTMLImageElement) || !img.classList.contains('item-artwork')) return;
    const fallback = document.createElement('div');
    fallback.className = 'item-artwork-placeholder';
    fallback.setAttribute('role', 'img');
    fallback.setAttribute('aria-label', 'Artwork unavailable');
    const icon = document.createElement('span');
    icon.textContent = '🖼️';
    const caption = document.createElement('small');
    caption.textContent = 'Artwork unavailable';
    if (img.closest('.item-card-miles')) {
      fallback.removeAttribute('role');
      fallback.removeAttribute('aria-label');
      caption.textContent = 'Full postcard unavailable';
      fallback.append(caption);
    } else {
      fallback.append(icon, caption);
    }
    img.replaceWith(fallback);
  }, true);

  // Click-to-collect works on cards inserted by a live filter update as well.
  document.addEventListener('click', event => {
    const pageLink = event.target.closest('a[data-collection-page]');
    if (pageLink && results && event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault();
      replaceCollectionResults(pageLink.href, {updateUrl:true, push:true});
      return;
    }
    const card = event.target.closest('.item-card');
    if (!card) return;
    if (event.target.closest('form, button, input, a, details, summary, select')) return;
    if (window.getSelection?.()?.toString()) return;
    card.querySelector('.collect-form button[type="submit"]')?.click();
  });

  // Event delegation matters: results are replaced after live filters/checkmarks.
  document.addEventListener('submit', async event => {
    const form = event.target;
    // Variation actions use the same account-scoped write-ahead queue even
    // online, so closing the browser during a request cannot lose an action.
    if (form.dataset?.variantId) {
      event.preventDefault();
      const ref = variationRef(form);
      const input = form.querySelector('input[name="have"]');
      const previous = getStored(pendingKey)[queuedId(ref.category,ref.name,ref.variant_id)];
      const stamp = Math.max(Date.now(), Number(form.dataset.changedAt || 0)+1, Number(previous?.changed_at || 0)+1);
      if (!input || !queueLocalChange(form, input.value === '1', stamp, ref)) {
        alert('Browser storage is unavailable. The variation change was not saved.');
        return;
      }
      if (navigator.onLine) await syncOfflineQueue();
      return;
    }
    if (!form.matches('.collect-form, .task-form')) return;
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (!button || button.disabled) return;
    button.disabled = true;
    let stamp = Date.now();
    try {
      const card = form.closest('.item-card');
      const itemValue = form.querySelector('input[name="have"]');
      if (card && itemValue) stamp = Math.max(stamp, Number(card.dataset.changedAt || 0)+1);
      // Never bypass a pending offline change for the same item. Doing so
      // would let the older queued value overwrite a newer online checkmark.
      if (card && itemValue && (syncing || getStored(pendingKey)[queuedId(card.dataset.itemCategory, card.dataset.itemName)])) {
        const before = itemValue.value === '0';
        if (!queueLocalChange(card, !before, stamp)) {
          alert('Browser storage is unavailable. The change was not saved.');
          return;
        }
        offerUndo(card.dataset.itemCategory, card.dataset.itemName, before, stamp, false);
        if (!syncing) await syncOfflineQueue();
        return;
      }
      const payload = new FormData(form);
      if (itemValue) payload.set?.('changed_at', String(stamp));
      const response = await fetch(form.action, {
        method:'POST', body:payload,
        headers:{'Accept':'application/json'}, credentials:'same-origin',
        signal:typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(12000) : undefined
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!data.ok) throw new Error('The update was not saved');
      showMilestones(data.milestones);
      const input = form.querySelector('input[name="have"], input[name="done"]');
      if (input?.name === 'have') {
        // Only change the UI after a successful server acknowledgement.
        const nowOwned = Boolean(data.owned);
        const wasOwned = input.value === '0';
        changeCard(card, nowOwned, data.changed_at, data.history_label);
        if (data.conflict) alert('A newer collection change was already saved.');
        else if (nowOwned !== wasOwned) offerUndo(card.dataset.itemCategory, card.dataset.itemName, wasOwned, data.changed_at, true);
        saveCardSnapshot(card);
        const progress = document.querySelector('#collection-progress');
        if (progress && nowOwned !== wasOwned) {
          const total = Number(progress.dataset.total);
          const owned = Number(progress.dataset.owned) + (nowOwned ? 1 : -1);
          if (Number.isFinite(total) && Number.isFinite(owned)) {
            progress.dataset.owned = String(owned);
            progress.textContent = `${owned} / ${total} collected · ${progress.textContent.split('·').slice(1).join('·').trim()}`;
            const remaining = document.querySelector('#collection-remaining');
            if (remaining) {
              remaining.dataset.remaining = String(total - owned);
              remaining.textContent = remaining.textContent.replace(/\d+ still to collect/, `${total - owned} still to collect`);
            }
          }
        }
        if (results) {
          // Refresh on the *current* filter/page so "Uncollected" membership,
          // group totals, pagination and progress all stay accurate.
          await replaceCollectionResults(window.location.href);
        }
      } else if (input?.name === 'done') {
        const done = input.value === '1';
        input.value = done ? '0' : '1';
        form.classList.toggle('done', done);
        form.querySelector('.task-check').textContent = done ? '✓' : '+';
      }
    } catch (error) {
      console.warn('Could not save item:', error);
      const card = form.closest('.item-card');
      const itemValue = form.querySelector('input[name="have"]');
      const isNetworkFailure = error instanceof TypeError || error.name === 'AbortError' || error.name === 'TimeoutError' || !navigator.onLine;
      const before = itemValue?.value === '0';
      if (card && itemValue && isNetworkFailure && queueLocalChange(card, !before, stamp)) {
        offerUndo(card.dataset.itemCategory, card.dataset.itemName, before, stamp, false);
        // This is explicitly pending; do not tell the user the Pi saved it.
      } else {
        alert('Could not save this change on the Pi. Please refresh or sign in again.');
      }
    } finally {
      button.disabled = false;
    }
  });
});
