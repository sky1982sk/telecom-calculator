#!/usr/bin/env python3
"""`npx cap add android` 로 만들어진 안드로이드 프로젝트를 '휴대폰 매장 고객관리' 앱으로 다듬는다.

GitHub Actions(그리고 로컬)에서 `cap add android` 직후에 실행한다.

하는 일
  1) native-template/java/** 를 app/src/main/java/ 로 복사 (MainActivity·알람 플러그인·리시버)
  2) native-template/res/** 를 app/src/main/res/ 로 복사 (알림 아이콘·FileProvider 경로)
  3) AndroidManifest.xml 에 권한·리시버·FileProvider 추가
  4) strings.xml 의 앱 이름을 '휴대폰 매장 고객관리' 로
  5) app/build.gradle 의 versionCode/versionName + 릴리스 서명 설정

환경변수
  APP_VERSION_NAME    versionName (없으면 package.json 의 version)
  APP_VERSION_CODE    versionCode (없으면 package.json 의 androidVersionCode, 그것도 없으면 1)
  KEYSTORE_FILE / KEYSTORE_PASSWORD / KEY_ALIAS / KEY_PASSWORD   릴리스 서명
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID = ROOT / "android"
MAIN = ANDROID / "app" / "src" / "main"
TEMPLATE = ROOT / "native-template"
PKG_DIR = "com/ajtelecom/storecrm"

APP_NAME = "휴대폰 매장 고객관리"

PERMISSIONS = """    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.SCHEDULE_EXACT_ALARM" />
    <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED" />
    <uses-permission android:name="android.permission.VIBRATE" />
"""

APP_BLOCK = """        <!-- 휴대폰 매장 고객관리: D-Day 반복 알람 -->
        <receiver android:name=".DdayAlarmReceiver" android:exported="false" />
        <receiver android:name=".BootReceiver" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
                <action android:name="android.intent.action.TIME_SET" />
                <action android:name="android.intent.action.TIMEZONE_CHANGED" />
            </intent-filter>
        </receiver>
"""

changes: list[str] = []


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def write(p: Path, text: str) -> None:
    p.write_text(text, encoding="utf-8")


def copy_native() -> None:
    java_src = TEMPLATE / "java" / PKG_DIR
    java_dst = MAIN / "java" / PKG_DIR
    java_dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(java_src.glob("*.java")):
        shutil.copy2(f, java_dst / f.name)
        changes.append(f"java: {f.name}")

    res_src = TEMPLATE / "res"
    for f in sorted(res_src.glob("**/*")):
        if not f.is_file():
            continue
        rel = f.relative_to(res_src)
        dst = MAIN / "res" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
        changes.append(f"res: {rel}")


def patch_manifest() -> None:
    path = MAIN / "AndroidManifest.xml"
    if not path.exists():
        raise SystemExit(f"AndroidManifest.xml 을 찾을 수 없습니다: {path}")
    text = read(path)

    if "android.permission.POST_NOTIFICATIONS" not in text:
        m = re.search(r"(?m)^([ \t]*)<application", text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 <application> 이 없습니다.")
        text = text[: m.start()] + PERMISSIONS + text[m.start() :]
        changes.append("manifest: 권한 4종 추가")

    if 'android:name=".DdayAlarmReceiver"' not in text:
        m = re.search(r"(?m)^([ \t]*)</application>", text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 </application> 이 없습니다.")
        text = text[: m.start()] + APP_BLOCK + text[m.start() :]
        changes.append("manifest: 리시버 2개 추가")

    write(path, text)


def patch_file_paths() -> None:
    """백업 파일을 공유할 수 있게 FileProvider 경로에 캐시 폴더를 넣는다.

    Capacitor 템플릿은 <cache-path name="my_cache_images" path="." /> 를 이미 넣으므로
    보통은 손댈 것이 없다. 템플릿이 바뀌어 캐시 경로가 없을 때만 덧붙인다.
    """
    path = MAIN / "res" / "xml" / "file_paths.xml"
    if not path.exists():
        changes.append("file_paths.xml 없음 — 템플릿 그대로 사용")
        return
    text = read(path)
    if "cache-path" in text:
        return
    text = text.replace("</paths>", '    <cache-path name="store_backup" path="backup/" />\n</paths>')
    write(path, text)
    changes.append("file_paths.xml: 캐시 경로 추가")


def patch_strings() -> None:
    path = MAIN / "res" / "values" / "strings.xml"
    if not path.exists():
        raise SystemExit(f"strings.xml 을 찾을 수 없습니다: {path}")
    text = read(path)
    text = re.sub(r'<string name="app_name">.*?</string>',
                  f'<string name="app_name">{APP_NAME}</string>', text, flags=re.S)
    if 'name="title_activity_main"' in text:
        text = re.sub(r'<string name="title_activity_main">.*?</string>',
                      f'<string name="title_activity_main">{APP_NAME}</string>', text, flags=re.S)
    write(path, text)
    changes.append(f"strings.xml: app_name = {APP_NAME}")


def package_value(key: str, default):
    try:
        return json.loads(read(ROOT / "package.json")).get(key, default)
    except Exception:
        return default


def patch_gradle(version_name: str, version_code: str) -> None:
    path = ANDROID / "app" / "build.gradle"
    text = read(path)
    text, n1 = re.subn(r"versionCode\s+\d+", f"versionCode {version_code}", text, count=1)
    text, n2 = re.subn(r'versionName\s+"[^"]*"', f'versionName "{version_name}"', text, count=1)
    if n1 == 0 or n2 == 0:
        raise SystemExit("app/build.gradle 의 versionCode/versionName 을 찾지 못했습니다.")
    changes.append(f"build.gradle: versionCode {version_code} / versionName {version_name}")

    if "store-crm: release signing" not in text:
        text += '\n/* store-crm: release signing (scripts/patch-android.py 가 추가) */\n'
        text += """def scKeystorePath = System.getenv("KEYSTORE_FILE") ?: ""
def scHasKeystore = scKeystorePath && file(scKeystorePath).exists()
android {
    if (scHasKeystore) {
        signingConfigs {
            release {
                storeFile file(scKeystorePath)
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
logger.lifecycle("store-crm: release signing = " + (scHasKeystore ? scKeystorePath : "none (unsigned build)"))
"""
        changes.append("build.gradle: 릴리스 서명 블록 추가")
    write(path, text)


def main() -> int:
    if not ANDROID.exists():
        print("android/ 가 없습니다. 먼저 npx cap add android 를 실행하세요.", file=sys.stderr)
        return 1

    import os

    version_name = os.environ.get("APP_VERSION_NAME", "").strip() or str(package_value("version", "1.0.0"))
    version_code = os.environ.get("APP_VERSION_CODE", "").strip() or str(package_value("androidVersionCode", 1))

    copy_native()
    patch_manifest()
    patch_file_paths()
    patch_strings()
    patch_gradle(version_name, version_code)

    print("patch-android: 완료")
    for c in changes:
        print(" -", c)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
