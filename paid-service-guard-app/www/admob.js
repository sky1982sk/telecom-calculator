/* =============================================================================
   admob.js — 유료 부가서비스 경보 광고 브리지
   -----------------------------------------------------------------------------
   · 네이티브(Capacitor + @capacitor-community/admob) 안에서만 동작합니다.
   · 웹 미리보기에서는 아무 것도 하지 않습니다.
   · 배너 1개만, 평상시 상태 화면 맨 아래에 띄웁니다. 경보(빨간) 화면에서는
     광고를 숨깁니다 — 경보 화면에는 광고가 없습니다.
   · 광고가 실제로 로드된 경우에만 .ad-slot 높이(--ad-h)를 열어 화면을 가리지 않습니다.

   ▶ 지금은 Google 공식 테스트 ID 로 빌드되어 있습니다(실제 광고 아님).
     실제 출시 전에 AdMob 콘솔에서 이 앱용 앱 ID·배너 광고 단위를 만든 뒤
       - 아래 CONFIG.adId   : 배너 광고 단위 ID
       - CONFIG.isTesting   : false
       - scripts/patch-android.py 의 TEST_ADMOB_APP_ID → 실제 앱 ID
     세 곳을 바꿔 주세요. (임의의 값을 지어내면 광고가 뜨지 않습니다)
   ========================================================================== */
(function () {
  'use strict';

  var CONFIG = {
    enabled: true,
    /* Google 공식 테스트 배너 광고 단위 */
    adId: 'ca-app-pub-3940256099942544/6300978111',
    /* 테스트 ID 이므로 true. 실제 ID 로 바꿀 때 false 로. */
    isTesting: true,
    adSize: 'ADAPTIVE_BANNER',
    position: 'BOTTOM_CENTER',
    margin: 0
  };

  function noop() { return Promise.resolve(); }

  var api = {
    available: false,
    shown: false,
    showBanner: noop,
    hideBanner: noop,
    setAdSpace: function () {}
  };
  window.PaidGuardAds = api;

  function nativePlugin(name) {
    var cap = window.Capacitor;
    if (!cap || typeof cap.isNativePlatform !== 'function') return null;
    try {
      if (!cap.isNativePlatform()) return null;
      if (cap.Plugins && cap.Plugins[name]) return cap.Plugins[name];
      if (typeof cap.registerPlugin === 'function') return cap.registerPlugin(name);
    } catch (e) { /* 브리지 없음 */ }
    return null;
  }

  var admob = CONFIG.enabled ? nativePlugin('AdMob') : null;
  if (!admob) return;   // 웹 미리보기: 여기서 끝

  api.available = true;

  function setAdSpace(height) {
    var h = Math.max(0, Math.round(Number(height) || 0));
    try {
      document.documentElement.style.setProperty('--ad-h', h + 'px');
      window.dispatchEvent(new CustomEvent('paid-guard-ad-space', { detail: { height: h } }));
    } catch (e) {}
  }
  api.setAdSpace = setAdSpace;

  function readSize() {
    if (typeof admob.getBannerSize !== 'function') return;
    admob.getBannerSize().then(function (s) {
      if (s && s.height > 0) setAdSpace(s.height);
    }).catch(function () {});
  }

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
  }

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
    }).then(function () {
      api.shown = true;
      readSize();
    }).catch(function () { setAdSpace(0); });
  }

  api.showBanner = showBanner;
  api.hideBanner = function () {
    api.shown = false;
    setAdSpace(0);
    if (typeof admob.hideBanner === 'function') return admob.hideBanner().catch(noop);
    return Promise.resolve();
  };

  api.showPrivacyOptions = function () {
    if (typeof admob.showPrivacyOptionsForm !== 'function') return Promise.resolve(false);
    return admob.showPrivacyOptionsForm().then(function () { return true; }).catch(function () { return false; });
  };

  function boot() {
    bindEvents();
    var ready = typeof admob.initialize === 'function'
      ? admob.initialize({}).catch(function () {})
      : Promise.resolve();
    ready.then(requestConsent).then(showBanner).catch(function () { setAdSpace(0); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
