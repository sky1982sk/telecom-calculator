/* =============================================================================
   bridge.js — 어르신 연락처 안전금고 네이티브 브리지
   -----------------------------------------------------------------------------
   · 앱(Capacitor) 안에서는 네이티브 플러그인 ContactVault 를 찾아
     window.ContactVaultNative 에 넣습니다.
   · 일반 웹 브라우저(미리보기)에서는 null 이 되고, 화면은 체험(미리보기) 모드로
     돌아갑니다. 그래서 index.html 을 그냥 열어도 오류 없이 확인할 수 있습니다.

   네이티브 플러그인(android/.../ContactVaultPlugin.java)이 제공하는 메서드
     readContacts()                 → { contacts: [{name, number, norm}] }
     addContacts({contacts:[...]})  → { added, skipped, failed }
     shareBackup({filename, content, mimeType})
                                  ※ 파일만 보낸다(글·제목을 넣으면 카카오톡이 글만 보낸다)
     shareText({text, subject})     안심 소식을 공유 시트(카톡 등)로 보내기
     getItem({key}) / setItem({key, value}) / removeItem({key})
     getWeeklyState() / setWeeklyCheck({enabled}) / requestNotificationPermission()
     openNotificationSettings() / takePendingAction()
   ========================================================================== */
(function () {
  'use strict';

  var plugin = null;

  function resolvePlugin() {
    var cap = window.Capacitor;
    if (!cap) return null;
    try {
      if (typeof cap.isNativePlatform === 'function' && !cap.isNativePlatform()) return null;
      if (cap.Plugins && cap.Plugins.ContactVault) return cap.Plugins.ContactVault;
      if (typeof cap.registerPlugin === 'function') return cap.registerPlugin('ContactVault');
    } catch (e) { /* 브리지가 없으면 미리보기 모드로 */ }
    return null;
  }

  plugin = resolvePlugin();
  window.ContactVaultNative = plugin;
  window.ContactVaultBridge = {
    available: !!plugin,
    version: '1.0.3'
  };
})();
