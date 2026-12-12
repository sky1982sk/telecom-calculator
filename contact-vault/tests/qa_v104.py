#!/usr/bin/env python3
"""1.0.4 수정 확인 — .vcf 첫 카드에 전화번호 없는 더미 카드가 다시 생기지 않는지 본다.

증상: 카카오톡으로 받은 .vcf 를 삼성 연락처 앱으로 열면 '어르신 연락처 안전금고 백업'
      (번호 없음) 카드 하나만 읽혀 연락처 추가 화면이 비어 보였다.
원인: buildVcf() 가 맨 앞에 FN 만 있는 더미 VCARD 를 넣고 시작했다.
이제는 실제 연락처 카드만, 금고 인원수와 같은 수만큼 나와야 한다.

1) 앱 모드(가짜 네이티브): shareBackup 으로 넘어간 .vcf 내용을 그대로 검사
2) 미리보기 모드: 실제로 내려받은 .vcf 파일을 검사

    python3 tests/qa_v104.py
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
PORT = 8778
DUMMY = "어르신 연락처 안전금고 백업"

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


def cards(vcf_text: str):
    """VCARD 블록을 dict 로 나눈다 (BEGIN/END 사이 줄들)"""
    out = []
    cur = None
    for raw in vcf_text.replace("\r\n", "\n").split("\n"):
        s = raw.strip()
        if s.upper().startswith("BEGIN:VCARD"):
            cur = []
            continue
        if s.upper().startswith("END:VCARD"):
            if cur is not None:
                out.append(cur)
            cur = None
            continue
        if cur is not None:
            cur.append(raw)
    return out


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
    readContacts: function () { return Promise.resolve({ contacts: rows }); },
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
  window.ContactVaultBridge = { available: true, version: '1.0.5' };
})();
"""


def app_mode(browser, base, errors):
    ctx = browser.new_context(viewport={"width": 405, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    page.route("**/bridge.js", lambda route: route.fulfill(
        status=200, content_type="application/javascript", body=STUB))
    page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))

    page.goto(base + "/index.html")
    page.wait_for_timeout(700)

    page.click("#btnSave")
    page.wait_for_timeout(400)
    page.click("#cfOk")
    page.wait_for_timeout(500)
    vault = num_of(page, "#vaultCount")
    ck(vault == 4, "금고 4명 저장", str(vault))

    page.click("#btnShare")
    page.wait_for_timeout(300)

    # 0. 보내기 시트가 .html 을 권장으로 가장 크게 보여 준다(카톡은 .txt 를 장문 텍스트로 받는다)
    ck(page.is_visible("#shareVeil"), "보내기 시트가 뜬다")
    html_btn = page.inner_text("#shareHtml")
    txt_btn = page.inner_text("#shareTxt")
    vcf_btn = page.inner_text("#shareVcf")
    ck("권장" in html_btn, "html 버튼에 '권장' 표시", html_btn.splitlines()[0])
    ck("권장" not in vcf_btn and "권장" not in txt_btn, "vcf·txt 버튼에는 '권장' 없음")
    ck("연락처 카드" in vcf_btn and "저장이 안 돼요" in vcf_btn, ".vcf 의 카톡 한계 안내", vcf_btn.replace("\n", " "))
    ck("카카오톡" in page.inner_text("#shareDesc") and ".html" in page.inner_text("#shareDesc"),
       "시트 설명이 .html 을 먼저 권한다", page.inner_text("#shareDesc").replace("\n", " "))
    sz_html = page.evaluate("document.getElementById('shareHtml').getBoundingClientRect().height")
    sz_vcf = page.evaluate("document.getElementById('shareVcf').getBoundingClientRect().height")
    sz_txt = page.evaluate("document.getElementById('shareTxt').getBoundingClientRect().height")
    ck(sz_html > sz_vcf and sz_html > sz_txt, "html 버튼이 더 크다",
       f"{sz_html:.0f}px vs vcf {sz_vcf:.0f}px / txt {sz_txt:.0f}px")

    page.click("#shareVcf")
    page.wait_for_timeout(600)

    calls = page.evaluate("window.__shareCalls")
    last = calls[-1] if calls else {}
    vcf = last.get("content", "") or ""
    ck(str(last.get("filename", "")).endswith(".vcf"), "vcf 파일 이름", str(last.get("filename")))
    ck(last.get("mimeType") == "text/x-vcard", "vcf MIME 형식", str(last.get("mimeType")))

    # 1. 더미 카드가 없다
    ck(DUMMY not in vcf, "더미 카드('어르신 연락처 안전금고 백업')가 없다")
    # 2. 파일 첫 줄부터 실제 카드
    ck(vcf.startswith("BEGIN:VCARD"), "첫 줄이 BEGIN:VCARD(앞에 빈 줄·설명 없음)", vcf[:24])
    # 3. 카드 수 = 금고 인원수, END 수도 같다
    cs = cards(vcf)
    ck(len(cs) == vault, "카드 수 = 금고 인원수", f"{len(cs)} vs {vault}")
    ck(vcf.count("BEGIN:VCARD") == vcf.count("END:VCARD") == vault,
       "BEGIN/END:VCARD 수가 같다", f"{vcf.count('BEGIN:VCARD')}/{vcf.count('END:VCARD')}")
    # 4. 모든 카드에 이름과 전화번호가 있다
    bad = []
    for i, c in enumerate(cs):
        fn = [l for l in c if l.upper().startswith("FN:")]
        tel = [l for l in c if l.upper().startswith("TEL")]
        num = tel[0].split(":", 1)[1].strip() if tel else ""
        digits = "".join(ch for ch in num if ch.isdigit())
        if not fn or not tel or len(digits) < 4:
            bad.append(i)
    ck(not bad, "전화번호 없는 카드가 하나도 없다", json.dumps(bad))
    # 5. 실제 값이 그대로 들어 있다
    ck("TEL;TYPE=CELL:010-2345-6789" in vcf and "TEL;TYPE=CELL:010-8214-0004" in vcf,
       "실제 번호가 그대로 들어 있다")
    ck("FN:큰아들 민수" in vcf and "FN:작은딸 지영" in vcf, "실제 이름이 그대로 들어 있다")
    # 6. 카드마다 VERSION:3.0
    ck(all(any(l.strip().upper() == "VERSION:3.0" for l in c) for c in cs), "카드마다 VERSION:3.0")

    # 7. txt 백업도 그대로
    page.click("#btnShare")
    page.wait_for_timeout(300)
    page.click("#shareTxt")
    page.wait_for_timeout(600)
    last = page.evaluate("window.__shareCalls")[-1]
    txt = last.get("content", "")
    ck(str(last.get("filename", "")).endswith(".txt"), "txt 파일 이름", str(last.get("filename")))
    ck("큰아들 민수 | 010-2345-6789" in txt, "txt 백업 내용")
    ck(DUMMY in txt.splitlines()[0], "txt 첫 줄은 # 설명(그대로 유지)", txt.splitlines()[0])

    # 8. 설정 화면에 버전이 1.0.5 로 보인다
    page.click("#btnSettings")
    page.wait_for_timeout(300)
    ck("1.0.5" in page.inner_text("#appInfo"), "설정 화면에 버전 1.0.5 표시", page.inner_text("#appInfo"))
    page.click("#setClose")
    page.wait_for_timeout(200)

    ctx.close()


def preview_mode(browser, base, errors):
    """미리보기(체험) 모드에서 실제 내려받은 .vcf 파일을 검사한다."""
    ctx = browser.new_context(viewport={"width": 405, "height": 720},
                              accept_downloads=True, locale="ko-KR")
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))

    page.goto(base + "/index.html")
    page.wait_for_timeout(600)
    ck(page.is_visible("#demoBox"), "미리보기 체험 상자가 뜬다")

    page.click("#btnSave")
    page.wait_for_timeout(400)
    page.click("#cfOk")
    page.wait_for_timeout(500)
    vault = num_of(page, "#vaultCount")
    ck(vault == 5, "미리보기 금고 5명", str(vault))

    page.click("#btnShare")
    page.wait_for_timeout(300)
    with page.expect_download() as dl:
        page.click("#shareVcf")
    d = dl.value
    path = ROOT / "tests" / "out_backup.vcf"
    d.save_as(str(path))
    vcf = path.read_text(encoding="utf-8")
    ck(DUMMY not in vcf, "내려받은 .vcf 에 더미 카드가 없다")
    ck(vcf.startswith("BEGIN:VCARD"), "내려받은 .vcf 첫 줄이 BEGIN:VCARD", vcf[:24])
    cs = cards(vcf)
    ck(len(cs) == vault, "내려받은 .vcf 카드 수 = 금고 인원수", f"{len(cs)} vs {vault}")
    ck(all("TEL" in "".join(c) for c in cs), "내려받은 .vcf 모든 카드에 전화번호")
    ctx.close()


def main() -> int:
    httpd = quiet_server(WWW)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        app_mode(browser, base, errors)
        preview_mode(browser, base, errors)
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
