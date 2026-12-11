#!/usr/bin/env python3
"""개인정보처리방침을 앱 번들(www/)로 복사한다.

원본은 저장소 루트의 `privacy-contact-vault.html` 이고(GitHub Pages 주소:
https://sky1982sk.github.io/telecom-calculator/privacy-contact-vault.html),
같은 내용이 앱 안에서도 열리도록 `www/privacy-policy.html` 로 복사한다.
"""
from pathlib import Path

root = Path(__file__).resolve().parent.parent          # contact-vault/
src = root.parent / "privacy-contact-vault.html"        # 저장소 루트
dst = root / "www" / "privacy-policy.html"

if not src.exists():
    raise SystemExit(f"privacy-contact-vault.html 이 없습니다: {src}")

text = src.read_text(encoding="utf-8")
banner = "<!-- 원본: privacy-contact-vault.html — scripts/sync-privacy.py 가 복사합니다. 직접 고치지 마세요. -->\n"
if not text.startswith("<!--"):
    text = banner + text
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(text, encoding="utf-8")
print(f"privacy-contact-vault.html → {dst.relative_to(root)} ({len(text)} bytes)")
