#!/usr/bin/env python3
"""1.0.3 수정 확인 — 두 가지 실제 버그가 다시 생기지 않는지 본다.

1) 버그 1: '내 폰 연락처 805명' vs '금고 보관 중 680명'
   안드로이드 주소록은 같은 번호가 구글·삼성·카카오 계정마다 여러 줄로 나온다.
   이제 readContacts(네이티브)와 화면(dedupeContacts)이 **정규화한 번호 하나 = 한 사람** 으로
   합치므로, 저장 직후 '내 폰 연락처 N명' 과 '금고 보관 중 N명' 이 같아야 한다.

2) 버그 2: '금고 파일 카카오톡으로 보내기' 가 파일 없이 글만 가던 문제
   shareBackup 에 text/subject 를 넘기지 않아야 한다(카카오톡이 글이 있으면 파일을 버린다).

브라우저 미리보기 모드에서는 네이티브가 없으므로, bridge.js 를 가로채
중복 번호가 섞인 가짜 주소록을 돌려주는 플러그인을 끼워 넣고 확인한다.

    python3 tests/qa_v103.py
"""
from __future__ import annotations

import functools
import http.server
import json
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "www"
PORT = 8776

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


def num_of(page, sel):
    txt = page.inner_text(sel)
    digits = "".join(ch for ch in txt if ch.isdigit())
    return int(digits) if digits else -1


# 같은 번호가 계정마다 여러 줄로 들어 있는 실제 주소록 모양(6줄 → 4명)
STUB = r"""
(function () {
  var store = {};
  var shareCalls = [];
  var rows = [
    { name: '큰아들 민수', number: '010-2345-6789' },
    { name: '큰아들 민수', number: '+82 10-2345-6789' },
    { name: '', number: '010-2345-6789' },
    { name: '작은딸 지영', number: '010-3456-7890' },
    { name: '작은딸 지영', number: '010-3456 7890' },
    { name: '동네 내과 원장님', number: '053-621-1234' },
    { name: 'AJ통신 사장님', number: '010-8214-0004' }
  ];
  window.__shareCalls = shareCalls;
  window.ContactVaultNative = {
    checkPermissions: function () { return Promise.resolve({ read: 'granted', write: 'granted' }); },
    requestPermissions: function () { return Promise.resolve({ read: 'granted' }); },
    readContacts: function () {
      /* 네이티브 1.0.3 은 여기서 이미 번호 기준으로 합쳐서 돌려준다 */
      return Promise.resolve({ contacts: rows });
    },
    addContacts: function (o) {
      var n = (o && o.contacts ? o.contacts.length : 0);
      return Promise.resolve({ added: n, skipped: 0, failed: 0 });
    },
    shareBackup: function (o) { shareCalls.push(o); return Promise.resolve({ ok: true }); },
    shareText: function () { return Promise.resolve({ ok: true }); },
    getItem: function (o) { return Promise.resolve({ value: store[o.key] === undefined ? null : store[o.key] }); },
    setItem: function (o) { store[o.key] = o.value; return Promise.resolve({ ok: true }); },
    removeItem: function (o) { delete store[o.key]; return Promise.resolve({ ok: true }); },
    getWeeklyState: function () { return Promise.resolve({ enabled: true, notifications: true, notificationsEnabled: true }); },
    setWeeklyCheck: function () { return Promise.resolve({ enabled: true, notifications: true, notificationsEnabled: true }); },
    requestNotificationPermission: function () { return Promise.resolve({ enabled: true, notifications: true, notificationsEnabled: true }); },
    openNotificationSettings: function () { return Promise.resolve({ ok: true }); },
    takePendingAction: function () { return Promise.resolve({ action: '' }); }
  };
  window.ContactVaultBridge = { available: true, version: '1.0.3' };
})();
"""


def main() -> int:
    httpd = quiet_server(WWW)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 405, "height": 720}, locale="ko-KR")
        page = ctx.new_page()
        # bridge.js 를 가짜 네이티브로 바꿔치기 (index.html 의 인라인 스크립트보다 먼저 실행된다)
        page.route("**/bridge.js", lambda route: route.fulfill(
            status=200, content_type="application/javascript", body=STUB))
        page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))

        page.goto(base + "/index.html")
        page.wait_for_timeout(700)

        # 1. 중복 번호를 합쳐 4명으로 센다
        ck(num_of(page, "#phoneCount") == 4, "중복 번호를 합쳐 4명으로 센다",
           page.inner_text("#phoneCount"))
        ck(not page.is_visible("#demoBox"), "미리보기 체험 상자가 뜨지 않는다(앱 모드)")

        # 2. 저장하기 → 확인 모달 → 금고 4명
        page.click("#btnSave")
        page.wait_for_timeout(400)
        ck(page.is_visible("#confirmVeil"), "저장 확인 모달")
        ck("4명" in page.inner_text("#cfTitle"), "새로 넣을 인원 4명", page.inner_text("#cfTitle"))
        page.click("#cfOk")
        page.wait_for_timeout(500)
        phone = num_of(page, "#phoneCount")
        vault = num_of(page, "#vaultCount")
        ck(vault == 4, "금고에 4명 저장", page.inner_text("#vaultCount"))
        ck(phone == vault, "저장 직후 '내 폰 연락처' = '금고 보관 중'", f"{phone} vs {vault}")
        ck(not page.is_visible("#missingBanner"), "저장 직후 지워짐 안내가 없다")

        # 3. 이름 없는 줄이 먼저 잡혀도 이름 있는 이름을 쓴다
        first = page.inner_text("#contactList .contact-row:last-child .contact-name")
        ck(first.strip() == "큰아들 민수", "같은 번호는 이름 있는 쪽 이름 유지", first)

        # 4. 파일 보내기 — 글·제목 없이 파일만 넘긴다(카카오톡이 글만 보내던 원인)
        page.click("#btnShare")
        page.wait_for_timeout(300)
        page.click("#shareTxt")
        page.wait_for_timeout(500)
        calls = page.evaluate("window.__shareCalls")
        last = calls[-1] if calls else {}
        ck(bool(calls), "shareBackup 이 호출됐다", str(last.get("filename")))
        ck("text" not in last, "EXTRA_TEXT 로 보낼 글을 넘기지 않는다", json.dumps(sorted(last.keys())))
        ck("subject" not in last, "EXTRA_SUBJECT 도 넘기지 않는다", json.dumps(sorted(last.keys())))
        ck(str(last.get("filename", "")).endswith(".txt"), "파일 이름이 .txt", str(last.get("filename")))
        ck("BEGIN:VCARD" not in str(last.get("content", ""))[:40],
           "txt 백업 내용이 들어 있다", str(last.get("content", ""))[:20])

        # 5. vcf 도 파일만
        page.click("#btnShare")
        page.wait_for_timeout(300)
        page.click("#shareVcf")
        page.wait_for_timeout(500)
        last = page.evaluate("window.__shareCalls")[-1]
        ck(str(last.get("filename", "")).endswith(".vcf"), "vcf 파일 이름", str(last.get("filename")))
        ck("text" not in last and "subject" not in last, "vcf 도 글·제목 없이 파일만")

        ck(not errors, "콘솔·페이지 오류 없음", "; ".join(errors[:2]))
        browser.close()

    httpd.shutdown()
    print("\n".join(notes))
    if fails:
        print("\n" + "\n".join(fails))
    print(f"\n{len(notes)} checks passed, {len(fails)} failed")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
