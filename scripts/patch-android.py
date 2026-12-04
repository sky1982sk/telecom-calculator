#!/usr/bin/env python3
"""`npx cap add android` 로 만들어진 안드로이드 프로젝트를 앱 출시용으로 다듬는다.

이 스크립트는 GitHub Actions(그리고 로컬)에서 `cap add android` 직후에 실행한다.

하는 일
  1) app/src/main/res/values/strings.xml 에 AdMob 앱 ID(admob_app_id)를 넣는다.
  2) AndroidManifest.xml 의 <application> 안에 AdMob APPLICATION_ID meta-data 를 넣는다.
  3) app/build.gradle 의 versionCode / versionName 을 package.json(또는 환경변수) 값으로 맞춘다.
  4) 릴리스 서명 설정을 덧붙인다. KEYSTORE_FILE 이 있고 파일이 실제로 존재할 때만 적용되고,
     없으면 서명 없이 빌드된다(디버그 확인용).

환경변수
  ADMOB_APP_ID        AdMob 앱 ID. 없으면 PUBLISHED_ADMOB_APP_ID(실제 발급 ID)를 쓴다.
  APP_VERSION_NAME    versionName (없으면 package.json 의 version)
  APP_VERSION_CODE    versionCode (없으면 package.json 의 androidVersionCode, 그것도 없으면 1)
  KEYSTORE_FILE / KEYSTORE_PASSWORD / KEY_ALIAS / KEY_PASSWORD   릴리스 서명
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID = ROOT / "android"
MAIN = ANDROID / "app" / "src" / "main"

TEST_ADMOB_APP_ID = "ca-app-pub-3940256099942544~3347511713"  # Google 공식 테스트 앱 ID
# 실제 발급된 AdMob 앱 ID (2026-12-03, 계정 pub-7021579781662474).
# 저장소 Secrets(ADMOB_APP_ID)가 비어 있어도 출시 빌드에 실제 ID가 들어가도록 기본값으로 쓴다.
# (저장소가 공개여도 AdMob 앱 ID는 앱 안에서 누구나 볼 수 있는 값이라 비밀이 아니다.)
PUBLISHED_ADMOB_APP_ID = "ca-app-pub-7021579781662474~1624977705"
changes: list[str] = []


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def patch_strings(app_id: str) -> None:
    path = MAIN / "res" / "values" / "strings.xml"
    if not path.exists():
        raise SystemExit(f"strings.xml 을 찾을 수 없습니다: {path}")
    text = read(path)
    line = f'    <string name="admob_app_id">{app_id}</string>'
    if 'name="admob_app_id"' in text:
        text = re.sub(r'<string name="admob_app_id">.*?</string>', line.strip(), text, flags=re.S)
    else:
        text = text.replace("</resources>", line + "\n</resources>")
    write(path, text)
    changes.append(f"strings.xml: admob_app_id = {app_id}")


def patch_manifest() -> None:
    path = MAIN / "AndroidManifest.xml"
    if not path.exists():
        raise SystemExit(f"AndroidManifest.xml 을 찾을 수 없습니다: {path}")
    text = read(path)
    name = "com.google.android.gms.ads.APPLICATION_ID"

    if name in text:
        # 이미 있으면 값 줄만 정리한다(중복 삽입 방지)
        text = re.sub(
            r'<meta-data\s+android:name="com\.google\.android\.gms\.ads\.APPLICATION_ID".*?/>',
            '<meta-data\n            android:name="com.google.android.gms.ads.APPLICATION_ID"\n'
            '            android:value="@string/admob_app_id" />',
            text,
            flags=re.S,
        )
    else:
        m = re.search(r'(?m)^([ \t]*)</application>', text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 </application> 이 없습니다.")
        indent = m.group(1) + "    "
        block = (
            f'{indent}<meta-data\n'
            f'{indent}    android:name="{name}"\n'
            f'{indent}    android:value="@string/admob_app_id" />\n'
        )
        text = text[: m.start()] + block + text[m.start() :]

    write(path, text)
    changes.append("AndroidManifest.xml: AdMob APPLICATION_ID meta-data 적용")


def package_version() -> str:
    try:
        return json.loads(read(ROOT / "package.json")).get("version", "1.0.0")
    except Exception:
        return "1.0.0"


def package_version_code() -> str:
    """package.json 의 androidVersionCode(정수). 없으면 1.

    versionName 과 달리 versionCode 는 같은 값으로 두 번 올릴 수 없으므로
    버전을 올릴 때 package.json 의 두 값을 함께 올린다.
    """
    try:
        value = json.loads(read(ROOT / "package.json")).get("androidVersionCode", 1)
        return str(int(value))
    except Exception:
        return "1"


def patch_gradle(version_name: str, version_code: str) -> None:
    path = ANDROID / "app" / "build.gradle"
    text = read(path)
    text, n1 = re.subn(r"versionCode\s+\d+", f"versionCode {version_code}", text, count=1)
    text, n2 = re.subn(r'versionName\s+"[^"]*"', f'versionName "{version_name}"', text, count=1)
    if n1 == 0 or n2 == 0:
        raise SystemExit("app/build.gradle 의 versionCode/versionName 을 찾지 못했습니다.")
    changes.append(f"build.gradle: versionCode {version_code} / versionName {version_name}")

    if "telecom-calculator: release signing" not in text:
        text += '\n/* telecom-calculator: release signing (scripts/patch-android.py 가 추가) */\n'
        text += """
def tcKeystorePath = System.getenv("KEYSTORE_FILE") ?: ""
def tcHasKeystore = tcKeystorePath && file(tcKeystorePath).exists()
android {
    if (tcHasKeystore) {
        signingConfigs {
            release {
                storeFile file(tcKeystorePath)
                storePassword System.getenv("KEYSTORE_PASSWORD") ?: ""
                keyAlias System.getenv("KEY_ALIAS") ?: ""
                keyPassword System.getenv("KEY_PASSWORD") ?: ""
            }
        }
        buildTypes {
            release {
                signingConfig signingConfigs.release
            }
        }
    }
}
logger.lifecycle("telecom-calculator: release signing = " + (tcHasKeystore ? tcKeystorePath : "none (unsigned build)"))
"""
        changes.append("build.gradle: 릴리스 서명 블록 추가")
    write(path, text)


def main() -> int:
    if not ANDROID.exists():
        print("android/ 가 없습니다. 먼저 npx cap add android 를 실행하세요.", file=sys.stderr)
        return 1

    app_id = os.environ.get("ADMOB_APP_ID", "").strip() or PUBLISHED_ADMOB_APP_ID
    version_name = os.environ.get("APP_VERSION_NAME", "").strip() or package_version()
    version_code = os.environ.get("APP_VERSION_CODE", "").strip() or package_version_code()

    patch_strings(app_id)
    patch_manifest()
    patch_gradle(version_name, version_code)

    print("patch-android: 완료")
    for c in changes:
        print(" -", c)
    if app_id == TEST_ADMOB_APP_ID:
        print(" ! ADMOB_APP_ID 가 테스트 값입니다. 출시 빌드에서는 실제 AdMob 앱 ID를 넣으세요.")
    else:
        print(f" · AdMob 앱 ID: {app_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
