#!/usr/bin/env python3
"""어르신 연락처 안전금고 앱(www/index.html) 동작 점검 + 스토어 스크린샷.

정적 서버를 띄운 뒤 Chromium(Playwright)으로 앱 화면을 실제로 열어
  · 4개 큰 버튼이 모두 보이는지
  · 저장하기 → '새로 생긴 연락처' 확인 → 금고에 쌓이는지
  · 폰에서 지워진 연락처를 찾아 되살리는지 (중복 없이)
  · 백업 파일(.txt/.vcf) 만들기, 파일에서 불러오기가 되는지
  · 앱 비밀번호(4자리) 켜기 → 잠금 화면 → 맞는/틀린 비밀번호 처리
  · 콘솔·페이지 오류가 없는지
를 확인하고 결과를 JSON 으로 남긴다.

    python3 tests/qa_app.py             # 점검 + 스크린샷
    python3 tests/qa_app.py --no-shots  # 점검만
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
SHOTS = ROOT / "store" / "screenshots"
FIXTURES = ROOT / "tests" / "fixtures"
PORT = 8773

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


def tap_digits(page, pad, digits):
    for d in str(digits):
        page.click(f"#{pad} button:has-text('{d}')", strict=False)
        page.wait_for_timeout(60)


def main() -> int:
    shots = "--no-shots" not in sys.argv
    httpd = quiet_server(WWW)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(
            viewport={"width": 405, "height": 720},
            device_scale_factor=3,
            accept_downloads=True,
            locale="ko-KR",
        )
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"console:{m.type}:{m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))

        page.goto(base + "/index.html")
        page.wait_for_timeout(500)

        # 1. 첫 화면
        ck(page.is_visible("#appRoot"), "앱 화면이 뜬다")
        for bid, label in [
            ("#btnSave", "내 연락처 금고에 저장하기"),
            ("#btnRestore", "지워진 연락처 다시 불러오기"),
            ("#btnShare", "금고 파일 카카오톡으로 보내기"),
            ("#btnImport", "금고 파일에서 불러오기"),
        ]:
            ck(page.is_visible(bid) and label in page.inner_text(bid), f"버튼 보임: {label}")
        ck(num_of(page, "#vaultCount") == 0, "처음엔 금고가 비어 있다", page.inner_text("#vaultCount"))
        ck(num_of(page, "#phoneCount") == 5, "폰 연락처 5명(미리보기)", page.inner_text("#phoneCount"))

        if shots:
            SHOTS.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(SHOTS / "01-main.png"))

        # 2. 저장하기 → 새 연락처 확인 모달
        page.click("#btnSave")
        page.wait_for_timeout(400)
        ck(page.is_visible("#confirmVeil"), "저장 시 확인 모달이 먼저 뜬다")
        ck("5명" in page.inner_text("#cfTitle"), "모달 제목에 새 연락처 수", page.inner_text("#cfTitle"))
        page.click("#cfOk")
        page.wait_for_timeout(400)
        ck(num_of(page, "#vaultCount") == 5, "금고에 5명 저장됨", page.inner_text("#vaultCount"))
        ck("저장" in page.inner_text("#lastSaved"), "저장 시각 표시", page.inner_text("#lastSaved"))

        # 3. 폰 주소록에서 2명 삭제 → 지워진 연락처 표시
        page.click("#demoDelete2")
        page.wait_for_timeout(300)
        ck(num_of(page, "#phoneCount") == 3, "폰 연락처 3명으로 줄어듦", page.inner_text("#phoneCount"))
        ck(page.is_visible("#missingBanner"), "지워짐 안내 배너가 뜬다")
        ck("2명" in page.inner_text("#missingText"), "지워진 인원 표시", page.inner_text("#missingText"))
        if shots:
            page.wait_for_timeout(2700)   # 토스트가 사라진 뒤
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=str(SHOTS / "02-missing.png"))

        # 4. 되살리기
        page.click("#btnRestore")
        page.wait_for_timeout(400)
        ck(page.is_visible("#confirmVeil"), "되살리기 확인 모달")
        ck("2명" in page.inner_text("#cfTitle"), "모달 제목에 지워진 수", page.inner_text("#cfTitle"))
        page.click("#cfOk")
        page.wait_for_timeout(500)
        ck(num_of(page, "#phoneCount") == 5, "폰 연락처가 5명으로 복구됨", page.inner_text("#phoneCount"))
        ck(not page.is_visible("#missingBanner"), "지워짐 배너가 사라짐")

        # 5. 백업 파일 보내기 (.txt)
        page.click("#btnShare")
        page.wait_for_timeout(300)
        ck(page.is_visible("#shareVeil"), "보내기 형식 시트가 뜬다")
        with page.expect_download() as dl:
            page.click("#shareTxt")
        download = dl.value
        ck(download.suggested_filename.endswith(".txt"), "txt 파일 이름", download.suggested_filename)
        txt_path = ROOT / "tests" / "out_backup.txt"
        download.save_as(str(txt_path))
        body = txt_path.read_text(encoding="utf-8")
        ck("큰아들 민수 | 010-2345-6789" in body, "백업 내용에 연락처가 들어 있다")
        ck(body.startswith("#"), "첫 줄이 # 설명으로 시작한다")

        # .vcf 도 만들어지는지
        page.click("#btnShare")
        page.wait_for_timeout(250)
        with page.expect_download() as dl2:
            page.click("#shareVcf")
        vcf = dl2.value
        ck(vcf.suggested_filename.endswith(".vcf"), "vcf 파일 이름", vcf.suggested_filename)
        vcf_path = ROOT / "tests" / "out_backup.vcf"
        vcf.save_as(str(vcf_path))
        vbody = vcf_path.read_text(encoding="utf-8")
        ck("BEGIN:VCARD" in vbody and "TEL;TYPE=CELL:010-2345-6789" in vbody, "vCard 형식")

        # 6. 파일에서 불러오기 (2명 새로 + 1명 중복)
        page.set_input_files("#filePick", str(FIXTURES / "backup_sample.txt"))
        page.wait_for_timeout(600)
        ck(page.is_visible("#confirmVeil"), "불러오기 확인 모달")
        ck("2명" in page.inner_text("#cfTitle"), "새로 넣을 인원만 센다(중복 제외)", page.inner_text("#cfTitle"))
        page.click("#cfOk")
        page.wait_for_timeout(600)
        ck(num_of(page, "#vaultCount") == 7, "금고 7명으로 늘어남", page.inner_text("#vaultCount"))

        # 7. 잘못된 파일
        bad = ROOT / "tests" / "out_bad.txt"
        bad.write_text("연락처가 없는 파일입니다\n", encoding="utf-8")
        page.set_input_files("#filePick", str(bad))
        page.wait_for_timeout(400)
        ck("찾지 못했" in page.inner_text("#toast"), "연락처 없는 파일 안내", page.inner_text("#toast"))

        # 8. 비밀번호 켜기
        page.click("#btnSettings")
        page.wait_for_timeout(300)
        ck(page.is_visible("#setVeil"), "설정 시트가 열린다")
        if shots:
            page.screenshot(path=str(SHOTS / "03-settings.png"))
        page.click("#pinSwitch")
        page.wait_for_timeout(300)
        ck(page.is_visible("#pinVeil"), "비밀번호 정하기 화면")
        tap_digits(page, "pinPad", "1234")
        page.wait_for_timeout(200)
        ck("한 번 더" in page.inner_text("#pinDesc"), "한 번 더 확인 요청", page.inner_text("#pinDesc"))
        tap_digits(page, "pinPad", "1234")
        page.wait_for_timeout(400)
        ck("켜져 있어요" in page.inner_text("#pinStateText"), "비밀번호 켜짐 표시", page.inner_text("#pinStateText"))
        page.click("#setClose")

        # 9. 새로 열면 잠금 화면 → 틀린 번호 → 맞는 번호
        page.reload()
        page.wait_for_timeout(600)
        ck(page.is_visible("#lockScreen"), "앱을 다시 열면 잠금 화면")
        ck(not page.is_visible("#appRoot"), "잠금 상태에서는 금고 화면이 가려진다")
        if shots:
            page.screenshot(path=str(SHOTS / "04-lock.png"))
        tap_digits(page, "lockPad", "9999")
        page.wait_for_timeout(500)
        ck("맞지 않아요" in page.inner_text("#lockError"), "틀린 비밀번호 안내", page.inner_text("#lockError"))
        ck(page.is_visible("#lockScreen"), "틀리면 잠금 유지")
        tap_digits(page, "lockPad", "1234")
        page.wait_for_timeout(700)
        ck(page.is_visible("#appRoot"), "맞는 비밀번호로 열린다")
        ck(not page.is_visible("#lockScreen"), "잠금 화면이 사라진다")
        ck(num_of(page, "#vaultCount") == 7, "금고 자료가 그대로 남아 있다", page.inner_text("#vaultCount"))

        # 10. 비밀번호 켠 상태의 백업은 잠긴 파일
        page.click("#btnShare")
        page.wait_for_timeout(250)
        with page.expect_download() as dl3:
            page.click("#shareTxt")
        enc = dl3.value
        enc_path = ROOT / "tests" / "out_backup_locked.txt"
        enc.save_as(str(enc_path))
        enc_body = enc_path.read_text(encoding="utf-8")
        ck(enc_body.startswith("AJCV1:"), "비밀번호를 켜면 백업 파일이 잠긴다", enc_body[:12])
        ck("010-2345-6789" not in enc_body, "잠긴 파일에 번호가 그대로 보이지 않는다")
        ck("잠금" in enc.suggested_filename, "잠금 파일 이름", enc.suggested_filename)

        # 11. 비밀번호 끄기
        page.click("#btnSettings")
        page.wait_for_timeout(250)
        page.click("#pinSwitch")
        page.wait_for_timeout(250)
        tap_digits(page, "pinPad", "1234")
        page.wait_for_timeout(400)
        ck("꺼져 있어요" in page.inner_text("#pinStateText"), "비밀번호 꺼짐", page.inner_text("#pinStateText"))
        page.click("#setClose")

        # 12. 가로 넘침 없음
        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        ck(overflow <= 1, "가로 넘침 없음", f"{overflow}px")

        ck(not errors, "콘솔·페이지 오류 없음", "; ".join(errors[:4]))
        browser.close()

    httpd.shutdown()
    report = {"ok": not fails, "notes": notes, "fails": fails}
    (ROOT / "tests" / "qa_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for line in notes:
        print(line)
    for line in fails:
        print(line)
    print(f"\n{len(notes)} checks passed, {len(fails)} failed")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
