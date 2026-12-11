#!/usr/bin/env python3
"""미니앱 원본(`web-tools/store-crm/index.html`)을 앱 번들(`www/index.html`)로 가져온다.

원본 화면은 그대로 쓰고, 앱에서만 필요한 최소 연결고리만 덧붙인다.
  1) window.__crmDebug 에 앱 전용 함수 몇 개를 더 노출 (고객 열기·가져오기·내보내기·항목 이름)
  2) 내보내기에서 파일 저장(다운로드) 대신 앱의 공유 시트로 넘길 수 있게 JSON 문자열을 남긴다
  3) native-bridge.js 를 마지막에 한 줄로 붙인다 (웹 브라우저에서는 스스로 아무 일도 하지 않음)

원본이 바뀌면 이 스크립트만 다시 돌리면 된다:  python3 scripts/sync-web.py
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_source() -> Path | None:
    """원본 미니앱을 위로 올라가며 찾는다(저장소 안 어디에 두어도 동작)."""
    for base in ROOT.parents:
        cand = base / "web-tools" / "store-crm" / "index.html"
        if cand.exists():
            return cand
    return None


SRC = find_source()
WWW = ROOT / "www"
OUT = WWW / "index.html"

PATCHES = [
    (
        "디버그 노출 확장",
        "  OPEN_KINDS: OPEN_KINDS, normOpenKind: normOpenKind, normPlanType: normPlanType, planLabel: planLabel\n};",
        "  OPEN_KINDS: OPEN_KINDS, normOpenKind: normOpenKind, normPlanType: normPlanType, planLabel: planLabel,\n"
        "  /* 앱 브리지(native-bridge.js)가 쓰는 연결고리 — 웹 화면 동작은 그대로 */\n"
        "  openCustomer: openCustomer, switchTab: switchTab, onImportFile: onImportFile,\n"
        "  exportJSON: exportJSON, closeModal: closeModal, TASK_TYPES: TASK_TYPES, PLANS: PLANS, CARRIERS: CARRIERS\n};",
    ),
    (
        "내보내기 JSON 남기기",
        "  const text = JSON.stringify(payload, null, 2);\n",
        "  const text = JSON.stringify(payload, null, 2);\n"
        "  try{ window.__crmBackupText = text; }catch(e){}\n",
    ),
    (
        "앱에서는 다운로드 대신 공유 시트",
        "    a.click();\n",
        "    if(!window.__crmNativeExport){ a.click(); }\n",
    ),
    (
        "앱 브리지 스크립트",
        "</body>",
        '<script src="native-bridge.js"></script>\n</body>',
    ),
]


def main() -> int:
    if SRC is None or not SRC.exists():
        print("원본(web-tools/store-crm/index.html)을 찾을 수 없습니다.", file=sys.stderr)
        return 1
    text = SRC.read_text(encoding="utf-8")
    for name, old, new in PATCHES:
        n = text.count(old)
        if n != 1:
            print(f"! 패치 지점 '{name}' 이 {n}번 나옵니다(1번이어야 함). 원본이 바뀌었는지 확인하세요.", file=sys.stderr)
            return 2
        text = text.replace(old, new)

    WWW.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"www/index.html ← {SRC} ({len(text.splitlines())}줄)")
    print(f"  sha256 {hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}")

    # 개인정보처리방침 사본 (앱 안에서 열 수 있게)
    pp = ROOT / "privacy-policy.html"
    if pp.exists():
        shutil.copy2(pp, WWW / "privacy-policy.html")
        print("www/privacy-policy.html ← privacy-policy.html")

    bridge = WWW / "native-bridge.js"
    if not bridge.exists():
        print("! www/native-bridge.js 가 없습니다.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
