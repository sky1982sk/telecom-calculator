#!/usr/bin/env python3
"""`npx cap add android` 로 만들어진 안드로이드 프로젝트를 '어르신 연락처 안전금고' 용으로 다듬는다.

GitHub Actions(와 로컬)에서 `cap add android` + `cap sync android` 직후에 실행한다.

하는 일
  1) 주소록 권한(READ_CONTACTS·WRITE_CONTACTS)과 주간 점검 알림 권한
     (POST_NOTIFICATIONS·RECEIVE_BOOT_COMPLETED)을 AndroidManifest.xml 에 넣는다.
  2) AdMob 앱 ID(admob_app_id)를 strings.xml 에, APPLICATION_ID meta-data 를 매니페스트에 넣는다.
  3) 백업 파일 공유용 FileProvider(authority `${applicationId}.fileprovider`)와
     res/xml/file_paths.xml 을 추가한다.
  4) 네이티브 플러그인·알람 수신기·부팅 수신기 Java 를 app/src/main/java/... 로 복사하고,
     MainActivity.java 에서 registerPlugin 하도록 만든다. 주간 점검 receiver 2개를 매니페스트에 넣는다.
  5) app/build.gradle 의 versionCode / versionName 을 package.json(또는 환경변수) 값으로 맞추고
     KEYSTORE_FILE 이 있으면 릴리스 서명 설정을 넣는다.

환경변수
  ADMOB_APP_ID        AdMob 앱 ID (없으면 Google 공식 테스트 앱 ID)
  APP_VERSION_NAME    versionName (없으면 package.json 의 version)
  APP_VERSION_CODE    versionCode (없으면 package.json 의 androidVersionCode, 그것도 없으면 1)
  KEYSTORE_FILE / KEYSTORE_PASSWORD / KEY_ALIAS / KEY_PASSWORD   릴리스 서명
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID = ROOT / "android"
MAIN = ANDROID / "app" / "src" / "main"

APP_ID = "com.ajtelecom.contactvault"
PLUGIN_CLASS = "ContactVaultPlugin"

TEST_ADMOB_APP_ID = "ca-app-pub-3940256099942544~3347511713"  # Google 공식 테스트 앱 ID
# 이 앱은 아직 AdMob 콘솔에 새 앱으로 등록하지 않았다(통신비 계산기 계정과 별개 앱).
# 실제 ID 가 발급되면 아래 값을 바꾸거나 저장소 Secret(ADMOB_APP_ID)으로 넘긴다.
PUBLISHED_ADMOB_APP_ID = ""

changes: list[str] = []


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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

    # 1) 권한
    perms = [
        "android.permission.READ_CONTACTS",
        "android.permission.WRITE_CONTACTS",
        "android.permission.POST_NOTIFICATIONS",   # Android 13+ 알림 표시
        "android.permission.RECEIVE_BOOT_COMPLETED",  # 재부팅 후 주간 알람 재예약
    ]
    missing = [p for p in perms if f'android:name="{p}"' not in text]
    if missing:
        m = re.search(r"<manifest[^>]*>", text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 <manifest> 가 없습니다.")
        block = "".join(f'\n    <uses-permission android:name="{p}" />' for p in missing)
        text = text[: m.end()] + block + text[m.end():]
        changes.append(f"AndroidManifest.xml: 권한 추가 {', '.join(missing)}")

    # 2) AdMob APPLICATION_ID meta-data
    name = "com.google.android.gms.ads.APPLICATION_ID"
    if name in text:
        text = re.sub(
            r'<meta-data\s+android:name="com\.google\.android\.gms\.ads\.APPLICATION_ID".*?/>',
            '<meta-data\n            android:name="com.google.android.gms.ads.APPLICATION_ID"\n'
            '            android:value="@string/admob_app_id" />',
            text,
            flags=re.S,
        )
    else:
        m = re.search(r"(?m)^([ \t]*)</application>", text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 </application> 이 없습니다.")
        indent = m.group(1) + "    "
        block = (
            f"{indent}<meta-data\n"
            f'{indent}    android:name="{name}"\n'
            f'{indent}    android:value="@string/admob_app_id" />\n'
        )
        text = text[: m.start()] + block + text[m.start():]
    changes.append("AndroidManifest.xml: AdMob APPLICATION_ID meta-data 적용")

    # 3) FileProvider (백업 파일을 카카오톡 등으로 보낼 때 필요)
    if "fileprovider" not in text:
        m = re.search(r"(?m)^([ \t]*)</application>", text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 </application> 이 없습니다.")
        indent = m.group(1) + "    "
        provider = (
            f'{indent}<provider\n'
            f'{indent}    android:name="androidx.core.content.FileProvider"\n'
            f'{indent}    android:authorities="${{applicationId}}.fileprovider"\n'
            f'{indent}    android:exported="false"\n'
            f'{indent}    android:grantUriPermissions="true">\n'
            f'{indent}    <meta-data\n'
            f'{indent}        android:name="android.support.FILE_PROVIDER_PATHS"\n'
            f'{indent}        android:resource="@xml/file_paths" />\n'
            f'{indent}</provider>\n'
        )
        text = text[: m.start()] + provider + text[m.start():]
        changes.append("AndroidManifest.xml: FileProvider 추가")

    write(path, text)

    # 3-1) 주간 안전 점검 알람 receiver (일요일 오전 10시)
    if "WeeklyCheckReceiver" not in text:
        m = re.search(r"(?m)^([ \t]*)</application>", text)
        if not m:
            raise SystemExit("AndroidManifest.xml 에 </application> 이 없습니다.")
        indent = m.group(1) + "    "
        block = (
            f'{indent}<!-- 주간 안전 점검 알람(매주 일요일 오전 10시) -->\n'
            f'{indent}<receiver android:name=".WeeklyCheckReceiver" android:exported="false" />\n'
            f'{indent}<!-- 재부팅·앱 업데이트 후 주간 알람 다시 예약 -->\n'
            f'{indent}<receiver android:name=".BootReceiver" android:exported="true">\n'
            f'{indent}    <intent-filter>\n'
            f'{indent}        <action android:name="android.intent.action.BOOT_COMPLETED" />\n'
            f'{indent}        <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />\n'
            f'{indent}    </intent-filter>\n'
            f'{indent}</receiver>\n'
        )
        text = text[: m.start()] + block + text[m.start():]
        changes.append("AndroidManifest.xml: 주간 점검 receiver 2개 추가")
    write(path, text)

    # 4) file_paths.xml
    paths_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<paths xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <cache-path name="backup" path="backup/" />\n'
        '    <cache-path name="cache" path="." />\n'
        '</paths>\n'
    )
    write(MAIN / "res" / "xml" / "file_paths.xml", paths_xml)
    changes.append("res/xml/file_paths.xml: 생성(cache/backup)")


def install_native_code() -> None:
    java_dir = MAIN / "java" / Path(*APP_ID.split("."))
    java_dir.mkdir(parents=True, exist_ok=True)

    src = ROOT / "scripts" / "android" / f"{PLUGIN_CLASS}.java"
    if not src.exists():
        raise SystemExit(f"플러그인 원본이 없습니다: {src}")
    shutil.copyfile(src, java_dir / f"{PLUGIN_CLASS}.java")
    changes.append(f"native: {PLUGIN_CLASS}.java 복사")

    main_activity = java_dir / "MainActivity.java"
    activity_src = ROOT / "scripts" / "android" / "MainActivity.java"
    if activity_src.exists():
        # 뒤로가기 처리(OnBackPressedCallback + 웹 확인)와 알림 진입 처리가 들어 있는 원본을 그대로 쓴다
        shutil.copyfile(activity_src, main_activity)
        changes.append("native: MainActivity.java 복사(뒤로가기·알림 진입 처리 포함)")
    else:
        activity_java = (
            f"package {APP_ID};\n\n"
            "import android.os.Bundle;\n\n"
            "import com.getcapacitor.BridgeActivity;\n\n"
            f"public class MainActivity extends BridgeActivity {{\n"
            "    @Override\n"
            "    public void onCreate(Bundle savedInstanceState) {\n"
            f"        registerPlugin({PLUGIN_CLASS}.class);\n"
            "        super.onCreate(savedInstanceState);\n"
            "    }\n"
            "}\n"
        )
        write(main_activity, activity_java)
        changes.append(f"native: MainActivity.java 에 {PLUGIN_CLASS} 등록")

    # 주간 점검 알람·알림에 쓰는 파일들
    for extra in (
        "VaultPrefs.java",
        "VaultNotifier.java",
        "WeeklyCheckScheduler.java",
        "WeeklyCheckReceiver.java",
        "BootReceiver.java",
    ):
        extra_src = ROOT / "scripts" / "android" / extra
        if extra_src.exists():
            shutil.copyfile(extra_src, java_dir / extra)
            changes.append(f"native: {extra} 복사")

    # 알림 작은 아이콘(흰 방패+체크)
    icon_src = ROOT / "scripts" / "android" / "ic_stat_vault.xml"
    if icon_src.exists():
        icon_dir = MAIN / "res" / "drawable"
        icon_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(icon_src, icon_dir / "ic_stat_vault.xml")
        changes.append("res/drawable/ic_stat_vault.xml: 알림 아이콘 복사")


def package_version() -> str:
    try:
        return json.loads(read(ROOT / "package.json")).get("version", "1.0.0")
    except Exception:
        return "1.0.0"


def package_version_code() -> str:
    """package.json 의 androidVersionCode(정수). 없으면 1."""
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

    if "contact-vault: release signing" not in text:
        text += "\n/* contact-vault: release signing (scripts/patch-android.py 가 추가) */\n"
        text += """
def cvKeystorePath = System.getenv("KEYSTORE_FILE") ?: ""
def cvHasKeystore = cvKeystorePath && file(cvKeystorePath).exists()
android {
    if (cvHasKeystore) {
        signingConfigs {
            release {
                storeFile file(cvKeystorePath)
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
logger.lifecycle("contact-vault: release signing = " + (cvHasKeystore ? cvKeystorePath : "none (unsigned build)"))
"""
        changes.append("build.gradle: 릴리스 서명 블록 추가")
    write(path, text)


def main() -> int:
    if not ANDROID.exists():
        print("android/ 가 없습니다. 먼저 npx cap add android 를 실행하세요.", file=sys.stderr)
        return 1

    app_id = (
        os.environ.get("ADMOB_APP_ID", "").strip()
        or PUBLISHED_ADMOB_APP_ID
        or TEST_ADMOB_APP_ID
    )
    version_name = os.environ.get("APP_VERSION_NAME", "").strip() or package_version()
    version_code = os.environ.get("APP_VERSION_CODE", "").strip() or package_version_code()

    patch_strings(app_id)
    patch_manifest()
    install_native_code()
    patch_gradle(version_name, version_code)

    print("patch-android: 완료")
    for c in changes:
        print(" -", c)
    if app_id == TEST_ADMOB_APP_ID:
        print(" ! AdMob 은 Google 공식 테스트 ID 로 빌드합니다(실제 광고 아님).")
    else:
        print(f" · AdMob 앱 ID: {app_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
