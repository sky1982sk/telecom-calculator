/* =============================================================================
   app.js — 유료 부가서비스 경보 화면 동작
   -----------------------------------------------------------------------------
   · 평상시 화면: 감시 상태 · 알림 접근 권한 · 매장 시연 · 내 정보 · 감지 내역 ·
     AJ통신 추천 앱 · 광고 배너 1개
   · 경보 화면: 큰 글씨 빨간 화면 + 통신사 전화(114/100) + 보호자 문자/복사 +
     '내가 직접 가입한 거 맞아요'(정상 등록)
   · 안드로이드 뒤로 가기: 경보 화면이 열려 있으면 닫기, 아니면 앱 종료
   · 감지 알림은 네이티브(NotificationListenerService)가 폰 안에서 만들고,
     이 화면은 bridge.js 를 통해 그 기록을 읽어 보여 줍니다.
   ========================================================================== */
(function () {
  'use strict';

  var PG = window.PaidGuard;
  var $ = function (id) { return document.getElementById(id); };

  var K = {
    lastSeen: 'psg_last_seen_detection',
    askedNotif: 'psg_asked_notif_permission'
  };

  var state = {
    settings: { guard: true, carrier: 'skt', gname: '', gphone: '', sound: true, vib: true, weekly: true },
    status: { notificationAccess: false, postNotifications: true, weekly: true },
    dets: [],
    exc: [],
    current: null,
    currentWhen: '',
    alertOpen: false,
    checkOpen: false,
    checkPhase: 'idle',
    pollTimer: null
  };

  var CARRIERS = {
    skt: { name: 'SKT', telId: 'telSkt', number: '114' },
    kt: { name: 'KT', telId: 'telKt', number: '100' },
    lgu: { name: 'LGU+', telId: 'telLgu', number: '114' }
  };

  /* ── 작은 도구들 ─────────────────────────────────────────────── */
  function p(fn) { return Promise.resolve().then(fn); }

  function safe(promise, fallback) {
    return Promise.resolve(promise).catch(function (e) {
      try { console.warn('paid-guard:', e); } catch (x) {}
      return fallback;
    });
  }

  function lsGet(key, d) {
    try { var v = localStorage.getItem(key); return v === null ? d : v; } catch (e) { return d; }
  }
  function lsSet(key, v) {
    try { localStorage.setItem(key, v); } catch (e) {}
  }

  function fmtNum(s) {
    var digits = String(s == null ? '' : s).replace(/[^0-9]/g, '');
    if (!digits) return '';
    return String(Number(digits)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }

  var DAYS = ['일', '월', '화', '수', '목', '금', '토'];
  function fmtTime(ts) {
    var d = ts ? new Date(ts) : new Date();
    var h = d.getHours();
    var ap = h < 12 ? '오전' : '오후';
    var h12 = h % 12; if (h12 === 0) h12 = 12;
    var m = d.getMinutes(); if (m < 10) m = '0' + m;
    return (d.getMonth() + 1) + '월 ' + d.getDate() + '일 (' + DAYS[d.getDay()] + ') ' + ap + ' ' + h12 + ':' + m;
  }

  function feeLabel(d) {
    if (!d || !d.amount) return '금액 확인 필요';
    var period = d.period ? String(d.period) + ' ' : '';
    return period + fmtNum(d.amount) + '원';
  }

  function detName(d) {
    return (d && (d.name || d.title)) || '이름을 알 수 없는 알림';
  }

  function detIcon(d) {
    if (!d) return '📩';
    var k = (d.keyword || '') + ' ' + (d.text || '');
    if (k.indexOf('소액결제') >= 0) return '💸';
    if (k.indexOf('부가서비스') >= 0 || k.indexOf('월정액') >= 0) return '📱';
    if (k.indexOf('정기결제') >= 0 || k.indexOf('구독') >= 0) return '📺';
    return '📩';
  }

  function toast(msg) {
    var t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove('show'); }, 2600);
  }

  var savedTimer = null;
  function flashSaved() {
    var f = $('savedFlag');
    if (!f) return;
    f.classList.add('on');
    clearTimeout(savedTimer);
    savedTimer = setTimeout(function () { f.classList.remove('on'); }, 1600);
  }

  /* ── 소리·진동 (매장 시연용) ──────────────────────────────────── */
  function beep() {
    if (!state.settings.sound) return;
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    try {
      var ctx = new AC();
      if (ctx.state === 'suspended' && ctx.resume) ctx.resume();
      var t0 = ctx.currentTime + 0.02;
      for (var i = 0; i < 3; i++) {
        var base = t0 + i * 0.62;
        [880, 1200].forEach(function (f, j) {
          var osc = ctx.createOscillator();
          var gain = ctx.createGain();
          osc.type = 'square';
          osc.frequency.value = f;
          var s = base + j * 0.24;
          gain.gain.setValueAtTime(0.0001, s);
          gain.gain.exponentialRampToValueAtTime(0.22, s + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.0001, s + 0.21);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(s);
          osc.stop(s + 0.22);
        });
      }
      setTimeout(function () { try { ctx.close(); } catch (e) {} }, 2400);
    } catch (e) {}
  }

  function buzz() {
    if (!state.settings.vib) return;
    if (navigator.vibrate) {
      try { navigator.vibrate([320, 130, 320, 130, 560]); } catch (e) {}
    }
  }

  /* 네이티브 앱에서는 '삐뽀삐뽀' 사이렌(네이티브 MediaPlayer, 알람 볼륨)을 쓰고,
     웹 미리보기에서만 AudioContext 뾱뾱 소리를 씁니다.
     폰이 무음·진동 모드인지는 네이티브가 확인해 소리·진동을 알아서 조절합니다. */
  function nativeApp() {
    return !!(PG && PG.available);
  }

  function soundAlert(d) {
    if (nativeApp() && PG.startSiren) {
      // 이미 감지 순간에 네이티브가 울렸으면 같은 감지 id 로는 다시 울리지 않습니다.
      safe(PG.startSiren(d && d.id ? d.id : ''), null);
      return true;
    }
    beep();
    return false;
  }

  function stopAlertSound() {
    if (PG && PG.stopSiren) safe(PG.stopSiren(), null);
  }

  /* ── 감시 상태 ──────────────────────────────────────────────── */
  function paintGuard() {
    var on = !!state.settings.guard;
    var card = $('guardCard');
    card.classList.toggle('off', !on);
    $('guardTitle').innerHTML = on
      ? '유료 결제·부가서비스 <span class="nw">감시 중</span>'
      : '유료 결제 감시가 <span class="nw">꺼져 있어요</span>';
    $('guardDesc').textContent = on ? '지금 새로 가입되면 바로 알려 드려요' : '켜 두어야 새로 가입될 때 알려 드려요';
    $('guardLbl').textContent = on ? '켜짐' : '꺼짐';
    $('guardShield').textContent = on ? '🛡️' : '🔓';
    $('guardToggle').checked = on;

    var chipGuard = $('chipGuard');
    chipGuard.textContent = on ? '감시 켜짐' : '감시 꺼짐';
    chipGuard.className = on ? 'on' : 'off';

    var weekly = !!state.settings.weekly;
    var chipWeekly = $('chipWeekly');
    chipWeekly.textContent = weekly ? '주 1회 점검' : '주 1회 점검 꺼짐';
    chipWeekly.className = weekly ? 'on' : '';
    $('weeklyOpt').checked = weekly;

    paintPerm();
  }

  function paintPerm() {
    var access = !!(state.status && state.status.notificationAccess);
    var notif = !(state.status && state.status.postNotifications === false);
    var overlay = !(state.status && state.status.overlay === false);
    var box = $('permBox');

    if (access && notif) {
      box.hidden = true;
      $('permOk').hidden = false;
    } else {
      box.hidden = false;
      $('permOk').hidden = true;
      if (!access) {
        box.querySelector('.perm-t b').textContent = '알림 접근 권한을 켜 주세요';
        box.querySelector('.perm-t small').textContent =
          '‘설정 → 알림 접근’에서 이 앱을 켜면 문자(SMS) 알림만 살펴볼 수 있어요. 카톡·개인 대화는 읽지 않아요.';
        $('permBtn').querySelector('.bigbtn-t').textContent = '알림 접근 권한 켜기';
        $('permBtn').setAttribute('data-mode', 'access');
      } else {
        box.querySelector('.perm-t b').textContent = '알림 표시가 꺼져 있어요';
        box.querySelector('.perm-t small').textContent =
          '설정에서 이 앱의 알림을 허용해야 큰 소리 경보를 볼 수 있어요.';
        $('permBtn').querySelector('.bigbtn-t').textContent = '알림 허용하기';
        $('permBtn').setAttribute('data-mode', 'notif');
      }
    }

    // '다른 앱 위에 표시'(v1.0.3) — 있으면 다른 앱을 쓰는 중에도 빨간 화면이 바로 뜹니다.
    // 안드로이드 14+ 는 '전체 화면 알림'도 따로 허용해야 잠금화면에서 바로 뜹니다.
    var full = !(state.status && state.status.fullScreen === false);
    var obox = $('overlayBox');
    if (obox) {
      var showQuick = access && notif && (!overlay || !full);
      obox.hidden = !showQuick;
      if (showQuick) {
        var ob = $('overlayBtn');
        if (!overlay) {
          $('overlayTitle').textContent = '‘다른 앱 위에 표시’를 켜 두면 더 빨라요';
          $('overlayDesc').textContent = '카톡·유튜브를 보는 중에도 빨간 경보 화면이 바로 떠요. 안 켜도 알림과 큰 소리는 울려요.';
          ob.setAttribute('data-mode', 'overlay');
          $('overlayBtnText').textContent = '다른 앱 위에 표시 허용';
        } else {
          $('overlayTitle').textContent = '‘전체 화면 알림’을 허용해 주세요';
          $('overlayDesc').textContent = '화면이 꺼져 있거나 잠금화면일 때도 빨간 경보가 바로 뜨려면 이 허용이 필요해요.';
          ob.setAttribute('data-mode', 'fullscreen');
          $('overlayBtnText').textContent = '전체 화면 알림 허용';
        }
      }
    }

    var chip = $('chipPerm');
    chip.textContent = access ? (notif ? '알림 권한 켜짐' : '알림 표시 꺼짐') : '알림 권한 필요';
    chip.className = access && notif ? 'on' : 'off';
  }

  function refreshStatus() {
    return safe(PG.getStatus(), state.status).then(function (s) {
      if (s && typeof s === 'object') state.status = s;
      if (state.status && typeof state.status.weekly === 'boolean' && state.status.weekly !== state.settings.weekly) {
        // 네이티브 예약 상태를 우선으로 표시
        state.settings.weekly = state.status.weekly;
      }
      paintGuard();
      return state.status;
    });
  }

  /* ── 설정 저장 ──────────────────────────────────────────────── */
  function saveSettings(patch, opts) {
    opts = opts || {};
    Object.keys(patch).forEach(function (k) { state.settings[k] = patch[k]; });
    paintGuard();
    return safe(PG.setSettings(patch), state.settings).then(function (s) {
      if (s && typeof s === 'object') {
        Object.keys(state.settings).forEach(function (k) {
          if (s[k] !== undefined) state.settings[k] = s[k];
        });
      }
      if (opts.weekly) return safe(PG.syncWeekly(), null);
      return null;
    }).then(function () {
      if (!opts.silent) flashSaved();
      return state.settings;
    });
  }

  /* ── 내역 그리기 ─────────────────────────────────────────────── */
  var STATUS_TXT = { pending: '확인 필요', normal: '정상 등록', canceled: '해지 완료' };

  function weekCount() {
    var from = Date.now() - 7 * 24 * 3600 * 1000;
    return state.dets.filter(function (d) { return !d.test && Number(d.ts) >= from; }).length;
  }

  /** 이번 주 '아직 확인하지 않은' 유료 알림 — 점검 결과에 쓰는 수. */
  function suspiciousThisWeek() {
    var from = Date.now() - 7 * 24 * 3600 * 1000;
    return state.dets.filter(function (d) {
      return !d.test && d.status === 'pending' && Number(d.ts) >= from;
    });
  }

  /* ── 주간 안전 점검 ──────────────────────────────────────── */
  function openCheck() {
    if (state.alertOpen) closeAlert();
    state.checkOpen = true;
    resetCheck();
    $('checkScreen').classList.add('open');
    $('checkScreen').setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    $('checkScreen').scrollTop = 0;
    if (window.PaidGuardAds && window.PaidGuardAds.hideBanner) window.PaidGuardAds.hideBanner();
  }

  function resetCheck() {
    state.checkPhase = 'idle';
    $('checkIdle').hidden = false;
    $('checkScan').hidden = true;
    $('checkSafe').hidden = true;
    $('checkHead').textContent = '이번 주 안전 점검';
    $('checkIcon').textContent = '🗓️';
  }

  function closeCheck() {
    state.checkOpen = false;
    $('checkScreen').classList.remove('open');
    $('checkScreen').setAttribute('aria-hidden', 'true');
    if (!state.alertOpen) document.body.style.overflow = '';
    if (window.PaidGuardAds && window.PaidGuardAds.showBanner) window.PaidGuardAds.showBanner();
  }

  function runCheck() {
    if (state.checkPhase === 'scanning') return;
    state.checkPhase = 'scanning';
    $('checkIdle').hidden = true;
    $('checkSafe').hidden = true;
    $('checkScan').hidden = false;

    // 1.5~2초 동안 살펴보는 애니메이션 뒤에 결과를 보여 줍니다.
    setTimeout(function () {
      var list = suspiciousThisWeek();
      if (list.length === 0) {
        state.checkPhase = 'safe';
        $('checkScan').hidden = true;
        $('checkSafe').hidden = false;
        $('checkHead').textContent = '이번 주 안전 점검 결과';
        try { $('checkSafe').scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) {}
        return;
      }

      // 의심 1건 이상 → 빨간 경보 화면(114/100 전화 + 보호자 문의)으로
      state.checkPhase = 'idle';
      closeCheck();
      openAlert(list[0], { count: list.length, fromCheck: true, beep: true });
    }, 1800);
  }

  function safeShareText() {
    return '부모님 폰 이번 주 유료 부가서비스 가입 0건, 안전해요!\n' +
      '(유료 부가서비스 경보 앱으로 확인했어요) ' + fmtTime(Date.now());
  }

  function shareSafe() {
    safe(PG.share(safeShareText()), null).then(function (r) {
      if (r && r.copied) {
        toast('복사했어요. 문자·카톡에 붙여넣기 하세요');
        $('safeNote').textContent = '📋 복사했어요. 문자·카카오톡에 붙여넣기만 하면 돼요.';
      } else if (r && r.shared === false) {
        $('safeNote').textContent = '공유를 취소했어요. 다시 보내 볼 수 있어요.';
      } else {
        $('safeNote').textContent = '📤 공유 창에서 보낼 앱(문자·카카오톡 등)을 골라 주세요.';
      }
    });
  }

  /** 주간 점검 알림을 눌러 들어왔는지 네이티브에 물어봅니다. */
  function pollCheckRequest() {
    if (!PG || typeof PG.consumeCheckRequest !== 'function') return;
    safe(PG.consumeCheckRequest(), null).then(function (r) {
      if (r && r.open) {
        if (state.alertOpen) closeAlert();
        openCheck();
      }
    });
  }

  /**
   * 유료 감지 알림(또는 바로 열린 경보 화면)으로 들어왔는지 물어봅니다(v1.0.3).
   * 네이티브가 alert_id 를 남겨 두면 그 기록을 곧바로 빨간 경보로 띄웁니다.
   */
  function pollAlertRequest() {
    if (!PG || typeof PG.consumeAlertRequest !== 'function') return;
    safe(PG.consumeAlertRequest(), null).then(function (r) {
      if (!r || !r.open || !r.item) return;
      var d = r.item;
      if (state.alertOpen && state.current && state.current.id === d.id) return;
      if (state.checkOpen) closeCheck();
      lsSet(K.lastSeen, d.id);
      if (!state.dets.some(function (x) { return x && x.id === d.id; })) state.dets.unshift(d);
      openAlert(d, { beep: true });
    });
  }

  function renderHistory() {
    var list = $('histList');
    list.innerHTML = '';
    var all = state.dets || [];
    var items = all.slice(0, 50);   // 화면에는 최근 50건만(저장은 200건까지)
    $('histEmpty').hidden = all.length > 0;

    var n = weekCount();
    $('histSub').textContent = all.length
      ? '이번 주 감지 ' + n + '건 · 눌러서 그때 화면을 다시볼 수 있어요.'
      : '눌러서 그때 화면을 다시볼 수 있어요.';

    state.detsSig = all.map(function (d) { return d.id + ':' + (d.status || ''); }).join(',');

    items.forEach(function (d) {
      var li = document.createElement('li');
      var row = document.createElement('button');
      row.type = 'button';
      row.className = 'hrow';
      row.setAttribute('data-id', d.id);

      var pill = document.createElement('span');
      pill.className = 'hico';
      pill.setAttribute('aria-hidden', 'true');
      pill.textContent = detIcon(d);

      var mid = document.createElement('span');
      mid.className = 'hm';
      var when = document.createElement('span');
      when.className = 'hwhen';
      when.textContent = fmtTime(d.ts);
      var name = document.createElement('span');
      name.className = 'hname';
      name.textContent = detName(d);
      var fee = document.createElement('span');
      fee.className = 'hfee';
      fee.textContent = feeLabel(d);
      mid.appendChild(when);
      mid.appendChild(name);
      mid.appendChild(fee);

      row.appendChild(pill);
      row.appendChild(mid);

      if (d.test) {
        var sim = document.createElement('span');
        sim.className = 'badge sim';
        sim.textContent = '시험';
        row.appendChild(sim);
      }

      var st = d.status || 'pending';
      var badge = document.createElement('span');
      badge.className = 'badge ' + (STATUS_TXT[st] ? st : 'pending');
      badge.textContent = STATUS_TXT[st] || '확인 필요';
      row.appendChild(badge);

      var del = document.createElement('button');
      del.type = 'button';
      del.className = 'hdel';
      del.setAttribute('data-del', d.id);
      del.setAttribute('aria-label', detName(d) + ' 기록 지우기');
      del.textContent = '지우기';
      row.appendChild(del);

      li.appendChild(row);
      list.appendChild(li);
    });
  }

  function renderExceptions() {
    var box = $('excList');
    box.innerHTML = '';
    var items = state.exc || [];
    $('excNone').hidden = items.length > 0;
    items.forEach(function (e) {
      var row = document.createElement('div');
      row.className = 'exc-item';
      var ic = document.createElement('span');
      ic.setAttribute('aria-hidden', 'true');
      ic.textContent = '✅';
      var nm = document.createElement('span');
      nm.textContent = e.name || '이름 없는 서비스';
      var b = document.createElement('button');
      b.type = 'button';
      b.textContent = '빼기';
      b.setAttribute('data-sig', e.sig);
      b.addEventListener('click', function () {
        safe(PG.removeException(e.sig), null).then(function (res) {
          state.exc = (res && res.exceptions) || state.exc.filter(function (x) { return x.sig !== e.sig; });
          renderExceptions();
          renderHistory();
          toast('정상 등록에서 뺐어요');
        });
      });
      row.appendChild(ic);
      row.appendChild(nm);
      row.appendChild(b);
      box.appendChild(row);
    });
  }

  function loadAll() {
    return Promise.all([
      safe(PG.getSettings(), state.settings),
      safe(PG.getStatus(), state.status),
      safe(PG.getDetections(), { items: [] }),
      safe(PG.getExceptions(), { items: [] })
    ]).then(function (res) {
      var s = res[0];
      if (s && typeof s === 'object') {
        Object.keys(state.settings).forEach(function (k) {
          if (s[k] !== undefined && s[k] !== null) state.settings[k] = s[k];
        });
      }
      state.status = res[1] || state.status;
      state.dets = (res[2] && res[2].items) || [];
      state.exc = (res[3] && res[3].items) || [];

      $('gname').value = state.settings.gname || '';
      $('gphone').value = state.settings.gphone || '';
      $('soundOpt').checked = !!state.settings.sound;
      $('vibOpt').checked = !!state.settings.vib;
      var carrier = CARRIERS[state.settings.carrier] ? state.settings.carrier : 'skt';
      var radio = document.querySelector('input[name="carrier"][value="' + carrier + '"]');
      if (radio) radio.checked = true;

      paintGuard();
      renderHistory();
      renderExceptions();
      highlightCarrier();
    });
  }

  function refreshDetections(openNew) {
    return safe(PG.getDetections(), { items: [] }).then(function (res) {
      state.dets = (res && res.items) || [];
      var sig = state.dets.map(function (d) { return d.id + ':' + (d.status || ''); }).join(',');
      if (sig !== state.detsSig) renderHistory();

      if (!openNew) return;
      var newest = state.dets.filter(function (d) { return d.status === 'pending'; })[0];
      if (!newest) return;
      var lastSeen = lsGet(K.lastSeen, '');
      if (newest.id === lastSeen) return;

      // 앱이 켜져 있을 때 새로 감지된 알림만 바로 띄웁니다(지난 기록은 내역에서 확인).
      var fresh = Number(newest.ts) > Date.now() - 30 * 60 * 1000;
      lsSet(K.lastSeen, newest.id);
      if (fresh && !state.alertOpen) openAlert(newest, { beep: true });
    });
  }

  /* ── 통신사 표시 ─────────────────────────────────────────────── */
  function currentCarrier() {
    var el = document.querySelector('input[name="carrier"]:checked');
    return el ? el.value : 'skt';
  }

  function highlightCarrier() {
    var c = currentCarrier();
    ['skt', 'kt', 'lgu'].forEach(function (key) {
      var a = $(CARRIERS[key].telId);
      if (!a) return;
      var old = a.querySelector('.mine-tag');
      if (old) old.remove();
      a.classList.remove('mine');
      if (key === c) {
        a.classList.add('mine');
        var tag = document.createElement('span');
        tag.className = 'mine-tag';
        tag.textContent = '내 통신사';
        a.appendChild(tag);
      }
    });
  }

  /* ── 보호자 정보 ─────────────────────────────────────────────── */
  function guardianName() {
    var v = ($('gname').value || '').trim();
    return v || '자녀';
  }
  function guardianLabel() {
    var v = ($('gname').value || '').trim();
    return v ? v + ' 님' : '자녀';
  }
  function guardianPhone() {
    return ($('gphone').value || '').trim();
  }

  function guardianMessage(d) {
    var c = CARRIERS[currentCarrier()];
    return [
      '[유료 서비스 경보]',
      '지금 폰에 이런 알림이 왔어요.',
      '· ' + detName(d) + ' · ' + feeLabel(d),
      '감지: ' + state.currentWhen,
      '가입한 적 없으면 ' + c.name + ' 고객센터 ' + c.number + '에 전화해서 해지해 달라고 하세요.'
    ].join('\n');
  }

  /* ── 경보 화면 ──────────────────────────────────────────────── */
  var lastFocus = null;

  function openAlert(d, opts) {
    opts = opts || {};
    if (!d) return;
    if (state.checkOpen) closeCheck();
    state.current = d;
    state.currentWhen = opts.when || fmtTime(d.ts);

    $('sumIcon').textContent = detIcon(d);
    $('sumName').textContent = detName(d);
    $('sumTag').textContent = d.keyword || (d.test ? '매장 시연' : '유료 알림');
    $('sumFee').textContent = feeLabel(d);
    $('sumTime').textContent = state.currentWhen;
    $('sumFrom').textContent = (d.app || '알림') + (d.test ? ' (시연)' : '');
    $('sumRaw').textContent = d.text || d.title || '알림 내용이 없어요.';

    $('alertSub').textContent = opts.fromCheck
      ? '이번 주 의심 알림 ' + (opts.count || 1) + '건 · 최근 1건을 보여 드려요'
      : '가입한 적 없으면, 지금 바로 확인하세요';

    $('askGuardianLabel').textContent = guardianPhone()
      ? guardianLabel() + '에게 물어보기'
      : '자녀에게 물어보기';
    $('gWhoName').textContent = guardianName();
    $('gWhoNum').textContent = guardianPhone() || '번호를 넣어 주세요';
    $('gMsg').textContent = guardianMessage(d);

    $('gpanel').classList.remove('open');
    $('statusLine').classList.remove('show');
    highlightCarrier();

    lastFocus = document.activeElement;
    $('alert').classList.add('open');
    $('alert').setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    $('alert').scrollTop = 0;
    state.alertOpen = true;

    // 경보 화면에는 광고를 두지 않습니다.
    if (window.PaidGuardAds && window.PaidGuardAds.hideBanner) window.PaidGuardAds.hideBanner();

    if (opts.beep) {
      // 네이티브: 알람 볼륨 사이렌 + (진동 설정 시) 진동까지 네이티브가 담당
      if (!soundAlert(d)) buzz();
    }
    var c = $('alertClose');
    if (c && c.focus) { try { c.focus({ preventScroll: true }); } catch (e) {} }
  }

  function closeAlert() {
    stopAlertSound();
    $('alert').classList.remove('open');
    $('alert').setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    state.alertOpen = false;
    $('gpanel').classList.remove('open');
    if (lastFocus && lastFocus.focus) { try { lastFocus.focus({ preventScroll: true }); } catch (e) {} }
    if (window.PaidGuardAds && window.PaidGuardAds.showBanner) window.PaidGuardAds.showBanner();
  }

  function showStatus(msg) {
    var el = $('statusLine');
    el.textContent = msg;
    el.classList.add('show');
  }

  /* ── 뒤로 가기: 경보 닫기 → 없으면 앱 종료 ──────────────────── */
  function appPlugin() {
    var cap = window.Capacitor;
    if (!cap) return null;
    try {
      if (cap.Plugins && cap.Plugins.App) return cap.Plugins.App;
      if (typeof cap.registerPlugin === 'function') return cap.registerPlugin('App');
    } catch (e) {}
    return null;
  }

  function exitApp() {
    window.__pgExitCount = (window.__pgExitCount || 0) + 1;   // 점검용 표시
    var App = appPlugin();
    if (App && typeof App.exitApp === 'function') {
      try { App.exitApp(); return; } catch (e) {}
    }
    if (navigator.app && typeof navigator.app.exitApp === 'function') navigator.app.exitApp();
  }

  var lastBackAt = 0;
  function handleBack() {
    // @capacitor/app 은 'backButton' 이벤트와 DOM 'backbutton' 이벤트를 함께 보냅니다.
    // 같은 뒤로가기가 두 번 처리되어 경보를 닫자마자 앱이 종료되는 일을 막습니다.
    var now = Date.now();
    if (now - lastBackAt < 300) return;
    lastBackAt = now;

    if (state.checkOpen) { closeCheck(); return; }
    if (state.alertOpen) { closeAlert(); return; }
    exitApp();
  }

  function setupBackButton() {
    var App = appPlugin();
    if (App && typeof App.addListener === 'function') {
      try {
        var r = App.addListener('backButton', handleBack);
        if (r && typeof r.catch === 'function') r.catch(function () {});
      } catch (e) {
        document.addEventListener('backbutton', handleBack, false);
      }
    } else {
      // Capacitor App 플러그인이 없을 때만(웹 미리보기·구형) DOM 이벤트로 받습니다.
      document.addEventListener('backbutton', handleBack, false);
    }

    if (App && typeof App.addListener === 'function') {
      try {
        App.addListener('appStateChange', function (s) {
          if (s && s.isActive) { refreshStatus(); pollAlertRequest(); refreshDetections(true); pollCheckRequest(); }
          else { stopAlertSound(); }   // 앱이 가려지면 경보음을 멈춥니다(네이티브도 onPause 에서 멈춤).
        });
      } catch (e) {}
    }
    window.__pgBack = handleBack;
  }

  /* ── 이벤트 연결 ───────────────────────────────────────────── */
  function bind() {
    $('guardToggle').addEventListener('change', function () {
      var on = $('guardToggle').checked;
      saveSettings({ guard: on }, { silent: true }).then(function () {
        toast(on ? '감시를 켰어요' : '감시를 껐어요');
      });
    });

    $('permBtn').addEventListener('click', function () {
      var mode = $('permBtn').getAttribute('data-mode') || 'access';
      var call = mode === 'notif' ? PG.openNotificationSettings() : PG.openNotificationAccess();
      safe(call, null).then(function () {
        if (!window.Capacitor || !window.Capacitor.isNativePlatform || !window.Capacitor.isNativePlatform()) {
          if (mode === 'notif') state.status.postNotifications = true;
          else state.status.notificationAccess = true;
          paintPerm();
          toast('미리보기에서는 권한이 켜진 것으로 보여 드려요');
        } else {
          toast(mode === 'notif'
            ? '설정에서 이 앱의 알림을 허용해 주세요'
            : '알림 접근 설정에서 ‘유료 부가서비스 경보’를 켜 주세요');
        }
      });
    });

    // '다른 앱 위에 표시'·'전체 화면 알림' 권한(v1.0.3)
    var overlayBtn = $('overlayBtn');
    if (overlayBtn) {
      overlayBtn.addEventListener('click', function () {
        var mode = overlayBtn.getAttribute('data-mode') || 'overlay';
        var call = mode === 'fullscreen'
          ? (PG.openFullScreenIntentSettings ? PG.openFullScreenIntentSettings() : null)
          : (PG.openOverlaySettings ? PG.openOverlaySettings() : null);
        safe(call, null).then(function (r) {
          if (!nativeApp()) {
            if (mode === 'fullscreen') state.status.fullScreen = true;
            else state.status.overlay = true;
            paintPerm();
            toast('미리보기에서는 권한이 켜진 것으로 보여 드려요');
            return;
          }
          if (mode === 'fullscreen') {
            if (r && r.fullScreen === true) { state.status.fullScreen = true; paintPerm(); toast('전체 화면 알림을 켰어요'); }
            else toast('설정에서 ‘유료 부가서비스 경보’의 전체 화면 알림을 허용해 주세요');
            return;
          }
          if (r && r.overlay === true) {
            state.status.overlay = true;
            paintPerm();
            toast('다른 앱 위에 표시가 켜졌어요');
          } else {
            toast('설정에서 ‘유료 부가서비스 경보’의 ‘다른 앱 위에 표시’를 켜 주세요');
          }
        });
      });
    }

    Array.prototype.forEach.call(document.querySelectorAll('input[name="carrier"]'), function (el) {
      el.addEventListener('change', function () {
        saveSettings({ carrier: el.value });
        highlightCarrier();
        if (state.current) $('gMsg').textContent = guardianMessage(state.current);
      });
    });

    var nameTimer = null;
    $('gname').addEventListener('input', function () {
      clearTimeout(nameTimer);
      nameTimer = setTimeout(function () {
        saveSettings({ gname: $('gname').value }).then(function () {
          if (state.current) {
            $('gWhoName').textContent = guardianName();
            $('askGuardianLabel').textContent = guardianPhone() ? guardianLabel() + '에게 물어보기' : '자녀에게 물어보기';
            $('gMsg').textContent = guardianMessage(state.current);
          }
        });
      }, 400);
    });

    var phoneTimer = null;
    $('gphone').addEventListener('input', function () {
      clearTimeout(phoneTimer);
      phoneTimer = setTimeout(function () {
        saveSettings({ gphone: $('gphone').value }).then(function () {
          if (state.current) {
            $('gWhoNum').textContent = guardianPhone() || '번호를 넣어 주세요';
            $('askGuardianLabel').textContent = guardianPhone() ? guardianLabel() + '에게 물어보기' : '자녀에게 물어보기';
          }
        });
      }, 400);
    });

    $('soundOpt').addEventListener('change', function () {
      saveSettings({ sound: $('soundOpt').checked });
    });
    $('vibOpt').addEventListener('change', function () {
      saveSettings({ vib: $('vibOpt').checked }).then(function () {
        if ($('vibOpt').checked && navigator.vibrate) { try { navigator.vibrate(120); } catch (e) {} }
      });
    });
    $('weeklyOpt').addEventListener('change', function () {
      var on = $('weeklyOpt').checked;
      saveSettings({ weekly: on }, { weekly: true, silent: true }).then(function () {
        toast(on ? '주 1회 안심 점검 알림을 켰어요' : '주 1회 안심 점검 알림을 껐어요');
      });
    });

    $('testBtn').addEventListener('click', function () {
      var el = document.querySelector('input[name="sample"]:checked');
      var kind = el ? el.value : 'yt';
      safe(PG.testDetection(kind), null).then(function (d) {
        if (!d) { toast('시험 화면을 열지 못했어요'); return; }
        // 시험 기록은 내역에 남기고, 경보 화면을 바로 띄웁니다.
        state.dets.unshift(d);
        lsSet(K.lastSeen, d.id);
        renderHistory();
        openAlert(d, { beep: true });
      });
    });

    // 주간 안전 점검
    $('checkOpen').addEventListener('click', openCheck);
    $('checkRun').addEventListener('click', runCheck);
    $('checkClose').addEventListener('click', closeCheck);
    $('checkAgain').addEventListener('click', resetCheck);
    $('shareSafe').addEventListener('click', shareSafe);

    $('histList').addEventListener('click', function (e) {
      var delBtn = e.target.closest ? e.target.closest('.hdel') : null;
      if (delBtn) {
        var id = delBtn.getAttribute('data-del');
        safe(PG.deleteDetection ? PG.deleteDetection(id) : null, null).then(function (res) {
          if (res && res.items) state.dets = res.items;
          else state.dets = state.dets.filter(function (d) { return d.id !== id; });
          renderHistory();
          toast('기록을 지웠어요');
        });
        return;
      }
      var row = e.target.closest ? e.target.closest('.hrow') : null;
      if (!row) return;
      var did = row.getAttribute('data-id');
      var d = state.dets.filter(function (x) { return x.id === did; })[0];
      if (d) openAlert(d, { when: fmtTime(d.ts) });
    });

    $('clearHist').addEventListener('click', function () {
      safe(PG.clearDetections(), null).then(function () {
        state.dets = [];
        lsSet(K.lastSeen, '');
        renderHistory();
        toast('감지 내역을 모두 지웠어요');
      });
    });

    $('storeSearch').addEventListener('click', function () {
      safe(PG.openStoreSearch('AJ통신'), null).then(function (r) {
        if (!r || r.ok === false) toast('플레이스토어 앱에서 ‘AJ통신’을 검색해 보세요');
      });
    });

    $('alertClose').addEventListener('click', closeAlert);
    $('alertClose2').addEventListener('click', closeAlert);
    $('muteSiren').addEventListener('click', function () {
      stopAlertSound();
      showStatus('🔇 경보 소리를 꺼습니다. 화면은 그대로 확인하실 수 있어요.');
    });
    $('alert').addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { e.preventDefault(); closeAlert(); }
    });

    Array.prototype.forEach.call(document.querySelectorAll('.tel'), function (a) {
      a.addEventListener('click', function (e) {
        e.preventDefault();
        stopAlertSound();          // 전화를 걸면 경보음을 바로 멈춥니다.
        safe(PG.dial(a.getAttribute('data-number') || '114'), null);
      });
    });

    $('askGuardian').addEventListener('click', function () {
      var panel = $('gpanel');
      panel.classList.toggle('open');
      if (panel.classList.contains('open')) {
        if (state.current) $('gMsg').textContent = guardianMessage(state.current);
        toast(guardianPhone() ? '보낼 문자 내용을 확인하세요' : '복사해서 문자로 보낼 수 있어요');
        try { panel.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) {}
      }
    });

    $('smsBtn').addEventListener('click', function () {
      var num = guardianPhone();
      if (!num) {
        showStatus('⚙️ ‘내 정보 저장’에서 보호자 전화번호를 먼저 넣어 주세요. (아래 복사하기로도 보낼 수 있어요)');
        return;
      }
      var body = state.current ? guardianMessage(state.current) : '';
      safe(PG.sendSms(num, body), null).then(function () {
        showStatus('💬 문자 앱이 열렸어요. 내용을 확인하고 ‘보내기’를 눌러 주세요.');
      });
    });

    $('shareBtn').addEventListener('click', function () {
      var body = state.current ? guardianMessage(state.current) : '';
      safe(PG.share(body), null).then(function (r) {
        if (r && r.copied) {
          toast('복사했어요. 카카오톡 등에 붙여넣기 하세요');
          showStatus('📋 복사했어요. 카카오톡·문자에 붙여넣기만 하면 돼요.');
        } else if (r && r.shared === false) {
          showStatus('공유를 취소했어요. (복사하기로도 보낼 수 있어요)');
        } else {
          showStatus('📤 공유 창에서 보낼 앱(카카오톡 등)을 골라 주세요.');
        }
      });
    });

    $('copyBtn').addEventListener('click', function () {
      var body = state.current ? guardianMessage(state.current) : '';
      safe(PG.copy(body), false).then(function () {
        toast('복사했어요. 문자 앱에서 붙여넣기 하세요');
        showStatus('📋 복사했어요. 문자 앱을 열어 붙여넣기만 하면 돼요.');
      });
    });

    $('markNormal').addEventListener('click', function () {
      if (!state.current) return;
      stopAlertSound();            // 정상 등록을 누르면 경보음을 바로 멈춥니다.
      safe(PG.addException(state.current.id), null).then(function (res) {
        if (res && res.exceptions) state.exc = res.exceptions;
        state.dets = state.dets.map(function (d) {
          if (d.id === state.current.id) d.status = 'normal';
          return d;
        });
        renderHistory();
        renderExceptions();
        showStatus('✅ 정상 등록했어요. 이 서비스는 다시 경보하지 않아요.');
        toast('정상 등록했어요');
        setTimeout(closeAlert, 1400);
      });
    });
  }

  /* ── 알림 표시 권한(안드로이드 13+) ────────────────────────── */
  function askNotificationPermission() {
    if (state.status && state.status.postNotifications) return Promise.resolve();
    if (lsGet(K.askedNotif, '') === '1') return Promise.resolve();
    lsSet(K.askedNotif, '1');
    return safe(PG.requestNotificationPermission(), null).then(function () {
      return refreshStatus();
    });
  }

  /* ── 시작 ──────────────────────────────────────────────────── */
  function boot() {
    if (!PG) {
      toast('앱 연결을 찾지 못했어요. 앱을 다시 열어 주세요.');
      return;
    }
    bind();
    setupBackButton();
    loadAll().then(function () {
      return askNotificationPermission();
    }).then(function () {
      // 감지 알림으로 열렸으면 그 기록을 먼저 경보로 띄웁니다.
      pollAlertRequest();
      // 앱을 처음 열 때, 최근(30분) 새 감지가 있으면 바로 경보로 보여 줍니다.
      return refreshDetections(true);
    }).then(function () {
      // 주간 점검 알림을 눌러 들어왔으면 점검 화면을 바로 보여 줍니다.
      return pollCheckRequest();
    }).catch(function (e) {
      try { console.warn(e); } catch (x) {}
    });

    state.pollTimer = setInterval(function () {
      pollAlertRequest();
      refreshDetections(true);
      pollCheckRequest();
    }, 4000);

    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) { refreshStatus(); pollAlertRequest(); refreshDetections(true); pollCheckRequest(); }
    });

    window.addEventListener('focus', function () { pollAlertRequest(); refreshDetections(true); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
