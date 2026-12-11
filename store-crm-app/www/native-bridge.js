/* ─────────────────────────────────────────────────────────────
   휴대폰 매장 고객관리 — 안드로이드 앱 브리지
   원본 화면(index.html)은 그대로 두고, 앱에서만 필요한 것만 이 파일 하나로 붙인다.

   1) D-Day 반복 알람 : 미처리 일정 목록을 기기 안 알람(AlarmManager)에 넘긴다
   2) 백업           : 내보내기 → 폰 공유 시트, 가져오기 → 파일 선택기 (JSON 형식 그대로)
   3) 알림 탭        : 알림을 누르면 그 고객 카드가 열린다
   4) 알람 설정 안내  : 권한·정확한 알람·배터리 예외 상태를 보여 주고 설정 화면을 연다
   5) 뒤로가기       : 창(모달)이 열려 있으면 그것만 닫고, 없으면 앱을 종료한다

   웹 브라우저(PC·미니앱)에서 열면 이 파일은 곧바로 끝나 아무 일도 하지 않는다.
   고객 정보는 기기 안(localStorage·SharedPreferences)에만 있고 어디로도 보내지 않는다.
   ───────────────────────────────────────────────────────────── */
(function () {
  'use strict';

  var Cap = window.Capacitor;
  var isNative = !!(Cap && typeof Cap.isNativePlatform === 'function' && Cap.isNativePlatform());
  var Plugins = (Cap && Cap.Plugins) || {};
  var Alarm = isNative ? Plugins.StoreAlarm : null;
  /* @capacitor/app 은 화면 번들에 따로 넣지 않았으므로, Plugins.App 이 없으면 직접 만든다
     (Capacitor.registerPlugin). 이렇게 해야 뒤로가기 이벤트가 JS 로 들어온다. */
  var AppPlugin = null;
  if (isNative) {
    try {
      AppPlugin = Plugins.App || (typeof Cap.registerPlugin === 'function' ? Cap.registerPlugin('App') : null);
    } catch (e) { AppPlugin = null; }
  }

  /* ── 안드로이드 뒤로가기 ─────────────────────────────────
     · 앱 안에 창(모달)이 열려 있으면 그 창만 닫는다.
     · 닫을 창이 없으면 앱을 종료한다(탭 이동은 하지 않는다).
     네이티브(MainActivity)는 window.__crmHandleBack() 의 결과를 보고 종료 여부를 정하고,
     @capacitor/app 의 backButton 이벤트도 같은 함수를 쓴다. */
  var backLastAt = 0;
  var backClosedModal = false;

  function closeTopModal() {
    var modal = document.getElementById('modal');
    if (!modal || modal.hidden) return false;
    var d = window.__crmDebug;
    if (d && typeof d.closeModal === 'function') {
      d.closeModal();
    } else {
      modal.hidden = true;
      document.body.classList.remove('is-modal');
    }
    return true;
  }

  /* true  → 앱 안에서 처리했다(창을 닫았다) = 앱을 끄지 않는다
     false → 닫을 창이 없다 = 앱을 종료한다 */
  window.__crmHandleBack = function () {
    var now = Date.now();
    if (backClosedModal && now - backLastAt < 400) return true; /* 같은 누름이 두 경로로 들어온 경우 */
    backLastAt = now;
    backClosedModal = closeTopModal();
    return backClosedModal;
  };

  if (AppPlugin && typeof AppPlugin.addListener === 'function') {
    try {
      AppPlugin.addListener('backButton', function () {
        if (window.__crmHandleBack()) return;
        try { if (AppPlugin.exitApp) AppPlugin.exitApp(); } catch (e) { }
      });
    } catch (e) { /* 네이티브(MainActivity) 쪽 처리만으로도 동작한다 */ }
  }

  window.StoreCRMApp = { native: !!Alarm };
  if (!isNative || !Alarm) return;

  var state = { lastSig: '', lastStatus: null, timer: null, cardsBuilt: false };

  function dbg() { return window.__crmDebug || null; }

  function call(method, args) {
    try {
      if (!Alarm || typeof Alarm[method] !== 'function') {
        return Promise.reject(new Error('이 앱 버전에는 ' + method + ' 기능이 없습니다.'));
      }
      return Promise.resolve(Alarm[method](args || {}));
    } catch (e) {
      return Promise.reject(e);
    }
  }

  function pad2(n) { return String(n).padStart(2, '0'); }
  function todayISO() {
    var d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  /* ── 1. 알람에 넘길 일정 목록 ───────────────────────────── */

  function collectTasks(d) {
    var st = d && d.state;
    if (!st || !Array.isArray(st.tasks)) return [];
    var byId = {};
    (st.customers || []).forEach(function (c) { byId[c.id] = c; });
    var types = d.TASK_TYPES || {};
    var out = [];
    st.tasks.forEach(function (t) {
      if (!t || t.done) return;
      var c = byId[t.customerId];
      if (!c) return;
      var due = String(t.dueDate || '');
      if (!/^\d{4}-\d{2}-\d{2}$/.test(due)) return;
      var ty = types[t.type] || { label: '일정' };
      var title = String(t.title || '').trim();
      out.push({
        id: String(t.id || ''),
        customerId: String(c.id || ''),
        name: String(c.name || ''),
        type: String(t.type || ''),
        typeLabel: String(ty.label || '일정'),
        title: (title && title !== ty.label) ? title : '',
        dueDate: due
      });
    });
    out.sort(function (a, b) {
      return (a.dueDate < b.dueDate ? -1 : a.dueDate > b.dueDate ? 1 : 0);
    });
    return out;
  }

  function pushTasks() {
    var d = dbg();
    if (!d) return;
    var tasks = collectTasks(d);
    var sig = JSON.stringify(tasks);
    if (sig === state.lastSig) return;
    state.lastSig = sig;
    call('sync', { tasks: tasks }).then(function (st) {
      if (st) { state.lastStatus = st; renderStatus(st); applyInsets(st); }
    }).catch(function (e) {
      state.lastSig = ''; // 다음 차례에 다시 시도
      console.warn('[store-crm] 알람 예약 실패:', e && e.message ? e.message : e);
    });
  }

  /* ── 2. 알람 탭으로 들어온 고객 열기 ─────────────────────── */

  function openTargetOnce() {
    if (document.visibilityState !== 'visible') return;
    call('consumeOpenTarget').then(function (t) {
      if (!t || !t.customerId) return;
      var d = dbg();
      if (!d || typeof d.openCustomer !== 'function') return;
      setTimeout(function () { d.openCustomer(t.customerId); }, 120);
    }).catch(function () { });
  }

  /* ── 3. 화면 위쪽 여백(상태 표시줄) ──────────────────────── */

  function applyInsets(st) {
    var top = st && Number(st.statusBarHeight) ? Number(st.statusBarHeight) : 0;
    var bottom = st && Number(st.navBarHeight) ? Number(st.navBarHeight) : 0;
    var el = document.getElementById('crmNativeStyle');
    if (!el) {
      el = document.createElement('style');
      el.id = 'crmNativeStyle';
      document.head.appendChild(el);
    }
    el.textContent =
      (top > 0 ? '.topbar{padding-top:calc(16px + ' + top + 'px) !important}' +
        '@media (min-width:781px){.topbar{padding-top:calc(22px + ' + top + 'px) !important}}' : '') +
      (bottom > 0 ? '.toast{bottom:calc(20px + ' + bottom + 'px)}' +
        '.modal{padding-bottom:calc(16px + ' + bottom + 'px)}' : '');
  }

  /* ── 4. 알람 설정 카드 · 알림 꺼짐 안내 ──────────────────── */

  function buildCards() {
    if (state.cardsBuilt) return;

    var grid = document.querySelector('.tools-grid');
    if (grid && !document.getElementById('crmNativeCard')) {
      var card = document.createElement('section');
      card.className = 'card tool';
      card.id = 'crmNativeCard';
      card.innerHTML =
        '<h3>알람 · 알림 설정</h3>' +
        '<p>D-Day가 된 고객은 <b>영업일 10시 · 12시 · 14시 · 16시 · 18시</b>에 알람이 울립니다. ' +
        '앱에서 그 일정의 <b>완료</b>를 누르면 그 알람이 꺼지고, 미처리 일정이 없으면 알람도 멈춥니다.</p>' +
        '<div class="tool__btns">' +
        '<button class="btn btn--sm" type="button" data-crm="notif">알림 허용</button>' +
        '<button class="btn btn--sm" type="button" data-crm="test">알림 테스트</button>' +
        '<button class="btn btn--sm" type="button" data-crm="exact">정확한 알람 허용</button>' +
        '<button class="btn btn--sm" type="button" data-crm="battery">배터리 예외</button>' +
        '</div>' +
        '<p class="tool__meta" id="crmNativeStatus" style="white-space:pre-line">확인 중…</p>';
      grid.insertBefore(card, grid.firstChild);
      card.addEventListener('click', function (ev) {
        var b = ev.target.closest('[data-crm]');
        if (!b) return;
        var what = b.getAttribute('data-crm');
        var p;
        if (what === 'notif') p = call('requestNotifications');
        else if (what === 'test') p = call('testNotification');
        else if (what === 'exact') p = call('openExactAlarmSettings').then(function () { return null; });
        else p = call('openBatterySettings').then(function () { return null; });
        p.then(function (st) {
          if (st) { state.lastStatus = st; renderStatus(st); }
          else { refreshStatus(); }
        }).catch(function (e) { setStatusText(e && e.message ? e.message : '설정을 열지 못했습니다.'); });
      });
    }

    var todo = document.querySelector('#panel-todo .todo-grid');
    if (todo && !document.getElementById('crmNotifBanner')) {
      var banner = document.createElement('div');
      banner.className = 'banner';
      banner.id = 'crmNotifBanner';
      banner.hidden = true;
      banner.style.margin = '0 0 12px';
      banner.innerHTML = '<span>알람이 꺼져 있습니다. 알림을 허용해야 D-Day 알람이 울립니다.</span>' +
        '<button type="button" data-crm="notif">알림 허용</button>';
      banner.addEventListener('click', function (ev) {
        if (!ev.target.closest('[data-crm]')) return;
        call('requestNotifications').then(function (st) {
          if (st) { state.lastStatus = st; renderStatus(st); }
        }).catch(function () { });
      });
      var panel = document.querySelector('#panel-todo');
      if (panel) panel.insertBefore(banner, panel.firstChild);
    }

    state.cardsBuilt = true;
  }

  function setStatusText(txt) {
    var el = document.getElementById('crmNativeStatus');
    if (el) el.textContent = txt;
  }

  function renderStatus(st) {
    if (!st) return;
    var parts = [];
    if (st.nextAtText) {
      parts.push('다음 알람 ' + st.nextAtText);
    } else {
      parts.push('예약된 알람 없음');
    }
    parts.push('미처리 ' + (st.pendingCount || 0) + '건');
    if (st.dueCount) parts.push('D-Day ' + st.dueCount + '건');
    setStatusText(parts.join(' · ') + '\n' +
      '알림 ' + (st.notifications ? '허용' : '꺼짐') +
      ' · 정확한 알람 ' + (st.exactAlarm ? '허용' : '제한(대략 시각)') +
      ' · 배터리 ' + (st.batteryExempt ? '예외' : '예외 아님'));

    var banner = document.getElementById('crmNotifBanner');
    if (banner) banner.hidden = !!st.notifications;
  }

  function refreshStatus() {
    call('getStatus').then(function (st) {
      if (!st) return;
      state.lastStatus = st;
      renderStatus(st);
      applyInsets(st);
      maybeAskPermission(st);
    }).catch(function () { });
  }

  /** 앱을 처음 열었는데 알림이 꺼져 있으면 한 번만 권한을 요청한다. */
  function maybeAskPermission(st) {
    if (!st || st.notifications) return;
    try {
      if (localStorage.getItem('crmNativeAskNotif') === '1') return;
      localStorage.setItem('crmNativeAskNotif', '1');
    } catch (e) { return; }
    setTimeout(function () {
      call('requestNotifications').then(function (next) {
        if (next) { state.lastStatus = next; renderStatus(next); }
      }).catch(function () { });
    }, 1200);
  }

  /* ── 5. 백업: 공유 시트 / 파일 선택기 ────────────────────── */

  function fileName() {
    return '휴대폰-매장-고객관리-백업-' + todayISO() + '.json';
  }

  function doExport() {
    var d = dbg();
    if (!d || typeof d.exportJSON !== 'function') return;
    window.__crmBackupText = null;
    window.__crmNativeExport = true;
    try {
      d.exportJSON();
    } finally {
      window.__crmNativeExport = false;
    }
    var text = window.__crmBackupText;
    if (!text) return; // 내보낼 고객이 없으면 앱이 안내 문구를 띄운다
    call('shareBackup', { text: text, filename: fileName() }).catch(function (e) {
      setStatusText('백업 파일을 보내지 못했습니다: ' + (e && e.message ? e.message : ''));
    });
  }

  function doImport() {
    call('pickBackup').then(function (res) {
      if (!res || res.cancelled || !res.text) return;
      var name = res.name || 'backup.json';
      var file;
      try {
        file = new File([res.text], name, { type: 'application/json' });
      } catch (e) {
        file = new Blob([res.text], { type: 'application/json' });
        file.name = name;
      }
      var d = dbg();
      if (d && typeof d.onImportFile === 'function') d.onImportFile(file);
    }).catch(function (e) {
      setStatusText('파일을 가져오지 못했습니다: ' + (e && e.message ? e.message : ''));
    });
  }

  document.addEventListener('click', function (ev) {
    var el = ev.target.closest ? ev.target.closest('[data-action]') : null;
    if (!el) return;
    var a = el.getAttribute('data-action');
    if (a === 'export') {
      ev.preventDefault();
      ev.stopPropagation();
      doExport();
    } else if (a === 'import') {
      ev.preventDefault();
      ev.stopPropagation();
      doImport();
    }
  }, true);

  /* ── 7. 시작 ───────────────────────────────────────────── */

  function tick() {
    buildCards();
    pushTasks();
    openTargetOnce();
  }

  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') {
      state.lastSig = ''; // 앱으로 돌아오면 한 번 더 맞춘다
      tick();
      refreshStatus();
    }
  });

  function start() {
    buildCards();
    pushTasks();
    refreshStatus();
    openTargetOnce();
    // 일정을 완료 처리하면 바로 알람을 끄도록 짧게 지켜본다.
    state.timer = setInterval(tick, 2000);
  }

  if (document.readyState === 'complete' || document.readyState === 'interactive') {
    setTimeout(start, 200);
  } else {
    document.addEventListener('DOMContentLoaded', function () { setTimeout(start, 200); });
  }
})();
