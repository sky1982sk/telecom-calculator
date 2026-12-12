#!/usr/bin/env python3
"""1.0.5 확인 — 카톡용 .html 백업 파일(내보내기·불러오기, 평문·암호화 모두).

증상: 카카오톡은 .txt(text/plain) 파일을 '장문 텍스트(전체보기)'로 바꿔 받아서
      저장 버튼이 없어 어르신이 파일로 저장할 수 없었다.
수정: .html(text/html) 백업을 기본(권장)으로 보낸다. 카톡은 정상 '파일' 말풍선으로 받고,
      파일을 그냥 눌러도 브라우저에서 읽기 쉬운 한글 표가 보이며,
      앱은 <script id="contact-vault-data">(또는 -encrypted) 블록을 읽어 복원한다.

  1) 앱 모드(가짜 네이티브): 보내기 시트 구성 + .html 내용 검사 + 브라우저로 열어 표 확인
  2) .html 왕복(평문): 내보낸 파일을 새 화면에서 불러오기 → 금고 복원
  3) .html 왕복(비밀번호): 암호화 파일은 이름·번호가 안 보이고, 맞는 비밀번호로만 복원
  4) 기존 .txt/.vcf 는 그대로 동작(회귀)

    python3 tests/qa_v105.py
"""
from __future__ import annotations

import functools
import http.server
import json
import re
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WWW = ROOT / "www"
PORT = 8781
TPORT = 8782

fails: list[str] = []
notes: list[str] = []


def ck(cond, label, got=""):
    if cond:
        notes.append(f"OK   {label}" + (f"  ({got})" if got else ""))
    else:
        fails.append(f"FAIL {label} :: {got}")


def quiet_server(directory: Path, port: int):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))

    class Server(socketserver.TCPServer):
        allow_reuse_address = True

    httpd = Server(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def num_of(page, sel):
    txt = page.inner_text(sel)
    digits = "".join(ch for ch in txt if ch.isdigit())
    return int(digits) if digits else -1


def tap_digits(page, pad_id, digits):
    for d in digits:
        page.click(f"#{pad_id} button:has-text('{d}')", strict=False)
        page.wait_for_timeout(90)


def script_block(html: str, block_id: str):
    """<script ... id="..."> 안의 JSON 문자열을 꺼낸다(없으면 None)."""
    m = re.search(
        r'<script[^>]*\bid\s*=\s*["\']' + re.escape(block_id) + r'["\'][^>]*>([\s\S]*?)</script>',
        html, re.I)
    return m.group(1).strip() if m else None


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


def new_page(browser, base, errors, stub=True):
    ctx = browser.new_context(viewport={"width": 405, "height": 720}, locale="ko-KR",
                              accept_downloads=True)
    page = ctx.new_page()
    if stub:
        page.route("**/bridge.js", lambda route: route.fulfill(
            status=200, content_type="application/javascript", body=STUB))
    page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
    page.goto(base + "/index.html")
    page.wait_for_timeout(700)
    return ctx, page


def save_vault(page):
    page.click("#btnSave")
    page.wait_for_timeout(400)
    page.click("#cfOk")
    page.wait_for_timeout(500)
    return num_of(page, "#vaultCount")


def app_mode(browser, base, errors):
    ctx, page = new_page(browser, base, errors)
    vault = save_vault(page)
    ck(vault == 4, "금고 4명 저장", str(vault))

    # 불러오기 파일 선택기가 .html 을 받는다
    accept = page.get_attribute("#filePick", "accept") or ""
    ck(".html" in accept and ".htm" in accept and "text/html" in accept,
       "파일 선택기가 .html/.htm/text/html 을 받는다", accept)

    page.click("#btnShare")
    page.wait_for_timeout(300)
    ck(page.is_visible("#shareVeil"), "보내기 시트가 뜬다")
    html_btn = page.inner_text("#shareHtml")
    vcf_btn = page.inner_text("#shareVcf")
    txt_btn = page.inner_text("#shareTxt")
    desc = page.inner_text("#shareDesc").replace("\n", " ")

    ck(".html" in html_btn, "html 버튼 이름에 .html", html_btn.splitlines()[0])
    ck("권장" in html_btn, "html 버튼에 '권장' 표시", html_btn.splitlines()[0])
    ck("카카오톡" in html_btn and "파일" in html_btn, "html 버튼이 카톡 파일 수신을 안내",
       html_btn.replace("\n", " "))
    ck("권장" not in vcf_btn, "vcf 버튼에는 '권장' 없음")
    ck("권장" not in txt_btn, "txt 버튼에는 '권장' 없음")
    ck("연락처 카드" in vcf_btn and "저장이 안 돼요" in vcf_btn, ".vcf 의 카톡 한계 안내",
       vcf_btn.replace("\n", " "))
    ck("장문" in txt_btn and "저장되지 않" in txt_btn, ".txt 의 카톡 한계 안내",
       txt_btn.replace("\n", " "))
    ck(".html" in desc, "시트 설명이 .html 을 먼저 권한다", desc)

    sz_html = page.evaluate("document.getElementById('shareHtml').getBoundingClientRect().height")
    sz_vcf = page.evaluate("document.getElementById('shareVcf').getBoundingClientRect().height")
    sz_txt = page.evaluate("document.getElementById('shareTxt').getBoundingClientRect().height")
    ck(sz_html > sz_vcf and sz_html > sz_txt, ".html 버튼이 가장 크다",
       f"{sz_html:.0f}px vs vcf {sz_vcf:.0f}px / txt {sz_txt:.0f}px")

    # ── 평문 .html 내보내기 ──────────────────────────────
    page.click("#shareHtml")
    page.wait_for_timeout(700)
    calls = page.evaluate("window.__shareCalls")
    last = calls[-1] if calls else {}
    html = last.get("content", "") or ""
    fname = str(last.get("filename", ""))
    ck(fname.endswith(".html") and fname.startswith("어르신_연락처_안전금고_"),
       "html 파일 이름", fname)
    ck(last.get("mimeType") == "text/html", "html MIME 형식(text/html)", str(last.get("mimeType")))
    ck(html.startswith("<!DOCTYPE html>"), "html 첫 줄이 <!DOCTYPE html>", html[:24])
    ck('<meta charset="utf-8">' in html, "UTF-8 메타 태그")
    ck("어르신 연락처 안전금고 백업" in html, "사람이 읽는 제목")
    ck("보관 4명" in html, "표 위에 보관 인원 표시")
    ck("AJCV1:" not in html, "평문 파일에는 암호화 문자열이 없다")

    block = script_block(html, "contact-vault-data")
    ck(block is not None, "contact-vault-data JSON 블록이 있다")
    payload = json.loads(block) if block else {}
    ck(payload.get("app") == "contact-vault" and payload.get("version") == 1,
       "JSON 블록에 app/version 표시", str(payload.get("app")))
    contacts = payload.get("contacts") or []
    nums = {c.get("number") for c in contacts}
    names = {c.get("name") for c in contacts}
    ck(len(contacts) == 4, "JSON 연락처 4명", str(len(contacts)))
    ck("010-2345-6789" in nums and "010-8214-0004" in nums and "053-621-1234" in nums,
       "JSON 에 실제 번호가 그대로", str(sorted(nums)))
    ck("큰아들 민수" in names and "작은딸 지영" in names and "AJ통신 사장님" in names,
       "JSON 에 실제 이름이 그대로", str(sorted(names)))
    ck(all(c.get("number") for c in contacts), "번호 없는 항목이 없다")
    # 표 행도 4개
    ck(html.count("<tr><td class=\"no\">") == 4, "표 행 수 = 연락처 수")

    out_html = ROOT / "tests" / "out_backup.html"
    out_html.write_text(html, encoding="utf-8")

    # ── 사람이 카톡에서 그냥 열었을 때(브라우저) 보이는 화면 ──
    bctx, bpage = new_page(browser, base, errors, stub=False)
    bpage.goto(f"http://127.0.0.1:{TPORT}/out_backup.html")
    bpage.wait_for_timeout(400)
    shown = bpage.inner_text("body")
    ck("어르신 연락처 안전금고 백업" in shown, "브라우저로 열면 제목이 보인다")
    ck("보관 4명" in shown, "브라우저로 열면 '보관 4명'", shown.splitlines()[1] if len(shown.splitlines()) > 1 else shown)
    ck("010-2345-6789" in shown and "큰아들 민수" in shown, "브라우저로 열면 이름·번호가 표로 보인다")
    ck("이름" in shown and "전화번호" in shown, "표 머리글(이름·전화번호)")
    rows = bpage.evaluate("document.querySelectorAll('table tbody tr').length")
    ck(rows == 4, "브라우저 표 행 4개", str(rows))
    bpage.screenshot(path=str(ROOT / "tests" / "out_backup_html_view.png"), full_page=True)
    bctx.close()

    # ── 평문 .html 불러오기(새 화면 = 빈 금고) ─────────────
    ctx2, page2 = new_page(browser, base, errors)
    page2.set_input_files("#filePick", str(out_html))
    page2.wait_for_timeout(800)
    ck(page2.is_visible("#confirmVeil"), "html 불러오기 확인 모달")
    ck("4명" in page2.inner_text("#cfTitle"), "html 에서 4명을 찾았다", page2.inner_text("#cfTitle"))
    page2.click("#cfOk")
    page2.wait_for_timeout(700)
    ck(num_of(page2, "#vaultCount") == 4, "html 로 금고 4명 복원", page2.inner_text("#vaultCount"))
    listed = page2.inner_text("#contactList")
    ck("큰아들 민수" in listed and "010-2345-6789" in listed, "복원된 연락처가 목록에 보인다")
    ctx2.close()

    # ── 비밀번호 켜고 .html 내보내기 ─────────────────────
    page.click("#btnSettings")
    page.wait_for_timeout(300)
    page.click("#pinSwitch")
    page.wait_for_timeout(300)
    tap_digits(page, "pinPad", "1234")
    page.wait_for_timeout(200)
    tap_digits(page, "pinPad", "1234")
    page.wait_for_timeout(500)
    page.click("#setClose")
    page.wait_for_timeout(200)

    page.click("#btnShare")
    page.wait_for_timeout(300)
    page.click("#shareHtml")
    page.wait_for_timeout(900)
    last = page.evaluate("window.__shareCalls")[-1]
    lhtml = last.get("content", "") or ""
    lfname = str(last.get("filename", ""))
    ck(lfname.endswith(".html") and "잠금" in lfname, "잠금 html 파일 이름", lfname)
    ck(last.get("mimeType") == "text/html", "잠금 html 도 text/html", str(last.get("mimeType")))
    ck(lhtml.startswith("<!DOCTYPE html>"), "잠금 html 첫 줄이 <!DOCTYPE html>", lhtml[:24])
    ck("잠긴 연락처 백업 파일입니다" in lhtml, "잠금 안내 문구가 화면에 보인다")
    ck('id="contact-vault-encrypted"' in lhtml, "contact-vault-encrypted 블록이 있다")
    ck('id="contact-vault-data"' not in lhtml, "잠금 파일에는 평문 JSON 블록이 없다")
    ck("010-2345-6789" not in lhtml and "큰아들 민수" not in lhtml,
       "잠금 파일에 번호·이름이 그대로 보이지 않는다")
    enc_block = script_block(lhtml, "contact-vault-encrypted")
    enc_obj = json.loads(enc_block) if enc_block else {}
    ck(str(enc_obj.get("encrypted", "")).startswith("AJCV1:"), "encrypted 값이 AJCV1 형식",
       str(enc_obj.get("encrypted", ""))[:12])

    out_locked = ROOT / "tests" / "out_backup_locked.html"
    out_locked.write_text(lhtml, encoding="utf-8")

    # ── 잠금 html 불러오기: 틀린 번호 → 맞는 번호 ──────────
    ctx3, page3 = new_page(browser, base, errors)
    page3.set_input_files("#filePick", str(out_locked))
    page3.wait_for_timeout(500)
    ck(page3.is_visible("#pinVeil"), "잠금 html 은 비밀번호를 묻는다")
    tap_digits(page3, "pinPad", "9999")
    page3.wait_for_timeout(700)
    ck("맞지 않아요" in page3.inner_text("#toast"), "틀린 비밀번호 안내", page3.inner_text("#toast"))
    ck(num_of(page3, "#vaultCount") == 0, "틀린 비밀번호로는 복원되지 않는다", page3.inner_text("#vaultCount"))
    page3.wait_for_timeout(2800)
    page3.set_input_files("#filePick", str(out_locked))
    page3.wait_for_timeout(500)
    tap_digits(page3, "pinPad", "1234")
    page3.wait_for_timeout(900)
    ck(page3.is_visible("#confirmVeil"), "맞는 비밀번호 뒤 확인 모달")
    ck("4명" in page3.inner_text("#cfTitle"), "잠금 html 에서 4명", page3.inner_text("#cfTitle"))
    page3.click("#cfOk")
    page3.wait_for_timeout(700)
    ck(num_of(page3, "#vaultCount") == 4, "잠금 html 복원 4명", page3.inner_text("#vaultCount"))
    ctx3.close()

    # ── 기존 .txt / .vcf 회귀 ─────────────────────────────
    page.click("#btnShare")
    page.wait_for_timeout(250)
    page.click("#shareTxt")
    page.wait_for_timeout(700)
    last = page.evaluate("window.__shareCalls")[-1]
    ck(str(last.get("filename", "")).endswith(".txt"), "txt 파일 이름 유지", str(last.get("filename")))
    ck(str(last.get("content", "")).startswith("AJCV1:"), "비밀번호 켜면 txt 는 잠긴 txt(기존 동작)",
       str(last.get("content", ""))[:12])

    page.click("#btnSettings")
    page.wait_for_timeout(250)
    page.click("#pinSwitch")
    page.wait_for_timeout(250)
    tap_digits(page, "pinPad", "1234")
    page.wait_for_timeout(500)
    page.click("#setClose")
    page.wait_for_timeout(200)

    page.click("#btnShare")
    page.wait_for_timeout(250)
    page.click("#shareTxt")
    page.wait_for_timeout(700)
    last = page.evaluate("window.__shareCalls")[-1]
    txt = str(last.get("content", ""))
    ck(str(last.get("filename", "")).endswith(".txt") and "잠금" not in str(last.get("filename")),
       "평문 txt 파일 이름", str(last.get("filename")))
    ck(txt.splitlines()[0].startswith("#"), "txt 첫 줄은 # 설명(그대로)", txt.splitlines()[0])
    ck("큰아들 민수 | 010-2345-6789" in txt, "txt 내용 그대로")

    page.click("#btnShare")
    page.wait_for_timeout(250)
    page.click("#shareVcf")
    page.wait_for_timeout(700)
    last = page.evaluate("window.__shareCalls")[-1]
    vcf = str(last.get("content", ""))
    ck(str(last.get("filename", "")).endswith(".vcf") and last.get("mimeType") == "text/x-vcard",
       "vcf 파일 이름·형식 그대로", str(last.get("filename")))
    ck("BEGIN:VCARD" in vcf and "TEL;TYPE=CELL:010-2345-6789" in vcf, "vcf 내용 그대로")

    # 기존 .txt 불러오기 회귀
    ctx4, page4 = new_page(browser, base, errors)
    page4.set_input_files("#filePick", str(ROOT / "tests" / "fixtures" / "backup_sample.txt"))
    page4.wait_for_timeout(700)
    ck(page4.is_visible("#confirmVeil"), "기존 .txt 불러오기 확인 모달")
    page4.click("#cfOk")
    page4.wait_for_timeout(600)
    ck(num_of(page4, "#vaultCount") >= 2, "기존 .txt 불러오기 유지", page4.inner_text("#vaultCount"))

    # 앱에서 만든 파일이 아닌 .html
    bogus = ROOT / "tests" / "out_bad.html"
    bogus.write_text("<!DOCTYPE html><html><body><p>그냥 웹 페이지</p></body></html>", encoding="utf-8")
    page4.set_input_files("#filePick", str(bogus))
    page4.wait_for_timeout(500)
    ck("백업 파일이 아니" in page4.inner_text("#toast") or "찾지 못했" in page4.inner_text("#toast"),
       "백업이 아닌 .html 안내", page4.inner_text("#toast"))
    ctx4.close()

    # ── 버전 표시 ────────────────────────────────────────
    page.click("#btnSettings")
    page.wait_for_timeout(300)
    ck("1.0.5" in page.inner_text("#appInfo"), "설정 화면에 버전 1.0.5 표시", page.inner_text("#appInfo"))
    page.click("#setClose")

    ctx.close()


def preview_mode(browser, base, errors):
    """미리보기(체험) 모드에서도 .html 파일이 내려받아진다."""
    ctx, page = new_page(browser, base, errors, stub=False)
    ck(page.is_visible("#demoBox"), "미리보기 체험 상자가 뜬다")
    vault = save_vault(page)
    ck(vault == 5, "미리보기 금고 5명", str(vault))

    page.click("#btnShare")
    page.wait_for_timeout(300)
    with page.expect_download() as dl:
        page.click("#shareHtml")
    d = dl.value
    ck(d.suggested_filename.endswith(".html"), "내려받은 html 파일 이름", d.suggested_filename)
    path = ROOT / "tests" / "out_backup_preview.html"
    d.save_as(str(path))
    body = path.read_text(encoding="utf-8")
    ck(body.startswith("<!DOCTYPE html>"), "내려받은 html 내용", body[:24])
    ck("보관 5명" in body, "내려받은 html 에 5명")
    ck(script_block(body, "contact-vault-data") is not None, "내려받은 html 에 JSON 블록")
    ctx.close()


def main() -> int:
    httpd = quiet_server(WWW, PORT)
    thttpd = quiet_server(ROOT / "tests", TPORT)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        app_mode(browser, base, errors)
        preview_mode(browser, base, errors)
        ck(not errors, "콘솔·페이지 오류 없음", "; ".join(errors[:2]))
        browser.close()

    httpd.shutdown()
    thttpd.shutdown()
    print("\n".join(notes))
    if fails:
        print("\n" + "\n".join(fails))
    print(f"\n{len(notes)} checks passed, {len(fails)} failed")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
