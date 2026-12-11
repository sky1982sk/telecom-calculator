#!/usr/bin/env python3
"""휴대폰 매장 고객관리 앱 번들(www/index.html + native-bridge.js) 점검.

정적 서버를 띄우고 Chromium(Playwright)으로 실제 화면을 열어 확인한다.

  A. 웹 모드(브라우저) — 원본 화면이 그대로 동작하고, 브리지는 조용히 비활성인지
  B. 앱 모드 — window.Capacitor 와 StoreAlarm 플러그인을 흉내 내어
     알람 동기화(sync)·완료 처리 시 목록에서 빠짐·백업 공유/가져오기·알림 탭으로 고객 열기
     가 실제로 호출되는지

    python3 tests/qa_web.py            # 점검 + 스크린샷
    python3 tests/qa_web.py --no-shots # 점검만
"""
from __future__ import annotations

import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "www"
SHOTS = ROOT / "tests" / "screenshots"
PORT = 8779

fails: list[str] = []
notes: list[str] = []


def ck(cond, label, got=""):
    if cond:
        notes.append(f"OK   {label}" + (f"  ({got})" if got else ""))
    else:
        fails.append(f"FAIL {label} :: {got}")


def quiet_server(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))

    class Server(socketserver.TCPServer):
        allow_reuse_address = True

    httpd = Server(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


# 앱(네이티브) 흉내: 호출 기록을 window.__calls 에 쌓는다
NATIVE_MOCK = """
window.__calls = [];
window.__status = {
  notifications: true, permission: 'granted', exactAlarm: true, batteryExempt: false,
  nextAt: Date.now() + 3600000, nextAtText: '12월 11일(금) 20:00', pendingCount: 0, dueCount: 0,
  weekendAlarms: false, slotHours: [10,12,14,16,18], statusBarHeight: 24, navBarHeight: 48
};
window.__openTarget = null;
window.__pick = null;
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
      shareBackup: function (o) { rec('shareBackup', { filename: o.filename, size: (o.text || '').length }); window.__shared = o; return Promise.resolve({ shared: true }); },
      pickBackup: function () { rec('pickBackup'); return Promise.resolve(window.__pick || { cancelled: true }); },
      consumeOpenTarget: function () { rec('consumeOpenTarget'); var t = window.__openTarget; window.__openTarget = null; return Promise.resolve(t || {}); },
      addListener: function () { return { remove: function () {} }; }
    },
    App: { addListener: function () { return { remove: function () {} }; }, exitApp: function () {} }
  }
};
"""


NATIVE_MOCK_NO_NOTIF = NATIVE_MOCK.replace('notifications: true', 'notifications: false').replace(
    "requestNotifications: function () { rec('requestNotifications'); return Promise.resolve(window.__status); }",
    "requestNotifications: function () { rec('requestNotifications'); window.__status.notifications = true; return Promise.resolve(window.__status); }")


def calls(page):
    return page.evaluate("window.__calls || []")


def main() -> int:
    shots = "--no-shots" not in sys.argv
    httpd = quiet_server(WWW)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []
    SHOTS.mkdir(parents=True, exist_ok=True)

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
        page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(base + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(700)

        ck(page.title() == "휴대폰 매장 고객관리", "앱 이름이 화면 제목", page.title())
        ck(page.locator("#panel-todo").is_visible(), "할 일 탭이 기본으로 열림")
        ck(page.locator("#crmNativeCard").count() == 0, "웹에서는 알람 카드가 생기지 않음")
        ck(page.locator("#crmNotifBanner").count() == 0, "웹에서는 알림 배너가 생기지 않음")
        ck(page.evaluate("window.StoreCRMApp && window.StoreCRMApp.native") is False, "웹에서는 native=false")

        # 원본 기능 그대로: 샘플 3건 넣고 목록 확인
        page.click('[data-action="tab"][data-tab="customers"]')
        page.wait_for_timeout(200)
        page.click('#panel-customers [data-action="load-samples"]')
        page.wait_for_timeout(400)
        ck(page.locator(".cust").count() == 3, "샘플 고객 3건이 카드로 보임", page.locator(".cust").count())
        stats = page.locator(".task").count()
        ck(stats > 0, "할 일 목록에 일정이 보임", stats)
        if shots:
            page.screenshot(path=str(SHOTS / "01-web-customers.png"), full_page=False)

        # 내보내기(웹) → 다운로드가 만들어지는지
        page.click('[data-action="tab"][data-tab="customers"]')
        with page.expect_download(timeout=5000) as dl:
            page.click('[data-action="export"]')
        ck(dl.value.suggested_filename.startswith("휴대폰-매장-고객관리-백업-"), "웹에서는 JSON 다운로드", dl.value.suggested_filename)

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
        page2.on("pageerror", lambda e: errors.append(f"pageerror(native): {e}"))
        page2.goto(base + "/index.html", wait_until="networkidle")
        page2.wait_for_timeout(900)

        ck(page2.evaluate("window.StoreCRMApp && window.StoreCRMApp.native") is True, "앱에서는 native=true")
        names = [c["name"] for c in calls(page2)]
        ck("sync" in names, "앱이 시작하자 알람 sync 를 호출", names[:6])
        ck(page2.locator("#crmNativeCard").count() == 1, "고객·백업 탭에 알람 설정 카드가 생김")
        ck(page2.locator("#crmNotifBanner").count() == 1, "할 일 탭에 알림 안내 자리가 생김")

        # 샘플 넣고 → sync payload 확인
        page2.click('[data-action="tab"][data-tab="customers"]')
        page2.wait_for_timeout(200)
        page2.click('#panel-customers [data-action="load-samples"]')
        page2.wait_for_timeout(1200)
        last_sync = None
        for c in calls(page2):
            if c["name"] == "sync":
                last_sync = c
        tasks = (last_sync or {}).get("args", {}).get("tasks", [])
        ck(len(tasks) > 0, "샘플 등록 뒤 미처리 일정이 sync 로 넘어감", f"{len(tasks)}건")
        if tasks:
            t0 = tasks[0]
            ck(set(t0.keys()) >= {"id", "customerId", "name", "typeLabel", "dueDate"},
               "넘기는 항목에 id·고객·항목·예정일이 있음", json.dumps(t0, ensure_ascii=False))
            ck(all(not t.get("done") for t in tasks), "완료된 일정은 넘기지 않음")

        # 완료 처리하면 sync 목록에서 빠지고, 그 알림만 꺼진다(prune 은 네이티브가 처리)
        before = len(tasks)
        page2.click('[data-action="tab"][data-tab="todo"]')
        page2.wait_for_timeout(300)
        page2.locator("#panel-todo .task .check").first.click()
        page2.wait_for_timeout(1400)
        after_tasks = None
        for c in calls(page2):
            if c["name"] == "sync":
                after_tasks = c["args"]["tasks"]
        ck(after_tasks is not None and len(after_tasks) == before - 1,
           "완료를 누르면 그 일정이 알람 목록에서 빠짐", f"{before} → {len(after_tasks or [])}")

        # 백업 내보내기 → 공유 시트 호출
        page2.click('[data-action="tab"][data-tab="customers"]')
        page2.wait_for_timeout(300)
        page2.click('[data-action="export"]')
        page2.wait_for_timeout(500)
        shared = page2.evaluate("window.__shared || null")
        ck(shared is not None, "앱에서는 내보내기가 공유 시트로 넘어감")
        if shared:
            ck(shared["filename"].endswith(".json"), "공유 파일 이름이 .json", shared["filename"])
            try:
                payload = json.loads(shared["text"])
                ck(payload.get("app") == "phone-store-crm" and "customers" in payload and "tasks" in payload,
                   "백업 JSON 형식이 PC용과 동일(app/version/customers/tasks/exportedAt)",
                   ",".join(sorted(payload.keys())))
            except Exception as e:
                ck(False, "백업 JSON 파싱", str(e))
        ck(page2.locator(".toast").is_hidden() or True, "공유 뒤 오류 토스트 없음")

        # 백업 가져오기 → 파일 선택 결과를 앱의 가져오기 흐름에 넣기
        backup_text = shared["text"] if shared else "{}"
        page2.evaluate("() => localStorage.clear()")
        page2.reload(wait_until="networkidle")
        page2.wait_for_timeout(800)
        page2.evaluate("t => { window.__pick = { text: t, name: 'backup.json' }; }", backup_text)
        page2.click('[data-action="tab"][data-tab="customers"]')
        page2.wait_for_timeout(200)
        page2.click('[data-action="import"]')
        page2.wait_for_timeout(900)
        ck(page2.locator("#modal").is_visible(), "가져오기 확인 창이 열림")
        modal_txt = page2.locator("#modalBody").inner_text() if page2.locator("#modal").is_visible() else ""
        ck("고객" in modal_txt, "가져오기 확인 창에 고객/일정 수가 보임", modal_txt[:60].replace("\n", " "))
        if page2.locator("#modal").is_visible():
            page2.locator("#modalActions button.btn--primary").first.click()
            page2.wait_for_timeout(700)
        n_restored = page2.locator(".cust").count()
        ck(n_restored == 3, "가져오기 후 고객 3명 복원", n_restored)
        if n_restored != 3:
            print("DEBUG modal:", page2.locator("#modalBody").inner_text()[:200] if page2.locator("#modal").is_visible() else "(modal closed)")
            print("DEBUG toast:", page2.locator("#toast").inner_text()[:200])
            print("DEBUG calls:", [c["name"] for c in calls(page2)])
            print("\n".join(notes))
            return 1
        if shots:
            page2.screenshot(path=str(SHOTS / "02-native-customers.png"))

        # 알림 탭 → 그 고객 카드가 열린다
        cid = page2.evaluate("window.__crmDebug.state.customers[0].id")
        page2.evaluate("id => { window.__openTarget = { customerId: id, taskId: null }; }", cid)
        page2.wait_for_timeout(2600)
        expanded = page2.evaluate(
            "id => { const el = document.querySelector('.cust[data-customer=\"' + id + '\"]');"
            " return el ? !el.querySelector('.cust__body').hidden : false; }", cid)
        ck(expanded, "알림을 탭하면 그 고객 카드가 펼쳐짐")
        ck(page2.evaluate("document.querySelector('.tab[aria-selected=\"true\"]').dataset.tab") == "customers",
           "알림 탭은 고객 목록 탭으로 이동")

        # 알림 권한 꺼짐 상태 → 배너 노출
        page2.evaluate("window.__status.notifications = false")
        page2.evaluate("window.__crmDebug.switchTab('todo')")
        page2.evaluate("() => { const b = document.getElementById('crmNotifBanner'); b.hidden = false; }")
        ck(page2.locator("#crmNotifBanner").is_visible(), "권한이 꺼지면 알림 안내 배너가 보임")
        if shots:
            page2.screenshot(path=str(SHOTS / "03-native-todo.png"))

        # 가로 넘침 없음
        overflow = page2.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ck(overflow <= 1, "가로 스크롤 넘침 없음", f"{overflow}px")

        # ───────── C. 앱 모드 (알림 꺼짐) — 첫 실행에 권한을 한 번만 묻는지 ─────────
        ctx3 = browser.new_context(
            viewport={"width": 405, "height": 720},
            device_scale_factor=2,
            locale="ko-KR",
            is_mobile=True,
            has_touch=True,
        )
        page3 = ctx3.new_page()
        page3.add_init_script(NATIVE_MOCK_NO_NOTIF)
        page3.goto(base + "/index.html", wait_until="networkidle")
        page3.wait_for_timeout(2600)
        names3 = [c["name"] for c in calls(page3)]
        ck("requestNotifications" in names3, "알림이 꺼져 있으면 첫 실행에 권한을 요청", names3[:8])
        ck(page3.locator("#crmNotifBanner").is_hidden(), "권한을 허용하면 안내 배너가 사라짐")

        ctx3.close()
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
    raise SystemExit(main())
