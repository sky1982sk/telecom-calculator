#!/usr/bin/env python3
"""플레이스토어 등록용 스크린샷 촬영 (1215×2160 = 405×720 @3x, 9:16).

앱 모드(StoreAlarm 플러그인 흉내)로 열어서 실제 폰 화면과 같은 모습을 담는다.
    LD_LIBRARY_PATH=/workspace/.tmp/sysroot/usr/lib/x86_64-linux-gnu python3 tests/make_screens.py
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "www"
OUT = ROOT / "store" / "screenshots"
PORT = 8781

MOCK = """
window.__status = {
  notifications: true, permission: 'granted', exactAlarm: true, batteryExempt: false,
  nextAt: 0, nextAtText: '12월 12일(토) 12:00', pendingCount: 9, dueCount: 2,
  weekendAlarms: false, slotHours: [10,12,14,16,18], statusBarHeight: 24, navBarHeight: 48
};
window.Capacitor = {
  isNativePlatform: function () { return true; },
  Plugins: {
    StoreAlarm: {
      sync: function () { return Promise.resolve(window.__status); },
      getStatus: function () { return Promise.resolve(window.__status); },
      requestNotifications: function () { return Promise.resolve(window.__status); },
      testNotification: function () { return Promise.resolve(window.__status); },
      openExactAlarmSettings: function () { return Promise.resolve(); },
      openBatterySettings: function () { return Promise.resolve(); },
      shareBackup: function () { return Promise.resolve({ shared: true }); },
      pickBackup: function () { return Promise.resolve({ cancelled: true }); },
      consumeOpenTarget: function () { return Promise.resolve({}); },
      addListener: function () { return { remove: function () {} }; }
    },
    App: { addListener: function () { return { remove: function () {} }; }, exitApp: function () {} }
  }
};
"""


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(WWW), **kw)

    class Server(socketserver.TCPServer):
        allow_reuse_address = True

    httpd = Server(("127.0.0.1", PORT), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(
            viewport={"width": 405, "height": 720},
            device_scale_factor=3,
            locale="ko-KR",
            is_mobile=True,
            has_touch=True,
            user_agent=("Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"),
        )
        page = ctx.new_page()
        page.add_init_script(MOCK)
        page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        page.wait_for_timeout(600)

        # 샘플 3건으로 화면 채우기
        page.click('[data-action="tab"][data-tab="customers"]')
        page.wait_for_timeout(200)
        page.click('#panel-customers [data-action="load-samples"]')
        page.wait_for_timeout(4500)  # 토스트가 사라질 때까지

        # 1) 할 일
        page.click('[data-action="tab"][data-tab="todo"]')
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "01-todo.png"))

        # 2) 고객 목록 (한 명 펼침)
        page.click('[data-action="tab"][data-tab="customers"]')
        page.wait_for_timeout(300)
        page.locator(".cust__toggle").first.click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "02-customers.png"))

        # 3) 알람 설정 카드
        page.evaluate("() => { const c = document.getElementById('crmNativeCard'); if (c) c.scrollIntoView({block:'center'}); }")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "03-alarm-settings.png"))

        # 4) 고객 등록 화면
        page.click('[data-action="tab"][data-tab="new"]')
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "04-new-customer.png"))

        ctx.close()
        browser.close()

    httpd.shutdown()
    for f in sorted(OUT.glob("*.png")):
        print(f"{f.name}: {f.stat().st_size // 1024}KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
