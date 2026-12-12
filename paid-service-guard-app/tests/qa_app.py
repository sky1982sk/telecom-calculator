#!/usr/bin/env python3
"""유료 부가서비스 경보 앱(www/index.html) 동작 점검 + 스토어 스크린샷.

정적 서버를 띄운 뒤 Chromium(Playwright)으로 앱 화면을 실제로 열어
  · 평상시 화면(감시 상태·알림 권한·키워드·설정·내역·추천 앱)이 그대로 보이는지
  · 알림 접근 권한이 꺼져 있을 때 안내와 '권한 켜기' 버튼이 뜨는지
  · 매장 시연 3종이 경보 화면을 띄우고, 기록이 내역에 '시험'으로 쌓이는지
  · '내가 직접 가입한 거 맞아요' → 정상 등록 목록에 담기고 다시 경보하지 않는지
  · 보호자 문자(번호 없음/있음)·복사하기가 안내대로 동작하는지
  · 안드로이드 뒤로 가기: 경보가 열려 있으면 닫기, 없으면 앱 종료 콜백
  · 설정(통신사·이름·전화번호·소리·진동·주 1회 점검)이 다시 열어도 남는지
  · 콘솔·페이지 오류, 가로 넘침이 없는지
를 확인하고 결과를 JSON 으로 남긴다. (미리보기 모드 = localStorage 가짜 브리지)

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
PORT = 8787

fails: list[str] = []
notes: list[str] = []


def ck(cond, label, got=""):
    if cond:
        notes.append(f"OK   {label}" + (f"  ({got})" if got else ""))
    else:
        fails.append(f"FAIL {label}" + (f"  ({got})" if got else ""))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WWW), **kwargs)

    def log_message(self, *args):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def reset(page):
    page.evaluate("() => { try { localStorage.clear(); } catch(e){} }")
    page.reload()
    page.wait_for_timeout(300)


def settle(page, ms: int = 2800):
    """토스트가 사라질 때까지 기다린 뒤 스크린샷을 찍기 위한 도우미."""
    page.wait_for_timeout(ms)


def shot(page, name: str, shots: bool):
    if not shots:
        return
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / name))
    notes.append(f"SHOT {name}")


def alert_open(page):
    return page.eval_on_selector("#alert", "e => e.classList.contains('open')")


def main() -> int:
    shots = "--no-shots" not in sys.argv
    srv = serve()
    errors: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(
            viewport={"width": 405, "height": 720},
            device_scale_factor=3,          # 1215×2160 (플레이 스크린샷 규격)
            is_mobile=True,
            has_touch=True,
            locale="ko-KR",
            timezone_id="Asia/Seoul",
        )
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))

        page.goto(f"http://127.0.0.1:{PORT}/index.html")
        page.wait_for_timeout(500)

        # ── 1. 평상시 화면 ────────────────────────────────────────
        ck(page.title() == "유료 부가서비스 경보", "title", page.title())
        ck(page.is_visible("#guardCard"), "감시 상태 카드 보임")
        ck(page.is_visible("#guardToggle"), "감시 켜기 스위치 보임")
        ck(page.is_visible("#testBtn"), "매장 시연 버튼 보임")
        ck(page.is_visible("#gname") and page.is_visible("#gphone"), "보호자 정보 입력칸 보임")
        ck(page.is_visible("#promoCard"), "AJ통신 추천 앱 영역 보임")
        kws = page.eval_on_selector_all(".kw span", "els => els.map(e => e.textContent)")
        ck(len(kws) == 9 and "소액결제" in kws and "유료전환" in kws, "감시 키워드 9개", ",".join(kws))
        ck("이번 주" in page.inner_text("#histSub") or "눌러서" in page.inner_text("#histSub"), "내역 안내 문구", page.inner_text("#histSub"))

        overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ck(overflow <= 0, "가로 넘침 없음", str(overflow))

        # 권한이 켜진 기본 상태
        ck(page.eval_on_selector("#permBox", "e => e.hidden"), "권한 켜짐 → 안내 숨김")
        ck(not page.eval_on_selector("#permOk", "e => e.hidden"), "권한 켜짐 → 초록 표시")
        ck(page.inner_text("#chipPerm") == "알림 권한 켜짐", "권한 칩", page.inner_text("#chipPerm"))
        ck(page.eval_on_selector("#overlayBox", "e => e.hidden"), "오버레이 권한 켜짐 → 권장 안내 숨김")

        # v1.0.3 — 문자만 살펴본다는 안내가 화면에 보이는지
        perm_ok = page.inner_text("#permOk")
        ck("문자(SMS)" in perm_ok, "권한 안내: 문자(SMS)만", perm_ok.replace("\n", " "))
        ck("카톡" in perm_ok and "읽지" in perm_ok, "권한 안내: 카톡은 읽지 않음")
        note = page.inner_text(".guard-note")
        ck("문자(SMS)" in note and "카톡" in note, "감시 범위 안내 문구", note)

        shot(page, "01-main.png", shots)

        # ── 2. 알림 접근 권한이 꺼져 있을 때 ─────────────────────
        page.evaluate("() => localStorage.setItem('psg_mock_access', JSON.stringify('0'))")
        page.reload()
        page.wait_for_timeout(400)
        ck(not page.eval_on_selector("#permBox", "e => e.hidden"), "권한 꺼짐 → 경고 보임")
        ck(page.is_visible("#permBtn"), "권한 켜기 버튼 보임")
        ck(page.inner_text("#chipPerm") == "알림 권한 필요", "권한 칩(꺼짐)", page.inner_text("#chipPerm"))
        page.click("#permBtn")
        page.wait_for_timeout(300)
        ck(page.eval_on_selector("#permBox", "e => e.hidden"), "권한 켜기 → 안내 사라짐")
        ck(not page.eval_on_selector("#permOk", "e => e.hidden"), "권한 켜기 → 초록 표시")
        shot(page, "02-permission.png", shots)

        # 알림 표시가 꺼졌을 때 안내
        page.evaluate("() => localStorage.setItem('psg_mock_notif', JSON.stringify('0'))")
        page.reload()
        page.wait_for_timeout(400)
        ck(not page.eval_on_selector("#permBox", "e => e.hidden"), "알림 표시 꺼짐 → 안내 보임")
        ck("알림 표시가 꺼져" in page.inner_text("#permBox"), "알림 표시 꺼짐 문구", page.inner_text("#permBox .perm-t b"))
        ck(page.get_attribute("#permBtn", "data-mode") == "notif", "알림 표시 모드 버튼")
        page.click("#permBtn")
        page.wait_for_timeout(300)
        ck(page.eval_on_selector("#permBox", "e => e.hidden"), "알림 허용 → 안내 사라짐")

        # ── 2-1. '다른 앱 위에 표시' 권한 안내 (v1.0.3) ──
        page.evaluate("() => localStorage.setItem('psg_mock_overlay', JSON.stringify('0'))")
        page.reload()
        page.wait_for_timeout(400)
        ck(not page.eval_on_selector("#overlayBox", "e => e.hidden"), "오버레이 권한 꺼짐 → 권장 안내 보임")
        ck("다른 앱 위에" in page.inner_text("#overlayBox"), "오버레이 안내 문구",
           page.inner_text("#overlayBox .perm-t b"))
        ck(page.get_attribute("#overlayBtn", "data-mode") == "overlay", "오버레이 권한 버튼")
        page.click("#overlayBtn")
        page.wait_for_timeout(300)
        ck(page.eval_on_selector("#overlayBox", "e => e.hidden"), "오버레이 허용 → 안내 사라짐")

        # 안드로이드 14+ '전체 화면 알림' 허용 안내
        page.evaluate("() => localStorage.setItem('psg_mock_fullscreen', JSON.stringify('0'))")
        page.reload()
        page.wait_for_timeout(400)
        ck(not page.eval_on_selector("#overlayBox", "e => e.hidden"), "전체 화면 알림 꺼짐 → 안내 보임")
        ck("전체 화면 알림" in page.inner_text("#overlayTitle"), "전체 화면 알림 안내 문구",
           page.inner_text("#overlayTitle"))
        ck(page.get_attribute("#overlayBtn", "data-mode") == "fullscreen", "전체 화면 알림 모드 버튼")
        page.click("#overlayBtn")
        page.wait_for_timeout(300)
        ck(page.eval_on_selector("#overlayBox", "e => e.hidden"), "전체 화면 알림 허용 → 안내 사라짐")

        # 알림 접근 권한이 꺼져 있으면 오버레이 안내는 숨긴다(먼저 할 일 하나만)
        page.evaluate("() => { localStorage.setItem('psg_mock_access', JSON.stringify('0')); localStorage.setItem('psg_mock_overlay', JSON.stringify('0')); }")
        page.reload()
        page.wait_for_timeout(400)
        ck(page.eval_on_selector("#overlayBox", "e => e.hidden"), "알림 접근 꺼짐 → 오버레이 안내 숨김")
        ck("문자(SMS)" in page.inner_text("#permBox"), "알림 접근 안내도 문자만",
           page.inner_text("#permBox .perm-t small"))

        # ── 3. 매장 시연: 경보 화면 ─────────────────────────────
        reset(page)
        page.click("input[name=sample][value='mic']")
        page.click("#testBtn")
        page.wait_for_timeout(500)
        ck(alert_open(page), "시연 → 경보 화면 열림")
        ck(page.inner_text("#sumName") == "OO게임 아이템 소액결제", "경보 이름", page.inner_text("#sumName"))
        ck("19,800" in page.inner_text("#sumFee"), "경보 금액", page.inner_text("#sumFee"))
        ck("소액결제" in page.inner_text("#sumTag"), "경보 종류", page.inner_text("#sumTag"))
        ck("SKT 소액결제 승인" in page.inner_text("#sumRaw"), "경보 원문", "ok")
        mine = page.eval_on_selector(".tel.mine", "e => e.getAttribute('data-number')")
        ck(mine == "114", "내 통신사(SKT 114) 표시", mine)
        ck(page.eval_on_selector("body", "e => getComputedStyle(e).overflow") == "hidden", "경보 중 배경 스크롤 잠금")
        ck(page.is_visible("#muteSiren"), "경보음 끄기 버튼 보임")
        page.click("#muteSiren")
        page.wait_for_timeout(250)
        ck("경보 소리를 꺼" in page.inner_text("#statusLine"), "경보음 끄기 안내", page.inner_text("#statusLine"))
        shot(page, "03-alert.png", shots)

        # 통신사 KT 로 바꾸면 100 이 '내 통신사'
        page.click("#alertClose")
        page.wait_for_timeout(250)
        ck(not alert_open(page), "닫기 → 경보 화면 닫힘")
        page.click("input[name=carrier][value='kt']")
        page.wait_for_timeout(300)
        page.click("#testBtn")
        page.wait_for_timeout(400)
        mine = page.eval_on_selector(".tel.mine", "e => e.getAttribute('data-number')")
        ck(mine == "100", "KT → 100 표시", mine)

        # ── 4. 보호자에게 물어보기 (번호 없음 → 안내) ────────────
        page.click("#askGuardian")
        page.wait_for_timeout(300)
        ck(page.eval_on_selector("#gpanel", "e => e.classList.contains('open')"), "보호자 패널 열림")
        ck("유료 서비스 경보" in page.inner_text("#gMsg"), "보낼 문자 내용", "ok")
        page.click("#smsBtn")
        page.wait_for_timeout(250)
        ck("번호" in page.inner_text("#statusLine"), "번호 없음 → 안내", page.inner_text("#statusLine"))

        # ── 5. 정상 등록 ────────────────────────────────────────
        page.click("#markNormal")
        page.wait_for_timeout(1800)
        ck(not alert_open(page), "정상 등록 → 경보 닫힘")
        body = page.inner_text("#histList")
        ck("정상 등록" in body, "내역 뱃지 정상 등록")
        ck("시험" in body, "내역에 시험 표시")
        exc = page.inner_text("#excList")
        ck("OO게임 아이템 소액결제" in exc, "정상 등록 목록에 담김", exc.replace("\n", " "))
        page.locator("#histTitle").scroll_into_view_if_needed()
        settle(page)
        shot(page, "04-history.png", shots)

        # ── 6. 뒤로 가기 동작 ───────────────────────────────────
        page.click("#testBtn")
        page.wait_for_timeout(400)
        ck(alert_open(page), "뒤로가기 시험: 경보 열림")
        page.evaluate("() => window.__pgBack()")
        page.wait_for_timeout(250)
        ck(not alert_open(page), "뒤로가기 1번 → 경보만 닫힘")
        ck(page.evaluate("() => window.__pgExitCount || 0") == 0, "뒤로가기 1번 → 앱 종료 안 함")
        page.wait_for_timeout(450)   # 실제 뒤로가기 두 번은 300ms 이상 떨어져 있습니다
        page.evaluate("() => window.__pgBack()")
        page.wait_for_timeout(150)
        ck(page.evaluate("() => window.__pgExitCount || 0") == 1, "뒤로가기 2번 → 앱 종료")

        # ── 60. 보호자 번호가 있을 때 문자 보내기 ────────────────
        reset(page)
        page.fill("#gname", "호연")
        page.fill("#gphone", "010-1234-5678")
        page.click(".seg label:nth-child(2)")   # KT
        page.wait_for_timeout(700)
        page.click("#testBtn")
        page.wait_for_timeout(400)
        ck("호연 님에게 물어보기" in page.inner_text("#askGuardianLabel"), "보호자 이름 반영", page.inner_text("#askGuardianLabel"))
        ck("010-1234-5678" in page.inner_text("#gWhoNum"), "보호자 번호 반영")
        page.click("#askGuardian")
        page.wait_for_timeout(400)
        page.locator("#gpanel").scroll_into_view_if_needed()
        settle(page)
        shot(page, "05-guardian.png", shots)
        page.click("#smsBtn")
        page.wait_for_timeout(250)
        ck("문자 앱" in page.inner_text("#statusLine"), "문자 열기 안내", page.inner_text("#statusLine"))
        page.click("#copyBtn")
        page.wait_for_timeout(250)
        ck("복사" in page.inner_text("#statusLine"), "복사 안내", page.inner_text("#statusLine"))
        ck(page.is_visible("#shareBtn"), "다른 앱으로 공유 버튼 보임")
        page.click("#shareBtn")
        page.wait_for_timeout(300)
        ck("공유" in page.inner_text("#statusLine") or "복사" in page.inner_text("#statusLine"),
           "공유 안내", page.inner_text("#statusLine"))

        # ── 7. 설정 저장(새로 열어도 남는지) ─────────────────────
        page.click("#alertClose")
        page.wait_for_timeout(200)
        page.click("label[for=weeklyOpt]")
        page.click("label[for=vibOpt]")
        page.wait_for_timeout(700)
        page.reload()
        page.wait_for_timeout(600)
        ck(page.eval_on_selector("#gname", "e => e.value") == "호연", "이름 저장됨")
        ck(page.eval_on_selector("#gphone", "e => e.value") == "010-1234-5678", "번호 저장됨")
        ck(page.eval_on_selector("#weeklyOpt", "e => !e.checked"), "주 1회 점검 꺼짐 저장됨")
        ck(page.eval_on_selector("#vibOpt", "e => !e.checked"), "진동 꺼짐 저장됨")
        ck(page.eval_on_selector("input[name=carrier]:checked", "e => e.value") == "kt", "통신사 저장됨")
        ck(page.inner_text("#chipWeekly").startswith("주 1회 점검 꺼짐"), "점검 칩", page.inner_text("#chipWeekly"))

        # ── 8. 감시 끄기 ────────────────────────────────────────
        page.click("label[for=guardToggle]")
        page.wait_for_timeout(500)
        ck("off" in (page.get_attribute("#guardCard", "class") or ""), "감시 끄기 → 카드 흐림")
        ck("꺼져" in page.inner_text("#guardTitle"), "감시 끄기 → 제목", page.inner_text("#guardTitle"))
        ck(page.is_visible(".off-warn"), "감시 끄기 → 경고 보임")
        page.reload()
        page.wait_for_timeout(500)
        ck("off" in (page.get_attribute("#guardCard", "class") or ""), "감시 꺼짐 저장됨")
        page.click("label[for=guardToggle]")

        # ── 9. 감지 내역 지우기 ──────────────────────────────────
        page.wait_for_timeout(300)
        page.click("#testBtn")
        page.wait_for_timeout(400)
        page.click("#alertClose")
        page.wait_for_timeout(200)
        before = page.eval_on_selector_all("#histList .hrow", "els => els.length")
        ck(before >= 1, "내역 행 있음", str(before))
        page.click("#histList .hdel")
        page.wait_for_timeout(400)
        after = page.eval_on_selector_all("#histList .hrow", "els => els.length")
        ck(after == before - 1, "행 지우기", f"{before}→{after}")
        page.click("#testBtn")
        page.wait_for_timeout(400)
        page.click("#alertClose")
        page.wait_for_timeout(200)
        page.click("#clearHist")
        page.wait_for_timeout(400)
        ck(page.eval_on_selector_all("#histList .hrow", "els => els.length") == 0, "전체 지우기")
        ck(page.is_visible("#histEmpty"), "내역 없음 안내")

        # ── 9-1. 앱을 열 때 새 감지가 있으면 경보가 바로 뜨는지 ──
        page.evaluate(
            """(d) => {
                localStorage.setItem('psg_mock_detections', JSON.stringify([d]));
                localStorage.removeItem('psg_last_seen_detection');
            }""",
            {
                "id": "mock-new-1", "ts": 0, "pkg": "com.android.mms", "app": "문자",
                "title": "[Web발신]", "text": "OO안심 서비스 가입완료 / 월 5,500원 정기결제",
                "keyword": "가입완료", "amount": "5500", "period": "월",
                "name": "OO안심 서비스", "sig": "com.android.mms|oo안심서비스",
                "test": False, "status": "pending",
            },
        )
        page.evaluate("() => { const d = JSON.parse(localStorage.getItem('psg_mock_detections')); d[0].ts = Date.now(); localStorage.setItem('psg_mock_detections', JSON.stringify(d)); }")
        page.reload()
        page.wait_for_timeout(900)
        ck(alert_open(page), "앱을 열 때 새 감지 → 경보 자동 표시")
        ck("월 5,500원" in page.inner_text("#sumFee"), "자동 경보 금액", page.inner_text("#sumFee"))
        page.evaluate("() => window.__pgBack()")
        page.wait_for_timeout(320)

        # ── 9-1b. 감지 알림(alert_id)으로 열렸을 때 그 기록이 바로 경보로 ──
        page.evaluate(
            """(d) => {
                localStorage.setItem('psg_mock_detections', JSON.stringify([d]));
                localStorage.setItem('psg_mock_alert_request', d.id);
                localStorage.removeItem('psg_last_seen_detection');
            }""",
            {
                "id": "mock-alert-1", "ts": 0, "pkg": "com.samsung.android.messaging", "app": "문자",
                "title": "[Web발신]", "text": "OO안심 서비스 가입완료 / 월 5,500원 정기결제",
                "keyword": "가입완료", "amount": "5500", "period": "월",
                "name": "OO안심 서비스", "sig": "com.samsung.android.messaging|oo안심서비스",
                "test": False, "status": "pending",
            },
        )
        page.evaluate("() => { const d = JSON.parse(localStorage.getItem('psg_mock_detections')); d[0].ts = Date.now(); localStorage.setItem('psg_mock_detections', JSON.stringify(d)); }")
        page.reload()
        page.wait_for_timeout(900)
        ck(alert_open(page), "감지 알림(alert_id)으로 열면 경보 화면")
        ck("OO안심 서비스" in page.inner_text("#sumName"), "alert_id 기록의 이름", page.inner_text("#sumName"))
        page.evaluate("() => window.__pgBack()")
        page.wait_for_timeout(320)

        # ── 9-2. 주간 안전 점검: 큰 [점검하기] 버튼과 결과 ──────
        ck(page.is_visible("#checkOpen"), "평상시 화면에 점검하기 버튼")
        ck("점검하기" in page.inner_text("#checkOpen"), "점검하기 문구", page.inner_text("#checkOpen").strip())

        # 주간 점검 알림을 눌러 들어온 경우 → 점검 화면이 바로 열린다
        page.evaluate("() => localStorage.setItem('psg_mock_check_request', '1')")
        page.reload()
        page.wait_for_timeout(900)
        ck(page.eval_on_selector("#checkScreen", "e => e.classList.contains('open')"), "알림으로 들어오면 점검 화면 열림")
        ck(page.is_visible("#checkRun"), "점검 화면의 큰 점검하기 버튼")
        settle(page, 2600)
        shot(page, "07-check-idle.png", shots)

        # 의심 1건이 남아 있는 상태에서 점검 → 빨간 경보
        page.click("#checkRun")
        page.wait_for_timeout(400)
        ck(page.is_visible("#checkScan"), "점검 중 애니메이션")
        page.wait_for_timeout(1900)
        ck(alert_open(page), "의심 1건 → 빨간 경보 화면")
        ck("이번 주 의심 알림 1건" in page.inner_text("#alertSub"), "경보에 이번 주 건수", page.inner_text("#alertSub"))
        ck(page.is_visible(".tel.mine"), "경보에 114/100 전화")
        page.click("#alertClose")
        page.wait_for_timeout(300)

        # 의심 0건 → 초록 안전해요 + 자녀에게 안심 소식 보내기
        page.evaluate("() => localStorage.setItem('psg_mock_detections', '[]')")
        page.reload()
        page.wait_for_timeout(500)
        page.click("#checkOpen")
        page.wait_for_timeout(300)
        page.click("#checkRun")
        page.wait_for_timeout(2100)
        ck(page.is_visible("#checkSafe"), "0건 → 안전 화면")
        ck("안전해요" in page.inner_text("#checkSafe"), "안전해요 문구")
        ck("0건" in page.inner_text("#checkSafe"), "0건 표시")
        ck(page.is_visible("#shareSafe"), "자녀에게 안심 소식 보내기 버튼")
        settle(page, 2600)
        shot(page, "08-check-safe.png", shots)
        page.click("#shareSafe")
        page.wait_for_timeout(400)
        note = page.inner_text("#safeNote")
        ck("복사" in note or "공유" in note, "안심 소식 보내기 안내", note)

        # 다시 점검하기 → 처음 화면으로
        page.click("#checkAgain")
        page.wait_for_timeout(250)
        ck(page.is_visible("#checkIdle"), "다시 점검하기 → 처음 화면")
        # 뒤로 가기: 점검 화면만 닫힌다
        page.evaluate("() => window.__pgBack()")
        page.wait_for_timeout(350)
        ck(not page.eval_on_selector("#checkScreen", "e => e.classList.contains('open')"), "뒤로가기 → 점검 화면 닫힘")
        ck(page.evaluate("() => window.__pgExitCount || 0") == 0, "뒤로가기 → 앱 종료 안 함")

        # ── 10. 추천 앱 영역 ────────────────────────────────────
        page.locator("#promoCard").scroll_into_view_if_needed()
        settle(page)
        promo = page.inner_text("#promoCard")
        ck("1호 통신비 계산기" in promo and "2호 휴대폰 매장 고객관리" in promo and "3호 어르신 연락처 안전금고" in promo,
           "추천 앱 3개", "ok")
        ck(promo.count("출시 준비 중") >= 3, "추천 앱 준비 중 표시", str(promo.count("출시 준비 중")))
        shot(page, "06-promo.png", shots)

        # ── 11. 좁은 화면 ─────────────────────────────────────
        page.set_viewport_size({"width": 320, "height": 640})
        page.wait_for_timeout(300)
        overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ck(overflow <= 0, "320px 가로 넘침 없음", str(overflow))

        ck(len(errors) == 0, "콘솔·페이지 오류 없음", " / ".join(errors[:3]))

        browser.close()

    srv.shutdown()

    report = {"ok": not fails, "fails": fails, "notes": notes}
    out = ROOT / "tests" / "qa_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n".join(notes))
    if fails:
        print("\n".join(fails))
    print(f"\n{'통과' if not fails else '실패'} — 점검 {len(notes)}개 / 실패 {len(fails)}개")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
