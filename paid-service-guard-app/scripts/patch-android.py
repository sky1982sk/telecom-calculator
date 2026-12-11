#!/usr/bin/env python3
"""`npx cap add android` 로 만들어진 안드로이드 프로젝트를 '유료 부가서비스 경보' 앱으로 다듬는다.

`cap add android` + `cap sync android` 직후에 실행한다(로컬 빌드·CI 공통).

하는 일
  1) AndroidManifest.xml
       · 알림 표시(POST_NOTIFICATIONS), 부팅 시 재예약(RECEIVE_BOOT_COMPLETED), 진동 권한
       · NotificationListenerService 등록(BIND_NOTIFICATION_LISTENER_SERVICE)
       · WeeklyCheckReceiver / BootReceiver 등록
       · AdMob APPLICATION_ID meta-data
  2) strings.xml 에 admob_app_id
  3) res/drawable/ic_stat_guard.xml (알림 작은 아이콘)
  4) 네이티브 자바 파일 복사 + MainActivity 에서 플러그인 등록
  5) scripts/android/res/raw/siren.wav → app/src/main/res/raw/ (경보 사이렌 소리)
  6) app/build.gradle 의 versionCode / versionName 과 릴리스 서명 설정

환경변수
  ADMOB_APP_ID        AdMob 앱 ID (없으면 Google 공식 테스트 앱 ID)
  APP_VERSION_NAME    versionName (없으면 package.json 의 version)
  APP_VERSION_CODE    versionCode (없으면 package.json 의 androidVersionCode)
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

APP_ID = "com.ajtelecom.paidguard"
PLUGIN_CLASS = "PaidGuardPlugin"

JAVA_FILES = [
    "PaidGuardPlugin.java",
    "PaidNotificationListener.java",
    "DetectionStore.java",
    "AlertNotifier.java",
    "WeeklyCheckScheduler.java",
    "WeeklyCheckReceiver.java",
    "BootReceiver.java",
]

TEST_ADMOB_APP_ID = "ca-app-pub-3940256099942544~3347511713"  # Google 공식 테스트 앱 ID
PUBLISHED_ADMOB_APP_ID = ""   # 실제 ID 가 나오면 여기 또는 저장소 Secret(ADMOB_APP_ID)

changes: list[str] = []


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def patch_strings(app_id: str) -> None:
    path = MAIN / "res" / "values" / "strings.xml"
    text = read(path)
    line = f'    <string name="admob_app_id">{app_id}</string>'
    if 'name="admob_app_id"' in text:
        text = re.sub(r'<string name="admob_app_id">.*?</string>', line.strip(), text, flags=re.S)
    else:
        text = text.replace("</resources>", line + "\n</resources>")
    write(path, text)
    changes.append(f"strings.xml: admob_app_id = {app_id}")


def add_permissions(text: str) -> str:
    perms = [
        "android.permission.POST_NOTIFICATIONS",
        "android.permission.RECEIVE_BOOT_COMPLETED",
        "android.permission.VIBRATE",
    ]
    missing = [p for p in perms if f'android:name="{p}"' not in text]
    if not missing:
        return text
    m = re.search(r"<manifest[^>]*>", text)
    if not m:
        raise SystemExit("AndroidManifest.xml 에 <manifest> 가 없습니다.")
    block = "".join(f'\n    <uses-permission android:name="{p}" />' for p in missing)
    changes.append("AndroidManifest.xml: 권한 추가 " + ", ".join(missing))
    return text[: m.end()] + block + text[m.end():]


def add_admob_meta(text: str) -> str:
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
    return text


def add_components(text: str) -> str:
    if "PaidNotificationListener" in text and "WeeklyCheckReceiver" in text:
        return text
    m = re.search(r"(?m)^([ \t]*)</application>", text)
    if not m:
        raise SystemExit("AndroidManifest.xml 에 </application> 이 없습니다.")
    indent = m.group(1) + "    "
    block = (
        f'{indent}<!-- 유료 부가서비스 경보: 알림 접근 서비스 -->\n'
        f'{indent}<service\n'
        f'{indent}    android:name=".PaidNotificationListener"\n'
        f'{indent}    android:label="유료 부가서비스 경보"\n'
        f'{indent}    android:exported="true"\n'
        f'{indent}    android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE">\n'
        f'{indent}    <intent-filter>\n'
        f'{indent}        <action android:name="android.service.notification.NotificationListenerService" />\n'
        f'{indent}    </intent-filter>\n'
        f'{indent}</service>\n'
        f'{indent}<!-- 주 1회 안심 점검 알람 -->\n'
        f'{indent}<receiver\n'
        f'{indent}    android:name=".WeeklyCheckReceiver"\n'
        f'{indent}    android:exported="false" />\n'
        f'{indent}<!-- 휴대폰 재부팅·앱 업데이트 후 주간 알람 다시 예약 -->\n'
        f'{indent}<receiver\n'
        f'{indent}    android:name=".BootReceiver"\n'
        f'{indent}    android:exported="true">\n'
        f'{indent}    <intent-filter>\n'
        f'{indent}        <action android:name="android.intent.action.BOOT_COMPLETED" />\n'
        f'{indent}        <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />\n'
        f'{indent}    </intent-filter>\n'
        f'{indent}</receiver>\n'
    )
    changes.append("AndroidManifest.xml: 알림 접근 서비스·주간 점검 수신기 등록")
    return text[: m.start()] + block + text[m.start():]


def patch_manifest() -> None:
    path = MAIN / "AndroidManifest.xml"
    text = read(path)
    text = add_permissions(text)
    text = add_admob_meta(text)
    text = add_components(text)
    write(path, text)


def write_small_icon() -> None:
    """알림 작은 아이콘(흰색 실루엣) — 방패 테두리 + 느낌표."""
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    android:width="24dp"\n'
        '    android:height="24dp"\n'
        '    android:viewportWidth="24"\n'
        '    android:viewportHeight="24"\n'
        '    android:tint="#FFFFFF">\n'
        '    <path\n'
        '        android:fillColor="#00000000"\n'
        '        android:strokeColor="#FFFFFFFF"\n'
        '        android:strokeWidth="1.7"\n'
        '        android:pathData="M12,2.6L19.4,5.4V11.2C19.4,15.7 16.3,18.9 12,20.4C7.7,18.9 4.6,15.7 4.6,11.2V5.4L12,2.6Z" />\n'
        '    <path\n'
        '        android:fillColor="#FFFFFFFF"\n'
        '        android:pathData="M11.1,7.4h1.8v6.2h-1.8z" />\n'
        '    <path\n'
        '        android:fillColor="#FFFFFFFF"\n'
        '        android:pathData="M12,16.6m-1.1,0a1.1,1.1 0,1 1,2.2 0a1.1,1.1 0,1 1,-2.2 0" />\n'
        '</vector>\n'
    )
    write(MAIN / "res" / "drawable" / "ic_stat_guard.xml", xml)
    changes.append("res/drawable/ic_stat_guard.xml: 알림 아이콘 생성")


def install_native_code() -> None:
    java_dir = MAIN / "java" / Path(*APP_ID.split("."))
    java_dir.mkdir(parents=True, exist_ok=True)

    for name in JAVA_FILES:
        src = ROOT / "scripts" / "android" / name
        if not src.exists():
            raise SystemExit(f"자바 원본이 없습니다: {src}")
        shutil.copyfile(src, java_dir / name)
    changes.append("native: " + ", ".join(JAVA_FILES) + " 복사")

    main_activity = java_dir / "MainActivity.java"
    write(
        main_activity,
        f"package {APP_ID};\n\n"
        "import android.content.Intent;\n"
        "import android.os.Bundle;\n\n"
        "import com.getcapacitor.BridgeActivity;\n\n"
        "public class MainActivity extends BridgeActivity {\n"
        "    @Override\n"
        "    public void onCreate(Bundle savedInstanceState) {\n"
        f"        registerPlugin({PLUGIN_CLASS}.class);\n"
        "        super.onCreate(savedInstanceState);\n"
        "        try {\n"
        "            AlertNotifier.ensureChannels(getApplicationContext());\n"
        "            if (DetectionStore.weeklyOn(getApplicationContext())) {\n"
        "                WeeklyCheckScheduler.schedule(getApplicationContext());\n"
        "            }\n"
        "            handleIntent(getIntent());\n"
        "        } catch (Throwable ignored) { }\n"
        "    }\n\n"
        "    @Override\n"
        "    public void onNewIntent(Intent intent) {\n"
        "        super.onNewIntent(intent);\n"
        "        setIntent(intent);\n"
        "        handleIntent(intent);\n"
        "    }\n\n"
        "    /** 주간 점검 알림을 눌러 들어왔으면 앱 화면에 점검을 열어 달라고 표시해 둔다. */\n"
        "    private void handleIntent(Intent intent) {\n"
        "        if (intent == null) return;\n"
        "        try {\n"
        "            if (intent.getBooleanExtra(\"open_check\", false)) {\n"
        "                DetectionStore.prefs(this).edit().putBoolean(\"open_check_pending\", true).apply();\n"
        "                intent.removeExtra(\"open_check\");\n"
        "            }\n"
        "        } catch (Throwable ignored) { }\n"
        "    }\n"
        "}\n",
    )
    changes.append(f"native: MainActivity.java 에 {PLUGIN_CLASS} 등록")


def install_res_raw() -> None:
    """scripts/android/res/raw/ 의 소리 파일을 앱 res/raw/ 로 복사한다."""
    src_dir = ROOT / "scripts" / "android" / "res" / "raw"
    if not src_dir.exists():
        raise SystemExit(
            f"경보음 폴더가 없습니다: {src_dir}\n"
            "  먼저 `python3 scripts/make-siren.py` 로 siren.wav 를 만드세요."
        )
    files = sorted(p for p in src_dir.iterdir() if p.is_file())
    if not files:
        raise SystemExit(f"경보음 파일이 없습니다: {src_dir}")
    dst_dir = MAIN / "res" / "raw"
    dst_dir.mkdir(parents=True, exist_ok=True)
    for p in files:
        shutil.copyfile(p, dst_dir / p.name)
    changes.append("res/raw: " + ", ".join(p.name for p in files) + " 복사")


def package_version() -> str:
    try:
        return json.loads(read(ROOT / "package.json")).get("version", "1.0.0")
    except Exception:
        return "1.0.0"


def package_version_code() -> str:
    try:
        return str(int(json.loads(read(ROOT / "package.json")).get("androidVersionCode", 1)))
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

    if "paid-service-guard: skip release lint" not in text:
        text += "\n/* paid-service-guard: skip release lint (4GB 환경에서 lint 가 메모리로 죽는 문제 회피) */\n"
        text += """android {
    lint {
        checkReleaseBuilds false
        abortOnError false
    }
}
"""
        changes.append("build.gradle: 릴리스 lint 검사 생략(빌드 메모리 보호)")

    if "paid-service-guard: release signing" not in text:
        text += "\n/* paid-service-guard: release signing (scripts/patch-android.py) */\n"
        text += """def pgKeystorePath = System.getenv("KEYSTORE_FILE") ?: ""
def pgHasKeystore = pgKeystorePath && file(pgKeystorePath).exists()
android {
    if (pgHasKeystore) {
        signingConfigs {
            release {
                storeFile file(pgKeystorePath)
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
logger.lifecycle("paid-service-guard: release signing = " + (pgHasKeystore ? pgKeystorePath : "none (unsigned build)"))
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
    write_small_icon()
    install_res_raw()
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
