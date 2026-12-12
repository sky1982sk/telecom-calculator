/* 유료 부가서비스 경보 — 앱 화면 (v1.0.3)
 * ---------------------------------------------------------------------------
 *   · Capacitor 화면(www/)을 띄우고 PaidGuard 플러그인을 등록합니다.
 *   · 유료 문자를 찾아 열리면 잠금화면에서도 화면이 켜지고(showWhenLocked/turnScreenOn),
 *     어느 감지(alert_id)로 열렸는지 앱 화면(JS)에 남겨 빨간 경보를 바로 띄웁니다.
 *   · 주간 점검 알림을 눌러 들어왔는지도 같은 방식으로 남깁니다.
 *
 * scripts/patch-android.py 가 android/app/src/main/java/com/ajtelecom/paidguard/
 * 로 복사합니다.
 */
package com.ajtelecom.paidguard;

import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowManager;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    /** 감지 알림(alert_id)으로 열렸는지 앱 화면이 한 번만 읽어 갈 키. */
    static final String KEY_ALERT_PENDING = "alert_pending_id";

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(PaidGuardPlugin.class);
        super.onCreate(savedInstanceState);
        try {
            AlertNotifier.ensureChannels(getApplicationContext());
            if (DetectionStore.weeklyOn(getApplicationContext())) {
                WeeklyCheckScheduler.schedule(getApplicationContext());
            }
            wakeForAlert();
            handleIntent(getIntent());
        } catch (Throwable ignored) { }
    }

    @Override
    public void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        try {
            wakeForAlert();
        } catch (Throwable ignored) { }
        handleIntent(intent);
    }

    @Override
    public void onResume() {
        super.onResume();
        try {
            // 잠금화면 위에서도 보이게 (매니페스트 showWhenLocked/turnScreenOn 과 함께)
            wakeForAlert();
        } catch (Throwable ignored) { }
    }

    /** 잠금화면·화면 꺼짐 상태에서도 경보 화면이 바로 보이도록 합니다. */
    private void wakeForAlert() {
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true);
            setTurnScreenOn(true);
        } else {
            getWindow().addFlags(
                WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED
                | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);
        }
    }

    /**
     * 감지 알림(alert_id)·주간 점검 알림으로 들어왔는지 앱 화면에 남깁니다.
     * 앱 화면(app.js)은 consumeAlertRequest / consumeCheckRequest 로 한 번만 읽어 갑니다.
     */
    private void handleIntent(Intent intent) {
        if (intent == null) return;
        try {
            String alertId = intent.getStringExtra("alert_id");
            if (alertId != null && !alertId.isEmpty()) {
                DetectionStore.prefs(this).edit().putString(KEY_ALERT_PENDING, alertId).apply();
                intent.removeExtra("alert_id");
            }
            if (intent.getBooleanExtra("open_check", false)) {
                DetectionStore.prefs(this).edit().putBoolean("open_check_pending", true).apply();
                intent.removeExtra("open_check");
            }
        } catch (Throwable ignored) { }
    }
}
