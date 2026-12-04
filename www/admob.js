/* =============================================================================
   admob.js — 통신비 계산기 광고 브리지
   -----------------------------------------------------------------------------
   · 네이티브(Capacitor + @capacitor-community/admob) 안에서만 동작합니다.
   · 일반 웹 브라우저·미니앱·파일로 열었을 때는 아무 것도 하지 않고,
     window.TelecomAds 에 빈 함수만 두어 페이지가 오류 없이 돌아갑니다.
   · 배너는 화면 맨 아래(탭바 아래)에 예약된 자리에 겹치도록 띄우고,
     광고가 실제로 로드된 경우에만 index.html 의 .ad-slot 높이를 엽니다.

   ▶ 출시 전에 바꿀 값 (아래 CONFIG)
     adId      : AdMob 콘솔에서 만든 '배너' 광고 단위 ID (아래에 실제 발급 ID 반영됨)
     isTesting : false = 실제 광고. 테스트 build 에서는 true 로 바꿔 쓰세요.
     앱 ID      : scripts/patch-android.py 의 기본값(실제 발급 ID) 또는 ADMOB_APP_ID 환경변수
   ========================================================================== */
(function () {
  'use strict';

  var CONFIG = {
    enabled: true,
    /* AdMob 발급 배너 광고 단위: '통신비계산기_하단배너' (2026-12-03 발급) */
    adId: 'ca-app-pub-7021579781662474/5025341671',
    /* 출시 빌드: 실제 광고 요청. 실제 ID로 반복 클릭·테스트하면 정책 위반이므로 주의. */
    isTesting: false,
    adSize: 'ADAPTIVE_BANNER',
    position: 'BOTTOM_CENTER',
    /* 배너를 화면 맨 아래에서 띄울 때의 여백(dp). 상태바/내비바에 가리면 값을 키우세요. */
    margin: 0
  };

  function noop() { return Promise.resolve(); }

  /* 웹용 안전한 기본값 — 네이티브가 아니면 이 객체가 그대로 남는다 */
  var api = {
    available: false,
    showBanner: noop,
    hideBanner: noop,
    showPrivacyOptions: noop,
    setAdSpace: function () {}
  };
  window.TelecomAds = api;

  /* Capacitor 전역 브리지에서 플러그인 프록시를 얻는다.
     (번들러 없이도 Capacitor.registerPlugin 으로 네이티브 플러그인을 부를 수 있다) */
  function nativePlugin(name) {
    var cap = window.Capacitor;
    if (!cap || typeof cap.isNativePlatform !== 'function') return null;
    try {
      if (!cap.isNativePlatform()) return null;
      if (cap.Plugins && cap.Plugins[name]) return cap.Plugins[name];
      if (typeof cap.registerPlugin === 'function') return cap.registerPlugin(name);
    } catch (e) { /* 브리지가 없으면 조용히 포기 */ }
    return null;
  }

  var admob = CONFIG.enabled ? nativePlugin('AdMob') : null;
  if (!admob) return;                       // 웹·미니앱: 여기서 끝

  api.available = true;

  /* 광고 자리 높이 예약/해제 */
  function setAdSpace(height) {
    var h = Math.max(0, Math.round(Number(height) || 0));
    try {
      document.documentElement.style.setProperty('--ad-h', h + 'px');
      document.body.classList.toggle('has-ad', h > 0);
      window.dispatchEvent(new CustomEvent('telecom-ad-space', { detail: { height: h } }));
    } catch (e) {}
  }
  api.setAdSpace = setAdSpace;

  function readSize() {
    if (typeof admob.getBannerSize !== 'function') return;
    admob.getBannerSize().then(function (s) {
      if (s && s.height > 0) setAdSpace(s.height);
    }).catch(function () {});
  }

  /* 이벤트: 로드되면 높이를 실제 배너 크기로 맞추고, 실패하면 자리를 닫는다 */
  function bindEvents() {
    if (typeof admob.addListener !== 'function') return;
    var on = function (name, fn) {
      try {
        var r = admob.addListener(name, fn);
        if (r && typeof r.catch === 'function') r.catch(function () {});
      } catch (e) {}
    };
    on('bannerAdLoaded', readSize);
    on('bannerAdSizeChanged', readSize);
    on('bannerAdFailedToLoad', function () { setAdSpace(0); });
    on('bannerAdClosed', function () { /* 광고 클릭 후 돌아오면 배너는 그대로 남는다 */ });
  }

  /* UMP(Google 동의 관리) — 국내 사용자는 대부분 NOT_REQUIRED 라 바로 넘어간다.
     EEA 등 동의가 필요한 지역에서만 양식이 뜨고, 실패해도 광고는 계속 시도한다. */
  function requestConsent() {
    if (typeof admob.requestConsentInfo !== 'function') return Promise.resolve();
    return admob.requestConsentInfo({}).then(function (info) {
      var required = info && info.status === 'REQUIRED' && info.isConsentFormAvailable !== false;
      if (required && typeof admob.showConsentForm === 'function') {
        return admob.showConsentForm().catch(function () {});
      }
      return null;
    }).catch(function () { return null; });
  }

  function showBanner() {
    if (typeof admob.showBanner !== 'function') return Promise.resolve();
    return admob.showBanner({
      adId: CONFIG.adId,
      adSize: CONFIG.adSize,
      position: CONFIG.position,
      margin: CONFIG.margin,
      isTesting: CONFIG.isTesting
    }).then(readSize).catch(function () { setAdSpace(0); });
  }

  api.showBanner = showBanner;
  api.hideBanner = function () {
    setAdSpace(0);
    if (typeof admob.hideBanner === 'function') return admob.hideBanner().catch(noop);
    return Promise.resolve();
  };

  /* 앱 정보 시트의 '광고 개인정보 설정' 버튼 */
  api.showPrivacyOptions = function () {
    if (typeof admob.showPrivacyOptionsForm !== 'function') return Promise.resolve(false);
    return admob.showPrivacyOptionsForm().then(function () { return true; }).catch(function () { return false; });
  };

  /* 앱 시작: SDK 초기화 → 동의 확인 → 배너 */
  function boot() {
    bindEvents();
    var ready = typeof admob.initialize === 'function'
      ? admob.initialize({}).catch(function () { /* 매니페스트에 앱 ID가 없으면 여기로 온다 */ })
      : Promise.resolve();
    ready.then(requestConsent).then(showBanner).catch(function () { setAdSpace(0); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
