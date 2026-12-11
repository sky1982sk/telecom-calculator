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

        # 12. 주간 안전 점검: 깨끗한 상태에서 다시 시작
        page.evaluate("() => { try { localStorage.clear(); } catch (e) {} }")
        page.reload()
        page.wait_for_timeout(800)
        ck(num_of(page, "#vaultCount") == 0, "초기화 후 금고가 비어 있다", page.inner_text("#vaultCount"))
        page.click("#btnSave")
        page.wait_for_timeout(400)
        page.click("#cfOk")
        page.wait_for_timeout(500)
        ck(num_of(page, "#vaultCount") == 5, "다시 5명 저장", page.inner_text("#vaultCount"))
        ck(num_of(page, "#phoneCount") == 5, "폰 연락처 5명", page.inner_text("#phoneCount"))

        ck(page.is_visible("#btnCheck"), "점검하기 버튼이 보인다")
        ck("이번 주 안전 점검" in page.inner_text(".check-card"), "점검 카드 제목")
        ck("아직 점검한 적이 없어요" in page.inner_text("#checkWhen"), "첫 점검 전 안내", page.inner_text("#checkWhen"))

        page.click("#btnCheck")
        page.wait_for_timeout(500)
        ck(page.is_visible("#checkScan"), "점검하는 동안 점검 중 화면")
        ck(not page.is_visible("#checkResult"), "2초 체크 연출 전에는 결과를 보여주지 않는다")
        page.wait_for_selector("#checkResult", state="visible", timeout=8000)
        ck("안전해요" in page.inner_text("#verdictBig"), "금고=폰이면 안전해요", page.inner_text("#verdictBig"))
        ck("is-warn" not in (page.get_attribute("#verdict", "class") or ""), "안전하면 초록색")
        ck(num_of(page, "#tallySafe") == 5, "잘 있는 번호 5개", page.inner_text("#tallySafe"))
        ck(num_of(page, "#tallyMissing") == 0, "지워진 번호 0개", page.inner_text("#tallyMissing"))
        ck(num_of(page, "#tallyNew") == 0, "새로 저장된 번호 0개", page.inner_text("#tallyNew"))
        ck(not page.is_visible("#checkMissBox"), "지워진 번호가 없으면 복구 박스도 없다")
        if shots:
            page.screenshot(path=str(SHOTS / "05-check-safe.png"))
        page.click("#checkDone")
        page.wait_for_timeout(300)
        ck(not page.is_visible("#checkView"), "닫기로 점검 화면이 닫힌다")
        ck("지난 점검" in page.inner_text("#checkWhen"), "메인 카드에 점검 시각", page.inner_text("#checkWhen"))

        # 13. 폰에서 2명이 지워진 뒤 점검 → 빨간 경고
        page.click("#demoDelete2")
        page.wait_for_timeout(300)
        page.click("#btnCheck")
        page.wait_for_selector("#checkResult", state="visible", timeout=8000)
        ck("확인이 필요해요" in page.inner_text("#verdictBig"), "지워진 번호가 있으면 경고", page.inner_text("#verdictBig"))
        ck("is-warn" in (page.get_attribute("#verdict", "class") or ""), "경고는 빨간색")
        ck(num_of(page, "#tallyMissing") == 2, "지워진 번호 2개", page.inner_text("#tallyMissing"))
        ck(page.is_visible("#checkMissBox"), "지워진 번호 목록이 뜬다")
        ck(page.locator("#checkPickList .pick-row").count() == 2, "목록에 2줄")
        ck(page.locator("#checkPickList .pick-check:checked").count() == 2, "처음엔 모두 체크")
        ck("2명" in page.inner_text("#checkRestoreTitle"), "복구 버튼에 고른 인원", page.inner_text("#checkRestoreTitle"))
        if shots:
            page.screenshot(path=str(SHOTS / "06-check-warn.png"))
        page.click("#checkDone")

        # 14. 되살리기 모달에서 체크박스로 일부만 고르기
        page.click("#btnRestore")
        page.wait_for_timeout(400)
        ck(page.is_visible("#confirmVeil"), "되살리기 확인 모달")
        ck(page.locator("#cfList .pick-check").count() == 2, "모달에 연락처별 체크박스")
        ck(page.locator("#cfList .pick-check:checked").count() == 2, "기본은 전체 선택")
        ck(page.locator("#cfList .pick-del").count() == 2, "연락처마다 '내가 지운 번호예요' 버튼")
        ck("2명 되살리기" in page.inner_text("#cfOk"), "선택 인원이 버튼에 보인다", page.inner_text("#cfOk"))
        page.locator("#cfList .pick-check").first.uncheck()
        page.wait_for_timeout(150)
        ck("1명 되살리기" in page.inner_text("#cfOk"), "체크를 풀면 인원이 줄어든다", page.inner_text("#cfOk"))
        page.click("#cfOk")
        page.wait_for_timeout(700)
        ck(num_of(page, "#phoneCount") == 4, "체크한 1명만 폰에 되살아남", page.inner_text("#phoneCount"))
        ck(num_of(page, "#vaultCount") == 5, "금고는 그대로 5명", page.inner_text("#vaultCount"))

        # 15. 정말 일부러 지운 번호는 금고에서 빼기 → 다음 점검은 0건
        page.click("#btnCheck")
        page.wait_for_selector("#checkResult", state="visible", timeout=8000)
        ck(num_of(page, "#tallyMissing") == 1, "남은 지워진 번호 1개", page.inner_text("#tallyMissing"))
        page.locator("#checkPickList .pick-row").first.locator(".pick-del").click()
        page.wait_for_timeout(200)
        ck(page.locator("#checkPickList .pick-confirm").count() == 1, "빼기 전에 한 번 더 확인")
        page.locator("#checkPickList .pick-confirm .y").click()
        page.wait_for_timeout(600)
        ck(num_of(page, "#vaultCount") == 4, "금고에서 빠져 4명", page.inner_text("#vaultCount"))
        ck("안전해요" in page.inner_text("#verdictBig"), "빼고 나면 바로 안전해요", page.inner_text("#verdictBig"))
        ck(num_of(page, "#tallyMissing") == 0, "지워진 번호 0개로 바뀜", page.inner_text("#tallyMissing"))
        page.click("#checkDone")
        page.wait_for_timeout(250)

        page.click("#btnCheck")
        page.wait_for_selector("#checkResult", state="visible", timeout=8000)
        ck("안전해요" in page.inner_text("#verdictBig"), "다음 점검에도 안전해요")
        ck(num_of(page, "#tallyMissing") == 0, "다음 점검에서 지워진 번호 0개", page.inner_text("#tallyMissing"))
        ck(num_of(page, "#phoneCount") == 4, "뺀 번호는 다시 복구되지 않음", page.inner_text("#phoneCount"))
        ck(not page.is_visible("#missingBanner"), "메인에도 지워짐 경고가 없다")

        # 16. 안심 소식 문구
        page.click("#btnSendNews")
        page.wait_for_timeout(400)
        news = page.input_value("#newsText")
        ck("모두 안전해요" in news, "안심 소식 문구", news)
        ck("4개" in news, "안심 소식에 연락처 수", news)
        page.click("#checkDone")
        page.wait_for_timeout(250)

        # 17. 지워진 번호가 없을 때 되살리기 → 모달 없이 안내
        page.click("#btnRestore")
        page.wait_for_timeout(400)
        ck(not page.is_visible("#confirmVeil"), "지워진 번호가 없으면 모달을 열지 않음")
        ck("지워진 연락처가 없어요" in page.inner_text("#toast"), "없다고 알려 준다", page.inner_text("#toast"))

        # 18. 주간 알림 켜기/끄기
        page.click("#btnSettings")
        page.wait_for_timeout(300)
        ck(page.is_visible("#weeklySwitch"), "설정에 주간 알림 스위치")
        ck("on" in (page.get_attribute("#weeklySwitch", "class") or ""), "처음엔 켜져 있음")
        page.click("#weeklySwitch")
        page.wait_for_timeout(300)
        ck("on" not in (page.get_attribute("#weeklySwitch", "class") or ""), "끄면 꺼짐")
        ck("꺼져 있어요" in page.inner_text("#weeklyStateText"), "꺼짐 안내", page.inner_text("#weeklyStateText"))
        page.click("#weeklySwitch")
        page.wait_for_timeout(300)
        ck("on" in (page.get_attribute("#weeklySwitch", "class") or ""), "다시 켜짐")
        ck("일요일 오전 10시" in page.inner_text("#weeklyStateText"), "알림 시각 안내", page.inner_text("#weeklyStateText"))
        page.click("#setClose")
        page.wait_for_timeout(200)
        ck("일요일 오전 10시" in page.inner_text("#checkPill"), "메인 카드에 알림 시각")

        # 19. 가로 넘침 없음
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
