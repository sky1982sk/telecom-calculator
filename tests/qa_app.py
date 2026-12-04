#!/usr/bin/env python3
"""통신비 계산기 앱 껍데기(www/index.html) 동작 점검 + 스토어 스크린샷.

정적 서버를 띄운 뒤 Chromium(Playwright)으로 앱 화면을 실제로 열어
  · 두 계산기가 오류 없이 뜨는지
  · 하단 탭으로 휴대폰 ↔ 인터넷 전환이 되는지
  · 전환해도 입력값·계산 결과가 유지되는지
  · 광고 훅이 웹에서 조용히 비활성인지
  · 앱 정보 시트·개인정보처리방침이 열리는지
를 확인하고, 결과를 JSON 으로 남긴다.

    python3 tests/qa_app.py            # 점검 + 스크린샷
    python3 tests/qa_app.py --no-shots # 점검만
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
PORT = 8767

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


def frame(page, name):
    for f in page.frames:
        if f.url.rstrip("/").endswith(name):
            return f
    return None


def main() -> int:
    shots = "--no-shots" not in sys.argv
    httpd = quiet_server(WWW)
    base = f"http://127.0.0.1:{PORT}"
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(
            # 405x720 @3x = 1215x2160 (정확히 9:16) — 플레이스토어 스크린샷 규격
            # (최소 320px·최대 3840px, 긴 변이 짧은 변의 2배를 넘을 수 없음)을 만족한다.
            viewport={"width": 405, "height": 720},
            device_scale_factor=3,
            locale="ko-KR",
            is_mobile=True,
            has_touch=True,
            user_agent=(
                "Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
            ),
        )
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
        page.on("requestfailed", lambda r: errors.append(f"requestfailed: {r.url} {r.failure}"))

        page.goto(base + "/index.html", wait_until="load")
        page.wait_for_timeout(800)

        # ---------- 기본 상태 ----------
        ck(page.title().startswith("통신비 계산기"), "앱 제목", page.title())
        for vid in ("view-phone", "view-internet"):
            ck(page.eval_on_selector(f"#{vid}", "e => e.tagName.toLowerCase()") == "iframe", f"{vid} iframe 존재")

        f_phone = frame(page, "phone.html")
        f_int = frame(page, "internet.html")
        ck(f_phone is not None, "휴대폰 계산기 프레임 로드")
        ck(f_int is not None, "인터넷 계산기 프레임 로드")
        if not (f_phone and f_int):
            print(json.dumps({"fails": fails}, ensure_ascii=False, indent=2))
            return 1

        # 휴대폰 계산기가 실제로 계산해 결과를 그렸는지
        verdict = f_phone.eval_on_selector("#p1-verdict-main", "e => e.textContent.trim()")
        ck("유리" in verdict or "같" in verdict, "휴대폰 계산기 결과 렌더", verdict)
        total_sub = f_phone.eval_on_selector("#p1-td-total-sub", "e => e.textContent.trim()")
        ck(total_sub.endswith("원") and len(total_sub) > 4, "휴대폰 총액 표시", total_sub)

        # 인터넷 계산기 렌더
        int_monthly = f_int.eval_on_selector("#p1-monthly", "e => e.textContent.trim()")
        ck(int_monthly.endswith("원"), "인터넷 계산기 월 요금 렌더", int_monthly)
        int_effective = f_int.eval_on_selector("#p1-effective", "e => e.textContent.trim()")
        ck(int_effective.endswith("원"), "인터넷 계산기 체감가 렌더", int_effective)

        # 광고 훅: 웹에서는 비활성 + 자리 차지 없음
        ads = page.evaluate("() => ({ has: !!window.TelecomAds, available: window.TelecomAds && window.TelecomAds.available })")
        ck(ads["has"] and ads["available"] is False, "광고 훅: 웹에서 안전하게 비활성", str(ads))
        ck(page.eval_on_selector("#adSlot", "e => getComputedStyle(e).display") == "none", "광고 자리: 웹에서 숨김")
        # 광고 API 를 직접 불러도 오류가 없어야 한다
        page.evaluate("() => window.TelecomAds.showBanner()")
        page.evaluate("() => window.TelecomAds.hideBanner()")

        # 가로 스크롤 없음 (모바일 세로 화면)
        for f, name in ((f_phone, "휴대폰"), (f_int, "인터넷")):
            over = f.evaluate(
                "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
            )
            ck(over["sw"] <= over["cw"] + 1, f"{name} 페이지 가로 넘침 없음", str(over))

        # ---------- 탭 전환 ----------
        def vis(vid):
            return page.eval_on_selector(f"#{vid}", "e => getComputedStyle(e).visibility")

        ck(vis("view-phone") == "visible" and vis("view-internet") == "hidden", "처음엔 휴대폰 탭", f"{vis('view-phone')}/{vis('view-internet')}")
        page.click("#nav-internet")
        page.wait_for_timeout(350)
        ck(vis("view-internet") == "visible" and vis("view-phone") == "hidden", "인터넷 탭으로 전환")
        ck(page.get_attribute("#nav-internet", "aria-selected") == "true", "인터넷 탭 선택 상태 표시")

        # (스크린샷은 위에서 별도로 촬영)

        # 인터넷 계산기에서 이동·재약정 탭
        f_int.click("#tab-3")
        page.wait_for_timeout(300)
        ck(f_int.eval_on_selector("#panel-3", "e => !e.hidden"), "인터넷: 이동·재약정 탭 열림")

        # ---------- 입력값 유지 ----------
        page.click("#nav-phone")
        page.wait_for_timeout(300)
        f_phone.fill("#p1-price", "1590000")
        f_phone.dispatch_event("#p1-price", "input")
        page.wait_for_timeout(250)
        price_now = f_phone.eval_on_selector("#p1-price", "e => e.dataset.value")
        ck(price_now == "1590000", "출고가 입력 반영", price_now)

        page.click("#nav-internet")
        page.wait_for_timeout(250)
        page.click("#nav-phone")
        page.wait_for_timeout(250)
        ck(f_phone.eval_on_selector("#p1-price", "e => e.dataset.value") == "1590000", "탭 전환 후 입력값 유지")

        # 새로고침 후에도 유지 (localStorage)
        page.reload(wait_until="load")
        page.wait_for_timeout(700)
        f_phone = frame(page, "phone.html")
        ck(f_phone.eval_on_selector("#p1-price", "e => e.dataset.value") == "1590000", "새로고침 후에도 입력값 유지")
        ck(page.eval_on_selector("#nav-phone", "e => e.getAttribute('aria-selected')") == "true", "마지막 탭 기억(휴대폰)")

        # ---------- 앱 정보 시트·개인정보처리방침 ----------
        page.click("#nav-info")
        page.wait_for_timeout(250)
        ck(not page.eval_on_selector("#sheet", "e => e.hidden"), "앱 정보 시트 열림")
        sheet_txt = page.eval_on_selector("#sheet", "e => e.textContent")
        ck("AdMob" in sheet_txt and "개인정보처리방침" in sheet_txt, "시트에 광고·방침 안내")
        page.click("#sheet-close")
        page.wait_for_timeout(200)
        ck(page.eval_on_selector("#sheet", "e => e.hidden"), "앱 정보 시트 닫힘")

        page.click("#nav-info")
        page.click("#link-privacy")
        page.wait_for_timeout(700)
        ck(not page.eval_on_selector("#privacy", "e => e.hidden"), "개인정보처리방침 화면 열림")
        pf = frame(page, "privacy-policy.html")
        ck(pf is not None, "개인정보처리방침 문서 로드")
        if pf:
            h1 = pf.eval_on_selector("h1", "e => e.textContent.trim()")
            ck(h1 == "통신비 계산기", "방침 제목", h1)
            body = pf.eval_on_selector("body", "e => e.innerText")
            ck("AdMob" in body and "localStorage" in body, "방침에 AdMob·로컬저장 고지")
        page.click("#privacy-close")
        page.wait_for_timeout(200)
        ck(page.eval_on_selector("#privacy", "e => e.hidden"), "방침 닫기")

        # ---------- 스크린샷(스토어용) ----------
        if shots:
            SHOTS.mkdir(parents=True, exist_ok=True)
            page.evaluate("() => { try { localStorage.clear(); } catch(e){} }")
            page.reload(wait_until="load")
            page.wait_for_timeout(900)

            # 캡처 환경에는 'Noto Sans KR' 패밀리가 없어 숫자가 다른 글씨로 대체될 수 있다.
            # 실제 안드로이드 기기와 같은 한글 산세리프로 보이도록 설치된 폰트를 그 패밀리로 연결한다.
            FONT_CSS = (
                "@font-face{font-family:'Noto Sans KR';src:local('Noto Sans CJK KR');"
                "font-weight:100 900;font-display:block}"
                "@font-face{font-family:'Pretendard';src:local('Noto Sans CJK KR');"
                "font-weight:100 900;font-display:block}"
            )
            for fr in page.frames:
                try:
                    fr.evaluate(
                        "css => { const s = document.createElement('style'); s.textContent = css; "
                        "document.head.appendChild(s); }",
                        FONT_CSS,
                    )
                except Exception:
                    pass
            page.wait_for_timeout(500)

            f_phone = frame(page, "phone.html")
            f_int = frame(page, "internet.html")

            # 고정 탭바에 가리지 않도록 여유를 두고 스크롤
            def scroll_to(f, el_id, offset=110):
                f.evaluate(
                    "([id, off]) => { const el = document.getElementById(id); if (!el) return; "
                    "window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - off); }",
                    [el_id, offset],
                )
                page.wait_for_timeout(450)

            # 1) 휴대폰 — 입력 화면
            page.screenshot(path=str(SHOTS / "01-phone-input.png"))

            # 2) 휴대폰 — 공시 vs 선택약정 결과
            scroll_to(f_phone, "p1-verdict")
            page.screenshot(path=str(SHOTS / "02-phone-compare.png"))

            # 3) 휴대폰 — 해지 위약금
            f_phone.eval_on_selector("#tab-2", "e => e.click()")
            page.wait_for_timeout(450)
            scroll_to(f_phone, "p2-verdict")
            page.screenshot(path=str(SHOTS / "03-phone-penalty.png"))

            # 4) 인터넷 — 실체감가 결과
            page.click("#nav-internet")
            page.wait_for_timeout(400)
            scroll_to(f_int, "p1-verdict")
            page.screenshot(path=str(SHOTS / "04-internet-feel.png"))

            # 5) 인터넷 — 이동 vs 재약정
            f_int.eval_on_selector("#tab-3", "e => e.click()")
            page.wait_for_timeout(450)
            scroll_to(f_int, "p3-verdict")
            page.screenshot(path=str(SHOTS / "05-internet-compare.png"))

            # 6) 앱 정보 시트
            page.click("#nav-info")
            page.wait_for_timeout(350)
            page.screenshot(path=str(SHOTS / "06-app-info.png"))
            page.click("#sheet-close")
            page.click("#nav-phone")

        # ---------- 오류 ----------
        # favicon 404 등 정적 서버 특유의 잡음은 제외
        real_errors = [e for e in errors if "favicon" not in e]
        ck(not real_errors, "콘솔·페이지 오류 없음", "; ".join(real_errors[:5]))

        browser.close()

    httpd.shutdown()

    result = {"passed": len(notes), "failed": len(fails), "checks": notes, "fails": fails}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
