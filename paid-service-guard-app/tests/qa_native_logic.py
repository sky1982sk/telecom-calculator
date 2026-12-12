#! /usr/bin/env python3
"""앱에 실제로 들어간 자바 코드(컴파일된 클래스)의 '알림 판별 규칙'과
매니페스트·네이티브 경보 배선을 그대로 확인하는 점검.

에뮬레이터(/dev/kvm 없음)를 돌릴 수 없어,
  1) AndroidManifest.xml 과 네이티브 소스에 v1.0.3 요구사항(문자 화이트리스트·
     전체 화면 인텐트·다른 앱 위에 표시·잠금화면 표시) 이 들어갔는지 확인하고,
  2) 알림 문구 → 감지 여부를 결정하는 순수 함수(PaidNotificationListener.isSmsApp /
matchKeyword / DetectionStore.pickName / signature)를 android.jar 를 클래스패스에 두고
     자바 리플렉션으로 호출한다.
(안드로이드 API 를 부르지 않는 정적 함수라 JVM 에서 그대로 실행된다)

    python3 tests/qa_native_logic.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID_JAR = Path("/workspace/tmp/tc/android-sdk/platforms/android-36/android.jar")
JAVA = Path("/workspace/tmp/tc/jdk-21.0.13.1+2/bin/java")
JAVAC = Path("/workspace/tmp/tc/jdk-21.0.13.1+2/bin/javac")
CLASSES = ROOT / "android/app/build/intermediates/javac/release/compileReleaseJavaWithJavac/classes"

JAVA_SRC = r"""
import java.lang.reflect.Method;

public class LogicCheck {
    static int fails = 0;
    static StringBuilder log = new StringBuilder();

    static Object call(Class<?> cls, String name, Class<?>[] types, Object... args) throws Exception {
        Method m = cls.getDeclaredMethod(name, types);
        m.setAccessible(true);
        return m.invoke(null, args);
    }

    static void eq(Object got, Object want, String label) {
        boolean ok = (want == null) ? got == null : want.equals(got);
        if (!ok) fails++;
        log.append(ok ? "OK   " : "FAIL ").append(label)
           .append("  → ").append(got == null ? "null" : got.toString()).append("\n");
    }

    public static void main(String[] args) throws Exception {
        Class<?> listener = Class.forName("com.ajtelecom.paidguard.PaidNotificationListener");
        Class<?> store = Class.forName("com.ajtelecom.paidguard.DetectionStore");

        // ── 문자(SMS) 앱 화이트리스트 (v1.0.3) ─────────────────
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.samsung.android.messaging"), true, "화이트리스트: 삼성 메시지");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.google.android.apps.messaging"), true, "화이트리스트: 구글 메시지");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.android.mms"), true, "화이트리스트: 기본 문자");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.android.messaging"), true, "화이트리스트: 안드로이드 메시징");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.lge.message"), true, "화이트리스트: LG 메시지");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.kakao.talk"), false, "카카오톡은 읽지 않음");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.google.android.gm"), false, "Gmail 은 읽지 않음");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.ajtelecom.paidguard"), false, "내 앱 알림은 읽지 않음");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                "com.android.systemui"), false, "시스템 알림은 읽지 않음");
        eq(call(listener, "isSmsApp", new Class[]{String.class},
                (String) null), false, "패키지 없음 → 무시");

        // ── 키워드 판별 ──────────────────────────────────────────
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "유튜브 제휴 OO안심 서비스 가입완료\n월 5,500원 정기결제"), "가입완료", "가입완료 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "SKT 소액결제 승인 19,800원"), "소액결제", "소액결제 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "T월드 [부가서비스] 지니뮤직 스마트음악"), "부가서비스", "부가서비스 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "넷플릭스 월정액 13,500원"), "월정액", "월정액 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "유튜브 프리미엄 구독이 시작되었습니다"), "구독", "구독 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "유료 전환 안내"), "유료전환", "유료전환 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "가입 완료되었습니다"), "가입완료", "가입 완료(띄어쓰기) 감지");

        // 결제 단독은 경보하지 않는다(카드·은행 알림 소음 방지)
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "카드 결제가 완료되었습니다. 12,000원"), null, "결제 단독 → 감지 안 함");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "자동결제 예정 금액 9,900원"), "결제", "자동결제 → 결제 감지");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "정기결제 승인 9,900원"), "정기결제", "정기결제 감지");

        // 관계없는 알림
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "엄마가 카톡을 보냈어요"), null, "일반 알림 → 감지 안 함");
        eq(call(listener, "matchKeyword", new Class[]{String.class},
                "택배가 도착했습니다"), null, "택배 알림 → 감지 안 함");

        // ── 서비스 이름 고르기 ──────────────────────────────────
        eq(call(store, "pickName", new Class[]{String.class, String.class},
                "[Web발신]", "[Web발신]\n유튜브 제휴 OO안심 서비스 가입완료\n월 5,500원 정기결제 · 첫 달 무료"),
           "유튜브 제휴 OO안심 서비스", "이름: 유튜브 제휴");
        eq(call(store, "pickName", new Class[]{String.class, String.class},
                "[부가서비스] 가입완료", "T월드 [부가서비스]\n지니뮤직 스마트음악 가입완료\n월 4,900원"),
           "지니뮤직 스마트음악", "이름: 지니뮤직");
        eq(call(store, "pickName", new Class[]{String.class, String.class},
                "SKT 소액결제 안내", "SKT 소액결제 승인\n19,800원 · OO게임 아이템"),
           "SKT 소액결제", "이름: SKT 소액결제");

        // ── 정상 등록 서명 ──────────────────────────────────────
        String sig1 = (String) call(listener, "signature", new Class[]{String.class, String.class},
                "com.android.mms", "유튜브 제휴 OO안심 서비스");
        String sig2 = (String) call(listener, "signature", new Class[]{String.class, String.class},
                "com.android.mms", "유튜브 제휴  OO안심 서비스!!");
        eq(sig1.equals(sig2), true, "같은 서비스 → 같은 서명(정상 등록 유지)");
        eq(sig1.startsWith("com.android.mms|"), true, "서명에 앱 포함");

        // ── 공백 정리 ───────────────────────────────────────────
        eq(call(store, "normalize", new Class[]{String.class}, "  a   b \n c "), "a b c", "공백 정리");

        System.out.print(log.toString());
        System.out.println(fails == 0 ? "\n통과" : "\n실패 " + fails + "개");
        System.exit(fails == 0 ? 0 : 1);
    }
}
"""


def static_checks() -> list[str]:
    """매니페스트·네이티브 소스에 v1.0.3 배선이 들어갔는지 확인한다."""
    results: list[str] = []

    def ck(cond: bool, label: str, got: str = "") -> None:
        results.append(("OK   " if cond else "FAIL ") + label + (f"  ({got})" if got else ""))

    manifest_path = ROOT / "android/app/src/main/AndroidManifest.xml"
    manifest = manifest_path.read_text(encoding="utf-8") if manifest_path.exists() else ""
    ck('android.permission.USE_FULL_SCREEN_INTENT' in manifest, "매니페스트: 전체 화면 인텐트 권한")
    ck('android.permission.SYSTEM_ALERT_WINDOW' in manifest, "매니페스트: 다른 앱 위에 표시 권한")
    ck('android:showWhenLocked="true"' in manifest, "매니페스트: 잠금화면에서 표시")
    ck('android:turnScreenOn="true"' in manifest, "매니페스트: 화면 켜기")

    listener = (ROOT / "scripts/android/PaidNotificationListener.java").read_text(encoding="utf-8")
    ck("SMS_PACKAGES" in listener and "SKIP_PACKAGES" not in listener, "문자 화이트리스트로 교체(블랙리스트 제거)")
    ck("com.kakao.talk" not in listener, "카카오톡은 화이트리스트에 없음")
    ck("AlertNotifier.raiseAlert" in listener, "감지 즉시 경보(raiseAlert) 호출")

    notifier = (ROOT / "scripts/android/AlertNotifier.java").read_text(encoding="utf-8")
    ck("setFullScreenIntent" in notifier, "알림에 전체 화면 인텐트 적용")
    ck("SirenPlayer.play" in notifier, "감지 순간 네이티브 사이렌")
    ck("Settings.canDrawOverlays" in notifier, "오버레이 권한 확인 후 화면 열기")

    activity = (ROOT / "scripts/android/MainActivity.java").read_text(encoding="utf-8")
    ck("alert_pending_id" in activity or "KEY_ALERT_PENDING" in activity, "alert_id 를 앱 화면으로 전달")
    ck("setShowWhenLocked" in activity or "FLAG_SHOW_WHEN_LOCKED" in activity, "MainActivity 잠금화면 표시")

    siren = (ROOT / "scripts/android/SirenPlayer.java").read_text(encoding="utf-8")
    ck("DEDUPE_MS" in siren and "SAME_ALERT_MS" in siren, "사이렌 중복 방지(4초·같은 감지 30초)")
    ck("MAX_MS = 3000" in siren, "사이렌 3초 자동 정지")

    plugin = (ROOT / "scripts/android/PaidGuardPlugin.java").read_text(encoding="utf-8")
    ck("openOverlaySettings" in plugin, "오버레이 권한 설정 열기 브릿지")
    ck("openFullScreenIntentSettings" in plugin, "전체 화면 알림 설정 열기 브릿지")
    ck("consumeAlertRequest" in plugin, "감지 알림으로 열렸는지 알려 주는 브릿지")
    ck("canDrawOverlays(ctx)" in plugin and 'r.put("overlay"' in plugin, "getStatus 에 오버레이 상태 포함")
    ck("canUseFullScreenIntent(ctx)" in plugin and 'r.put("fullScreen"' in plugin, "getStatus 에 전체 화면 알림 상태 포함")

    return results


def main() -> int:
    fails_static = 0
    for line in static_checks():
        print(line)
        if line.startswith("FAIL"):
            fails_static += 1
    print()

    if not CLASSES.exists():
        print(f"컴파일된 클래스가 없습니다: {CLASSES}\n먼저 릴리스 빌드를 실행하세요.", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "LogicCheck.java"
        src.write_text(JAVA_SRC, encoding="utf-8")
        cp = f"{CLASSES}:{ANDROID_JAR}:{tmp}"
        r = subprocess.run([str(JAVAC), "-cp", cp, "-d", tmp, str(src)], capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout, r.stderr, file=sys.stderr)
            return 1
        r = subprocess.run([str(JAVA), "-cp", cp, "LogicCheck"], capture_output=True, text=True)
        print(r.stdout.rstrip())
        if r.returncode != 0:
            print(r.stderr.rstrip(), file=sys.stderr)
    if fails_static:
        print(f"매니페스트·배선 점검 실패 {fails_static}개", file=sys.stderr)
        return 1
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
