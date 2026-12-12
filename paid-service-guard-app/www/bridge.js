/* =============================================================================
   bridge.js — 유료 부가서비스 경보 네이티브 브리지
   -----------------------------------------------------------------------------
   · 앱(Capacitor) 안에서는 네이티브 플러그인 PaidGuard 를 찾아 씁니다.
   · 일반 웹 브라우저(미리보기·자동 점검)에서는 같은 이름의 가짜 구현이
     localStorage 에 기록하며 돌아갑니다. 그래서 index.html 을 그냥 열어도
     모든 화면을 눌러 볼 수 있습니다.

   네이티브 플러그인(android/.../PaidGuardPlugin.java)이 제공하는 메서드
     getStatus()                       { notificationAccess, postNotifications, overlay, fullScreen, weekly }
     getDetections()                   { items:[{id, ts, pkg, app, title, text, keyword,
                                                 amount, period, name, sig, test, status}] }
     getSettings()                     { guard, carrier, gname, gphone, sound, vib, weekly }
     setSettings({...})                같은 모양으로 돌려줌
     setDetectionStatus({id, status})  status: pending | normal | canceled
     deleteDetection({id})             감지 기록 하나 지우기
     addException({id})                '내가 직접 가입한 거 맞아요'
     removeException({sig})
     testDetection({kind})             매장 시연용 기록을 하나 만듦
     clearDetections()
     openNotificationAccess()          알림 접근 권한 설정 화면 열기
     openNotificationSettings()        이 앱의 알림 표시 설정 화면 열기
     openOverlaySettings()             '다른 앱 위에 표시' 권한 설정 화면 열기(v1.0.3)
     openFullScreenIntentSettings()    '전체 화면 알림' 허용 설정 화면 열기(안드로이드 14+, v1.0.3)
     requestNotificationPermission()   알림 표시 권한(안드로이드 13+)
     dial({number}) / sendSms({number, body}) / share({text})
     openStoreSearch({q})              플레이스토어 검색
     syncWeekly()                      주 1회 안심 점검 알림 예약/해제
     consumeCheckRequest()             주간 점검 알림을 눌러 들어왔는지(한 번만 true)
     consumeAlertRequest()             유료 감지 알림으로 열렸는지(한 번만 true) + 그 기록(v1.0.3)
     startSiren({alertId})             경보음('삐뽀삐뽀') 재생 — 폰 무음/진동 모드·앱 설정을 네이티브가 확인
                                       { ok, ringer: normal|vibrate|silent, siren, vibrate, reason }
     stopSiren()                       경보음·진동 즉시 정지
   ========================================================================== */
(function () {
  'use strict';

  var NATIVE = null;
  var cap = window.Capacitor;
  if (cap) {
    try {
      var native = (typeof cap.isNativePlatform === 'function' && cap.isNativePlatform());
      if (native) {
        if (cap.Plugins && cap.Plugins.PaidGuard) NATIVE = cap.Plugins.PaidGuard;
        else if (typeof cap.registerPlugin === 'function') NATIVE = cap.registerPlugin('PaidGuard');
      }
    } catch (e) { NATIVE = null; }
  }

  /* ── 미리보기용 가짜 저장소 ─────────────────────────────────────── */
  var MK = {
    det: 'psg_mock_detections',
    settings: 'psg_mock_settings',
    exc: 'psg_mock_exceptions',
    access: 'psg_mock_access',
    notif: 'psg_mock_notif',
    overlay: 'psg_mock_overlay',
    fullscreen: 'psg_mock_fullscreen',
    alertReq: 'psg_mock_alert_request'
  };

  function lsGet(key, fallback) {
    try {
      var v = localStorage.getItem(key);
      return v === null ? fallback : JSON.parse(v);
    } catch (e) { return fallback; }
  }
  function lsSet(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
  }

  var DEFAULT_SETTINGS = {
    guard: true, carrier: 'skt', gname: '', gphone: '',
    sound: true, vib: true, weekly: true
  };

  function mockSettings() {
    var s = lsGet(MK.settings, null);
    if (!s || typeof s !== 'object') s = {};
    var out = {};
    Object.keys(DEFAULT_SETTINGS).forEach(function (k) {
      out[k] = (s[k] === undefined || s[k] === null) ? DEFAULT_SETTINGS[k] : s[k];
    });
    return out;
  }

  var SAMPLES = {
    yt: {
      app: '문자', title: '[Web발신] OO안심', keyword: '가입완료',
      text: '[Web발신]\n유튜브 제휴 OO안심 서비스 가입완료\n월 5,500원 정기결제 · 첫 달 무료\n해지 문의 1544-0000',
      name: 'OO안심 (유튜브 제휴)', amount: '5,500', period: '월'
    },
    mic: {
      app: '문자', title: 'SKT 소액결제 안내', keyword: '소액결제',
      text: '[Web발신]\nSKT 소액결제 승인\n19,800원 · OO게임 아이템\n본인이 아니라면 114',
      name: 'OO게임 아이템 소액결제', amount: '19,800', period: ''
    },
    tel: {
      app: 'T월드', title: '[부가서비스] 가입완료', keyword: '부가서비스',
      text: '[Web발신]\nT월드 [부가서비스]\n지니뮤직 스마트음악 가입완료\n월 4,900원 · T월드 앱에서 해지',
      name: '지니뮤직 스마트음악', amount: '4,900', period: '월'
    }
  };

  function mockDetections() {
    var list = lsGet(MK.det, null);
    return Array.isArray(list) ? list : [];
  }

  function mockExceptions() {
    var list = lsGet(MK.exc, null);
    return Array.isArray(list) ? list : [];
  }

  function mockAdd(kind) {
    var s = SAMPLES[kind] || SAMPLES.yt;
    var id = 'mock-' + kind + '-' + Date.now();
    var d = {
      id: id, ts: Date.now(), pkg: 'com.example.sample', app: s.app,
      title: s.title, text: s.text, keyword: s.keyword,
      amount: s.amount, period: s.period, name: s.name,
      sig: 'test:' + kind, test: true, status: 'pending'
    };
    var list = mockDetections();
    list.unshift(d);
    if (list.length > 200) list = list.slice(0, 200);
    lsSet(MK.det, list);
    return d;
  }

  function resolve(value) { return Promise.resolve(value); }

  var api = {
    available: !!NATIVE,
    version: '1.0.0',

    getStatus: function () {
      if (NATIVE) return NATIVE.getStatus();
      return resolve({
        notificationAccess: lsGet(MK.access, '1') !== '0',
        postNotifications: lsGet(MK.notif, '1') !== '0',
        overlay: lsGet(MK.overlay, '1') !== '0',
        fullScreen: lsGet(MK.fullscreen, '1') !== '0',
        weekly: mockSettings().weekly
      });
    },

    getDetections: function () {
      if (NATIVE) return NATIVE.getDetections();
      return resolve({ items: mockDetections() });
    },

    getSettings: function () {
      if (NATIVE) return NATIVE.getSettings();
      return resolve(mockSettings());
    },

    setSettings: function (patch) {
      if (NATIVE) return NATIVE.setSettings(patch || {});
      var s = mockSettings();
      Object.keys(patch || {}).forEach(function (k) { s[k] = patch[k]; });
      lsSet(MK.settings, s);
      return resolve(s);
    },

    deleteDetection: function (id) {
      if (NATIVE) return NATIVE.deleteDetection({ id: id });
      var list = mockDetections().filter(function (d) { return d.id !== id; });
      lsSet(MK.det, list);
      return resolve({ items: list });
    },

    setDetectionStatus: function (id, status) {
      if (NATIVE) return NATIVE.setDetectionStatus({ id: id, status: status });
      var list = mockDetections().map(function (d) {
        if (d.id === id) d.status = status;
        return d;
      });
      lsSet(MK.det, list);
      return resolve({ ok: true });
    },

    addException: function (id) {
      if (NATIVE) return NATIVE.addException({ id: id });
      var list = mockDetections();
      var found = null;
      list.forEach(function (d) {
        if (d.id === id) { d.status = 'normal'; found = d; }
      });
      lsSet(MK.det, list);
      var exc = mockExceptions();
      if (found && !exc.some(function (e) { return e.sig === found.sig; })) {
        exc.unshift({ sig: found.sig, name: found.name, ts: Date.now() });
        lsSet(MK.exc, exc);
      }
      return resolve({ exceptions: exc });
    },

    removeException: function (sig) {
      if (NATIVE) return NATIVE.removeException({ sig: sig });
      var exc = mockExceptions().filter(function (e) { return e.sig !== sig; });
      lsSet(MK.exc, exc);
      return resolve({ exceptions: exc });
    },

    getExceptions: function () {
      if (NATIVE) return NATIVE.getExceptions();
      return resolve({ items: mockExceptions() });
    },

    testDetection: function (kind) {
      if (NATIVE) return NATIVE.testDetection({ kind: kind });
      return resolve(mockAdd(kind));
    },

    clearDetections: function () {
      if (NATIVE) return NATIVE.clearDetections();
      lsSet(MK.det, []);
      return resolve({ ok: true });
    },

    openNotificationAccess: function () {
      if (NATIVE) return NATIVE.openNotificationAccess();
      lsSet(MK.access, '1');
      return resolve({ ok: true, preview: true });
    },

    openNotificationSettings: function () {
      if (NATIVE) return NATIVE.openNotificationSettings();
      lsSet(MK.notif, '1');
      return resolve({ ok: true, preview: true });
    },

    openOverlaySettings: function () {
      if (NATIVE) return NATIVE.openOverlaySettings();
      lsSet(MK.overlay, '1');
      return resolve({ ok: true, overlay: true, preview: true });
    },

    openFullScreenIntentSettings: function () {
      if (NATIVE) return NATIVE.openFullScreenIntentSettings();
      lsSet(MK.fullscreen, '1');
      return resolve({ ok: true, fullScreen: true, preview: true });
    },

    requestNotificationPermission: function () {
      if (NATIVE) return NATIVE.requestNotificationPermission();
      return resolve({ granted: true });
    },

    dial: function (number) {
      if (NATIVE) return NATIVE.dial({ number: number });
      try { window.location.href = 'tel:' + String(number).replace(/[^0-9+]/g, ''); } catch (e) {}
      return resolve({ ok: true });
    },

    sendSms: function (number, body) {
      if (NATIVE) return NATIVE.sendSms({ number: number, body: body });
      try {
        window.location.href = 'sms:' + String(number).replace(/[^0-9+]/g, '') +
          '?body=' + encodeURIComponent(body || '');
      } catch (e) {}
      return resolve({ ok: true });
    },

    share: function (text) {
      if (NATIVE) return NATIVE.share({ text: text });
      if (navigator.share) {
        return navigator.share({ text: text }).then(function () { return { shared: true }; })
          .catch(function () { return { shared: false }; });
      }
      return copyText(text).then(function () { return { copied: true }; });
    },

    copy: copyText,

    openStoreSearch: function (q) {
      if (NATIVE) return NATIVE.openStoreSearch({ q: q });
      return resolve({ ok: false, preview: true });
    },

    syncWeekly: function () {
      if (NATIVE) return NATIVE.syncWeekly();
      return resolve({ ok: true });
    },

    startSiren: function (alertId) {
      if (NATIVE) return NATIVE.startSiren({ alertId: alertId || '' });
      // 미리보기에서는 app.js 가 AudioContext 뾱뾱 소리로 대신 울립니다.
      return resolve({ ok: false, preview: true, ringer: 'normal' });
    },

    stopSiren: function () {
      if (NATIVE) return NATIVE.stopSiren();
      return resolve({ ok: true, preview: true });
    },

    consumeCheckRequest: function () {
      if (NATIVE) return NATIVE.consumeCheckRequest();
      var flag = false;
      try {
        flag = localStorage.getItem('psg_mock_check_request') === '1';
        if (flag) localStorage.removeItem('psg_mock_check_request');
      } catch (e) {}
      return resolve({ open: flag });
    },

    /** 미리보기: psg_mock_alert_request 에 감지 id 를 넣어 두면 그 기록으로 경보가 열립니다. */
    consumeAlertRequest: function () {
      if (NATIVE) return NATIVE.consumeAlertRequest();
      var id = '';
      try {
        id = localStorage.getItem(MK.alertReq) || '';
        if (id) localStorage.removeItem(MK.alertReq);
      } catch (e) {}
      if (!id) return resolve({ open: false });
      var item = null;
      mockDetections().forEach(function (d) { if (d && d.id === id) item = d; });
      if (!item) return resolve({ open: false });
      return resolve({ open: true, id: id, item: item });
    }
  };

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; })
        .catch(function () { return fallbackCopy(text); });
    }
    return resolve(fallbackCopy(text));
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  window.PaidGuard = api;
})();
