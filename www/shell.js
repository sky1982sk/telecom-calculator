/* =============================================================================
   shell.js — 통신비 계산기 앱 껍데기
   · 두 계산기(phone.html / internet.html)를 iframe으로 동시에 살려 두고
     하단 탭으로 전환합니다. 전환해도 입력값·스크롤 위치가 유지됩니다.
   · 마지막으로 보던 계산기를 기억하고, 안드로이드 뒤로가기를 처리합니다.
   ========================================================================== */
(function () {
  'use strict';

  var STORE_KEY = 'telecomApp.v1';
  var VIEWS = ['phone', 'internet'];

  var appEl = document.getElementById('app');
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[data-view]'));
  var frames = {
    phone: document.getElementById('view-phone'),
    internet: document.getElementById('view-internet')
  };
  var sheet = document.getElementById('sheet');
  var infoBtn = document.getElementById('nav-info');
  var privacy = document.getElementById('privacy');
  var privacyFrame = document.getElementById('privacy-frame');
  var current = 'phone';

  /* ---------- 저장 ---------- */
  function load() {
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (!raw) return null;
      return JSON.parse(raw);
    } catch (e) { return null; }
  }
  function save() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify({ view: current })); } catch (e) {}
  }

  /* ---------- 화면 전환 ---------- */
  function show(view) {
    if (VIEWS.indexOf(view) < 0) view = 'phone';
    current = view;
    VIEWS.forEach(function (v) {
      var tab = tabs.filter(function (t) { return t.dataset.view === v; })[0];
      var frame = frames[v];
      var on = v === view;
      if (frame) frame.classList.toggle('is-active', on);
      if (tab) {
        tab.setAttribute('aria-selected', on ? 'true' : 'false');
        tab.tabIndex = on ? 0 : -1;
      }
    });
    save();
  }

  function scrollTop(view) {
    try {
      var w = frames[view] && frames[view].contentWindow;
      if (!w) return;
      if (w.scrollTo) w.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {}
  }

  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      var view = tab.dataset.view;
      if (!view) return;
      /* 이미 보고 있는 탭을 다시 누르면 그 화면 맨 위로 (전환할 때는 스크롤 위치를 그대로 둔다) */
      if (view === current) { scrollTop(view); return; }
      show(view);
    });
    tab.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault();
      var list = tabs;
      var i = list.indexOf(tab);
      var next = list[(i + (e.key === 'ArrowRight' ? 1 : -1) + list.length) % list.length];
      next.focus();
      if (next.dataset.view) show(next.dataset.view);
    });
  });

  /* ---------- 앱 정보 시트 ---------- */
  function openSheet() {
    sheet.hidden = false;
    infoBtn.setAttribute('aria-expanded', 'true');
    var close = document.getElementById('sheet-close');
    if (close) close.focus({ preventScroll: true });
  }
  function closeSheet() {
    if (sheet.hidden) return;
    sheet.hidden = true;
    infoBtn.setAttribute('aria-expanded', 'false');
  }
  infoBtn.addEventListener('click', function () {
    if (sheet.hidden) openSheet(); else closeSheet();
  });
  document.getElementById('sheet-close').addEventListener('click', closeSheet);
  document.getElementById('sheet-backdrop').addEventListener('click', closeSheet);

  /* ---------- 개인정보처리방침 (앱 안에서 오프라인 열람) ---------- */
  function openPrivacy() {
    if (privacyFrame && privacyFrame.getAttribute('src') !== 'privacy-policy.html') {
      privacyFrame.setAttribute('src', 'privacy-policy.html');
    }
    privacy.hidden = false;
  }
  function closePrivacy() {
    if (!privacy || privacy.hidden) return;
    privacy.hidden = true;
  }
  document.getElementById('link-privacy').addEventListener('click', function () {
    closeSheet();
    openPrivacy();
  });
  if (privacy) {
    var pClose = document.getElementById('privacy-close');
    if (pClose) pClose.addEventListener('click', closePrivacy);
  }

  /* ---------- 광고 개인정보 설정 ---------- */
  var adsBtn = document.getElementById('link-ads-privacy');
  var adsNote = document.getElementById('ads-privacy-note');
  adsBtn.addEventListener('click', function () {
    var ads = window.TelecomAds;
    if (!ads || !ads.available) {
      if (adsNote) adsNote.textContent = '앱에서만 열립니다';
      return;
    }
    Promise.resolve(ads.showPrivacyOptions()).then(function (ok) {
      if (adsNote) adsNote.textContent = ok ? '설정을 열었습니다' : '지금은 설정이 없습니다';
    });
  });

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (!privacy.hidden) { closePrivacy(); return; }
    closeSheet();
  });

  /* ---------- 버전 표시 ---------- */
  function nativePlugin(name) {
    var cap = window.Capacitor;
    if (!cap || typeof cap.isNativePlatform !== 'function' || !cap.isNativePlatform()) return null;
    try {
      if (cap.Plugins && cap.Plugins[name]) return cap.Plugins[name];
      if (typeof cap.registerPlugin === 'function') return cap.registerPlugin(name);
    } catch (e) {}
    return null;
  }

  var AppPlugin = nativePlugin('App');
  if (AppPlugin && typeof AppPlugin.getInfo === 'function') {
    AppPlugin.getInfo().then(function (info) {
      if (info && info.version) {
        var v = document.getElementById('sheet-version');
        if (v) v.textContent = '버전 ' + info.version + (info.build ? ' (' + info.build + ')' : '');
      }
    }).catch(function () {});
  }

  /* ---------- 안드로이드 뒤로가기 ---------- */
  if (AppPlugin && typeof AppPlugin.addListener === 'function') {
    try {
      AppPlugin.addListener('backButton', function () {
        if (privacy && !privacy.hidden) { closePrivacy(); return; }
        if (!sheet.hidden) { closeSheet(); return; }
        if (current !== 'phone') { show('phone'); return; }
        if (typeof AppPlugin.exitApp === 'function') AppPlugin.exitApp();
      });
    } catch (e) {}
  }

  /* ---------- 시작 ---------- */
  var saved = load();
  var initial = 'phone';
  try {
    var m = /(?:^|[?&#])view=(phone|internet)/.exec(window.location.search + window.location.hash);
    if (m) initial = m[1];
    else if (saved && VIEWS.indexOf(saved.view) >= 0) initial = saved.view;
  } catch (e) {}
  show(initial);

  window.AppShell = { show: show, openPrivacy: openPrivacy };
})();
