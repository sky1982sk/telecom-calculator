#!/usr/bin/env python3
"""어르신 연락처 안전금고 — 안드로이드 뒤로가기 점검.

확인하는 것
  · 앱(네이티브)에서 @capacitor/app 의 backButton 이벤트를 실제로 받도록 등록되는지
    (화면 번들에 플러그인 JS 를 넣지 않으므로 Capacitor.registerPlugin('App') 경로를 쓴다)
  · 모달·시트가 열려 있을 때 뒤로가기 → 그 창만 닫히고 앱은 종료되지 않는지
  · 창이 없을 때 뒤로가기 → 앱 종료(exitApp)가 불리는지
  · 네이티브가 직접 부르는 window.__cvHandleBack() 의 반환값이 맞는지

    python3 tests/qa_back.py        # 점검만 (스크린샷 없음)
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "www"
PORT = 8781

fails: list[str] = []
notes: list[str] = []


def ck(cond, label, got=""):
    if cond:
        notes.append(f"OK   {label}" + (f"  ({got})" if got != "" else ""))
    else:
        fails.append(f"FAIL {label} :: {got}")


def quiet_server(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))

    class Server(socketserver.TCPServer):
        allow_reuse_address = True

    httpd = Server(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


# 앱(네이티브) 흉내 — Plugins.App 은 없는 상태(실제 웹뷰와 같다) → registerPlugin 경로를 확인한다.
NATIVE_MOCK = """
window.__backListeners = [];
window.__exitCalls = 0;
window.__registered = [];
function stubPlugin(name) {
  var base = {
    addListener: function (ev, cb) {
      if (ev === 'backButton' && name === 'App') window.__backListeners.push(cb);
      return { remove: function () {} };
    },
    exitApp: function () { window.__exitCalls += 1; return Promise.resolve(); }
  };
  return new Proxy(base, {
    get: function (t, p) {
      if (p in t) return t[p];
      if (p === 'then' || p === 'toJSON' || typeof p === 'symbol') return undefined;
      return function () { return Promise.resolve(); };
    }
  });
}
window.Capacitor = {
  isNativePlatform: function () { return true; },
  Plugins: {
    ContactVault: {
      readContacts: function () { return Promise.resolve({ contacts: [] }); },
      addContacts: function () { return Promise.resolve({ added: 0, skipped: 0, failed: 0 }); },
      shareBackup: function () { return Promise.resolve({ shared: true }); },
      getItem: function () { return Promise.resolve({ value: null }); },
      setItem: function () { return Promise.resolve(); },
      removeItem: function () { return Promise.resolve(); }
    }
  },
  registerPlugin: function (name) {
    window.__registered.push(name);
    return stubPlugin(name);
  }
};
"""


def fire_back(page):
    page.evaluate("window.__backListeners[0]()")


def main() -> int:
    httpd = quiet_server(WWW)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(
            viewport={"width": 405, "height": 720},
            device_scale_factor=2,
            locale="ko-KR",
            is_mobile=True,
            has_touch=True,
            user_agent=("Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"),
        )

        # ───────── A. 웹(미리보기) 모드 ─────────
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror(web): {e}"))
        page.goto(base + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(500)
        ck(page.evaluate("typeof window.__cvHandleBack") == "function", "웹 모드에서도 __cvHandleBack 이 있다")
        ck(page.evaluate("window.__cvHandleBack()") is False, "웹 모드·메인 화면 → false(앱 안에서 처리 안 함)")

        # ───────── B. 앱 모드 ─────────
        ctx2 = browser.new_context(
            viewport={"width": 405, "height": 720},
            device_scale_factor=2,
            locale="ko-KR",
            is_mobile=True,
            has_touch=True,
            user_agent=("Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"),
        )
        page2 = ctx2.new_page()
        page2.add_init_script(NATIVE_MOCK)
        page2.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
        page2.on("pageerror", lambda e: errors.append(f"pageerror(native): {e}"))
        page2.goto(base + "/index.html", wait_until="networkidle")
        page2.wait_for_timeout(600)

        ck("App" in page2.evaluate("window.__registered"), "앱 플러그인을 registerPlugin('App') 으로 확보",
           page2.evaluate("window.__registered"))
        ck(page2.evaluate("window.__backListeners.length") == 1, "backButton 이벤트 수신 등록됨",
           page2.evaluate("window.__backListeners.length"))
        ck(page2.locator("#appRoot").is_visible(), "메인 화면이 보임")

        # 1) 창이 없을 때 → 종료
        fire_back(page2)
        page2.wait_for_timeout(150)
        ck(page2.evaluate("window.__exitCalls") == 1, "창이 없으면 뒤로가기 → exitApp 호출",
           page2.evaluate("window.__exitCalls"))

        # 2) 설정 시트가 열려 있을 때 → 시트만 닫힘
        page2.click("#btnSettings")
        page2.wait_for_timeout(200)
        ck(page2.locator("#setVeil").is_visible(), "설정 시트 열림")
        ck(page2.evaluate("window.__cvHandleBack()") is True, "설정 시트 열림 → 네이티브 판단값 true")
        page2.wait_for_timeout(450)
        ck(page2.locator("#setVeil").is_hidden(), "뒤로가기 → 설정 시트 닫힘")
        ck(page2.evaluate("window.__exitCalls") == 1, "설정 시트만 닫히고 앱은 종료되지 않음",
           page2.evaluate("window.__exitCalls"))

        # 3) 비밀번호 모달(설정 시트 위에 겹친 경우) → 위 창부터 하나씩
        page2.click("#btnSettings")
        page2.wait_for_timeout(150)
        page2.click("#pinSwitch")
        page2.wait_for_timeout(250)
        ck(page2.locator("#pinVeil").is_visible(), "비밀번호 모달이 설정 시트 위에 열림")
        fire_back(page2)
        page2.wait_for_timeout(150)
        ck(page2.locator("#pinVeil").is_hidden(), "뒤로가기 1번 → 비밀번호 모달만 닫힘")
        ck(page2.locator("#setVeil").is_visible(), "설정 시트는 그대로 열려 있음")
        ck(page2.evaluate("window.__exitCalls") == 1, "이때도 앱은 종료되지 않음", page2.evaluate("window.__exitCalls"))
        page2.wait_for_timeout(450)
        fire_back(page2)
        page2.wait_for_timeout(150)
        ck(page2.locator("#setVeil").is_hidden(), "뒤로가기 2번 → 설정 시트 닫힘")
        ck(page2.evaluate("window.__exitCalls") == 1, "여전히 앱은 종료되지 않음", page2.evaluate("window.__exitCalls"))
        page2.wait_for_timeout(450)
        fire_back(page2)
        page2.wait_for_timeout(150)
        ck(page2.evaluate("window.__exitCalls") == 2, "뒤로가기 3번(창 없음) → 앱 종료", page2.evaluate("window.__exitCalls"))

        # 4) 모달을 닫은 뒤에도 다시 열린다(약속이 멈춰 있지 않음)
        page2.click("#btnSettings")
        page2.wait_for_timeout(150)
        page2.click("#pinSwitch")
        page2.wait_for_timeout(250)
        ck(page2.locator("#pinVeil").is_visible(), "뒤로가기로 닫은 뒤에도 비밀번호 모달이 다시 열림")
        page2.click("#pinCancel")
        page2.wait_for_timeout(150)
        page2.click("#setClose")
        page2.wait_for_timeout(150)

        # 5) 확인 모달 / 보내기 시트도 같은 규칙
        page2.evaluate("document.getElementById('confirmVeil').hidden = false")
        page2.wait_for_timeout(150)
        ck(page2.evaluate("window.__cvHandleBack()") is True, "확인 모달 열림 → 판단값 true")
        page2.wait_for_timeout(450)
        ck(page2.locator("#confirmVeil").is_hidden(), "뒤로가기 → 확인 모달 닫힘")

        page2.evaluate("document.getElementById('shareVeil').hidden = false")
        page2.wait_for_timeout(150)
        fire_back(page2)
        page2.wait_for_timeout(150)
        ck(page2.locator("#shareVeil").is_hidden(), "뒤로가기 → 보내기 시트 닫힘")
        ck(page2.evaluate("window.__exitCalls") == 2, "보내기 시트를 닫아도 앱은 살아 있음",
           page2.evaluate("window.__exitCalls"))

        # 6) 같은 누름이 두 경로로 들어와도 한 번만 처리
        page2.evaluate("document.getElementById('setVeil').hidden = false")
        page2.wait_for_timeout(450)
        twice = page2.evaluate("[window.__cvHandleBack(), window.__cvHandleBack()]")
        ck(twice == [True, True], "같은 누름의 중복 호출은 두 번째도 true(종료하지 않음)", twice)

        ctx2.close()
        ctx.close()
        browser.close()

    httpd.shutdown()

    real_errors = [e for e in errors if "favicon" not in e]
    ck(not real_errors, "콘솔·페이지 오류 없음", "; ".join(real_errors[:3]))

    print("\n".join(notes))
    if fails:
        print("\n" + "\n".join(fails))
        print(f"\n{len(fails)}건 실패 / {len(notes) + len(fails)}건 점검")
        return 1
    print(f"\n모두 통과 ({len(notes)}건)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
