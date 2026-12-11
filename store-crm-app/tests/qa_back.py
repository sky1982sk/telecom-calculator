#!/usr/bin/env python3
"""휴대폰 매장 고객관리 — 안드로이드 뒤로가기 점검.

확인하는 것
  · 앱(네이티브)에서 @capacitor/app 의 backButton 이벤트를 실제로 받도록 등록되는지
    (화면 번들에 플러그인 JS 를 넣지 않으므로 Capacitor.registerPlugin('App') 경로를 쓴다
     — 1.0.0 은 이 부분이 비어 있어 뒤로가기가 앱을 끄지 못했다)
  · 모달이 열려 있을 때 뒤로가기 → 모달만 닫히고 앱은 종료되지 않는지
  · 모달이 없을 때 뒤로가기 → 앱 종료(exitApp)가 불리는지 (탭을 옮기지 않는지)
  · 네이티브가 직접 부르는 window.__crmHandleBack() 의 반환값이 맞는지

    python3 tests/qa_back.py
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
PORT = 8782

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
window.__calls = [];
window.__backListeners = [];
window.__exitCalls = 0;
window.__registered = [];
window.__status = {
  notifications: true, permission: 'granted', exactAlarm: true, batteryExempt: false,
  nextAt: Date.now() + 3600000, nextAtText: '12월 11일(금) 20:00', pendingCount: 0, dueCount: 0,
  weekendAlarms: false, slotHours: [10,12,14,16,18], statusBarHeight: 24, navBarHeight: 48
};
function rec(name, args) { window.__calls.push({ name: name, args: args || {} }); }
window.Capacitor = {
  isNativePlatform: function () { return true; },
  Plugins: {
    StoreAlarm: {
      sync: function (o) { rec('sync', o); window.__status.pendingCount = (o.tasks || []).length; return Promise.resolve(window.__status); },
      getStatus: function () { rec('getStatus'); return Promise.resolve(window.__status); },
      requestNotifications: function () { rec('requestNotifications'); return Promise.resolve(window.__status); },
      testNotification: function () { rec('testNotification'); return Promise.resolve(window.__status); },
      openExactAlarmSettings: function () { rec('openExactAlarmSettings'); return Promise.resolve(); },
      openBatterySettings: function () { rec('openBatterySettings'); return Promise.resolve(); },
      shareBackup: function () { rec('shareBackup'); return Promise.resolve({ shared: true }); },
      pickBackup: function () { rec('pickBackup'); return Promise.resolve({ cancelled: true }); },
      consumeOpenTarget: function () { rec('consumeOpenTarget'); return Promise.resolve({}); }
    }
  },
  registerPlugin: function (name) {
    window.__registered.push(name);
    var base = {
      addListener: function (ev, cb) {
        if (ev === 'backButton') window.__backListeners.push(cb);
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

        # ───────── A. 웹 모드 ─────────
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror(web): {e}"))
        page.goto(base + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(500)
        ck(page.evaluate("typeof window.__crmHandleBack") == "function", "웹 모드에서도 __crmHandleBack 이 있다")
        ck(page.evaluate("window.__crmHandleBack()") is False, "웹 모드·메인 화면 → false")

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
        page2.wait_for_timeout(900)

        ck("App" in page2.evaluate("window.__registered"), "앱 플러그인을 registerPlugin('App') 으로 확보",
           page2.evaluate("window.__registered"))
        ck(page2.evaluate("window.__backListeners.length") == 1, "backButton 이벤트 수신 등록됨",
           page2.evaluate("window.__backListeners.length"))
        ck(page2.evaluate("window.__crmHandleBack()") is False, "모달 없음 → 네이티브 판단값 false")

        # 1) 모달 없이 뒤로가기 → 종료 (예전처럼 탭을 옮기지 않는다)
        page2.click('[data-action="tab"][data-tab="customers"]')
        page2.wait_for_timeout(250)
        fire_back(page2)
        page2.wait_for_timeout(200)
        ck(page2.evaluate("window.__exitCalls") == 1, "모달 없으면 뒤로가기 → exitApp 호출",
           page2.evaluate("window.__exitCalls"))
        ck(page2.locator('[data-action="tab"][data-tab="customers"]').get_attribute("aria-selected") == "true",
           "뒤로가기가 탭을 옮기지 않음(고객 탭 그대로)")

        # 2) 모달이 열려 있을 때 → 모달만 닫힘
        page2.click('#panel-customers [data-action="load-samples"]')
        page2.wait_for_timeout(600)
        page2.click('#panel-customers [data-action="edit-customer"]')
        page2.wait_for_timeout(400)
        ck(page2.locator("#modal").is_visible(), "고객 정보 수정 모달이 열림")
        ck(page2.evaluate("window.__crmHandleBack()") is True, "모달 열림 → 네이티브 판단값 true")
        page2.wait_for_timeout(450)
        ck(page2.locator("#modal").is_hidden(), "뒤로가기 → 모달만 닫힘")
        ck(page2.evaluate("window.__exitCalls") == 1, "모달만 닫히고 앱은 종료되지 않음",
           page2.evaluate("window.__exitCalls"))
        ck(page2.evaluate("document.body.classList.contains('is-modal')") is False,
           "모달 닫을 때 화면 잠금(body.is-modal)도 풀림")

        # 3) 다시 뒤로가기 → 이번엔 종료
        page2.wait_for_timeout(450)
        fire_back(page2)
        page2.wait_for_timeout(200)
        ck(page2.evaluate("window.__exitCalls") == 2, "모달이 없어진 뒤 뒤로가기 → 앱 종료",
           page2.evaluate("window.__exitCalls"))

        # 4) 모달을 닫은 뒤에도 화면이 정상 동작(고객 목록 유지)
        ck(page2.locator(".cust").count() >= 1, "모달을 닫아도 고객 목록이 그대로",
           page2.locator(".cust").count())

        # 5) 같은 누름이 두 경로로 들어와도 한 번만 처리
        page2.click('#panel-customers [data-action="edit-customer"]')
        page2.wait_for_timeout(400)
        page2.wait_for_timeout(450)
        twice = page2.evaluate("[window.__crmHandleBack(), window.__crmHandleBack()]")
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
