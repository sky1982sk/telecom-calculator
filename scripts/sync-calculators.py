#!/usr/bin/env python3
"""웹 계산기 원본을 앱 번들(www/)로 가져온다.

    python3 scripts/sync-calculators.py

`web-tools/phone-calculator/index.html`      → www/phone.html
`web-tools/internet-calculator/index.html`   → www/internet.html

두 파일은 한 글자도 고치지 않고 그대로 복사한다. 앱 껍데기(www/index.html)가
iframe으로 감싸 두므로 계산 로직·UI·localStorage 저장에 손댈 필요가 없다.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # android-app/telecom-calculator
WORKSPACE = ROOT.parent.parent                          # 저장소 루트

PAIRS = [
    (WORKSPACE / "web-tools/phone-calculator/index.html", ROOT / "www/phone.html"),
    (WORKSPACE / "web-tools/internet-calculator/index.html", ROOT / "www/internet.html"),
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def main() -> int:
    for src, dst in PAIRS:
        if not src.exists():
            print(f"! 원본이 없습니다: {src}")
            continue
        before = digest(dst) if dst.exists() else "-"
        shutil.copyfile(src, dst)
        after = digest(dst)
        state = "변경 없음" if before == after else f"갱신 {before} → {after}"
        print(f"{dst.relative_to(ROOT)}  {dst.stat().st_size:>7,} bytes  {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
