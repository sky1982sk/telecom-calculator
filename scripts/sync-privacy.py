#!/usr/bin/env python3
"""개인정보처리방침을 앱 번들(www/)로 복사한다.

`privacy-policy.html`(루트)이 원본이고, 같은 파일이 앱 안에서도 열리도록
`www/privacy-policy.html` 로 복사한다. Play Console 에는 루트 파일을 웹에 올린 주소를 쓴다.
"""
from pathlib import Path

root = Path(__file__).resolve().parent.parent
src = root / "privacy-policy.html"
dst = root / "www" / "privacy-policy.html"

if not src.exists():
    raise SystemExit(f"privacy-policy.html 이 없습니다: {src}")

text = src.read_text(encoding="utf-8")
banner = "<!-- 이 파일은 privacy-policy.html(원본)에서 scripts/sync-privacy.py 로 복사됩니다. 직접 고치지 마세요. -->\n"
if not text.startswith("<!--"):
    text = banner + text
dst.write_text(text, encoding="utf-8")
print(f"privacy-policy.html → {dst.relative_to(root)} ({len(text)} bytes)")
