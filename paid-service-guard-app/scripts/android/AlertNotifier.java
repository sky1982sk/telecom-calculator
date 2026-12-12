/* 유료 부가서비스 경보 — 경보 띄우기 (v1.0.3)
 * ---------------------------------------------------------------------------
 *   · 유료 문자를 찾으면 '그 자리에서' 세 가지를 합니다.
 *       1) 네이티브 사이렌(SirenPlayer)을 바로 울립니다 — 화면이 아직 안 떠도 소리는 납니다.
 *       2) 전체 화면 인텐트(full-screen intent)가 붙은 경보 알림을 띄웁니다 — 잠금화면에서도 뜹니다.
 *       3) '다른 앱 위에 표시' 권한이 있으면 빨간 경보 화면(MainActivity)을 바로 엽니다.
 *   · 매주 한 번 '이번 주 안심 점검' 알림을 띄웁니다.
 *
 * 안드로이드 8+ 는 알림 소리·진동을 '채널' 단위로 정하고, 한 번 만든 채널의
 * 소리·진동은 앱이 나중에 바꿀 수 없습니다. 그래서 앱 설정(소리/진동) 조합마다
 * 채널을 미리 만들어 두고, 알릴 때 맞는 채널을 골라 씁니다.
 */
package com.ajtelecom.paidguard;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.os.Build;
import android.provider.Settings;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

import org.json.JSONObject;

public final class AlertNotifier {

    public static final String CH_ALERT = "paid_alert";             // 소리 + 진동
    public static final String CH_ALERT_SOUND = "paid_alert_sound"; // 소리만
    public static final String CH_ALERT_VIB = "paid_alert_vibrate"; // 진동만
    public static final String CH_ALERT_SILENT = "paid_alert_silent"; // 무음
    public static final String CH_WEEKLY = "weekly_check";

    private static final int REQ_ALERT = 1001;
    private static final int REQ_ALERT_FULL = 1003;
    private static final int REQ_WEEKLY = 1002;
    private static final long[] VIBRATION = new long[] { 0, 320, 130, 320, 130, 560 };

    private AlertNotifier() {}

    public static void ensureChannels(Context c) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;

        createAlertChannel(nm, CH_ALERT, "유료 서비스 경보", true, true);
        createAlertChannel(nm, CH_ALERT_SOUND, "유료 서비스 경보 (소리만)", true, false);
        createAlertChannel(nm, CH_ALERT_VIB, "유료 서비스 경보 (진동만)", false, true);
        createAlertChannel(nm, CH_ALERT_SILENT, "유료 서비스 경보 (무음)", false, false);

        NotificationChannel weekly = new NotificationChannel(
            CH_WEEKLY, "주 1회 안전 점검", NotificationManager.IMPORTANCE_DEFAULT);
        weekly.setDescription("매주 일요일 오전 10시에 이번 주 유료 부가서비스 가입을 점검하도록 알려 드려요.");
        nm.createNotificationChannel(weekly);
    }

    private static void createAlertChannel(
            NotificationManager nm, String id, String name, boolean sound, boolean vibrate) {
        NotificationChannel ch = new NotificationChannel(id, name, NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("모르는 유료 부가서비스·소액결제가 가입되면 알려 드리는 경보입니다.");
        ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        if (sound) {
            AudioAttributes attrs = new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build();
            ch.setSound(Settings.System.DEFAULT_NOTIFICATION_URI, attrs);
        } else {
            ch.setSound(null, null);
        }
        ch.enableVibration(vibrate);
        ch.setVibrationPattern(VIBRATION);
        nm.createNotificationChannel(ch);
    }

    /**
     * 지금 설정(소리·진동)과 폰 벨소리 모드에 맞는 경보 채널.
     * 폰이 무음이면 소리·진동 없는 채널, 진동이면 소리 없는 진동 채널을 골라
     * 무음·진동 모드에서 경보음이 새어 나오지 않게 합니다.
     */
    public static String alertChannel(Context c) {
        boolean sound = DetectionStore.soundOn(c);
        boolean vibrate = DetectionStore.vibrateOn(c);
        int ringer = ringerMode(c);
        if (ringer == AudioManager.RINGER_MODE_SILENT) return CH_ALERT_SILENT;
        if (ringer == AudioManager.RINGER_MODE_VIBRATE) {
            return (sound || vibrate) ? CH_ALERT_VIB : CH_ALERT_SILENT;
        }
        if (sound && vibrate) return CH_ALERT;
        if (sound) return CH_ALERT_SOUND;
        if (vibrate) return CH_ALERT_VIB;
        return CH_ALERT_SILENT;
    }

    /** 폰의 벨소리 모드(소리/진동/무음). */
    public static int ringerMode(Context c) {
        try {
            AudioManager am = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
            return am == null ? AudioManager.RINGER_MODE_NORMAL : am.getRingerMode();
        } catch (Throwable t) {
            return AudioManager.RINGER_MODE_NORMAL;
        }
    }

    /**
     * 유료 문자를 찾은 그 순간 부르는 입구 (v1.0.3).
     *   1) 사이렌을 바로 울리고  2) 전체 화면 경보 알림을 띄우고  3) 빨간 경보 화면을 바로 연다.
     */
    public static void raiseAlert(Context c, JSONObject d) {
        try {
            ensureChannels(c);
        } catch (Throwable ignored) {}

        String id = d == null ? "" : d.optString("id", "");

        // 1) 화면이 아직 안 떠 있어도 소리·진동이 바로 나야 합니다.
        try {
            SirenPlayer.play(c, id);
        } catch (Throwable ignored) {}

        // 2) 전체 화면 인텐트가 붙은 알림 — 잠금화면·화면 꺼짐 상태에서도 경보가 뜹니다.
        try {
            notifyDetection(c, d);
        } catch (Throwable ignored) {}

        // 3) '다른 앱 위에 표시' 권한이 있으면 다른 앱을 쓰는 중에도 빨간 화면이 바로 뜹니다.
        launchAlertScreen(c, id);
    }

    /**
     * 다른 앱 위에 표시 권한이 있을 때(또는 안드로이드 10 미만) 빨간 경보 화면을 직접 엽니다.
     * 안드로이드 10+ 에서 권한이 없으면 백그라운드 활동 시작이 막히므로 시도하지 않고,
     * 전체 화면 인텐트 알림으로 대신합니다.
     */
    private static void launchAlertScreen(Context c, String id) {
        try {
            boolean canOverlay = Build.VERSION.SDK_INT < 23 || Settings.canDrawOverlays(c);
            if (!canOverlay && Build.VERSION.SDK_INT >= 29) return;

            Intent i = new Intent(c, MainActivity.class);
            i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                | Intent.FLAG_ACTIVITY_CLEAR_TOP
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            i.putExtra("alert_id", id == null ? "" : id);
            c.startActivity(i);
        } catch (Throwable ignored) {
            // 권한·정책으로 막히면 알림(전체 화면 인텐트)으로만 알립니다.
        }
    }

    public static void notifyDetection(Context c, JSONObject d) {
        try {
            ensureChannels(c);
            NotificationManagerCompat nm = NotificationManagerCompat.from(c);
            if (!nm.areNotificationsEnabled()) return;   // 권한이 없으면 기록만 남깁니다.

            String name = d.optString("name", "유료 알림");
            String fee = feeLabel(d);
            String raw = d.optString("text", "");
            String id = d.optString("id", "");

            Intent intent = alertIntent(c, id);
            PendingIntent pi = PendingIntent.getActivity(
                c, REQ_ALERT, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

            // 전체 화면 인텐트(잠금화면·화면 꺼짐에서 바로 경보 화면)
            Intent full = alertIntent(c, id);
            PendingIntent fsPi = PendingIntent.getActivity(
                c, REQ_ALERT_FULL, full,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

            NotificationCompat.Builder b = new NotificationCompat.Builder(c, alertChannel(c))
                .setSmallIcon(R.drawable.ic_stat_guard)
                .setContentTitle("🚨 유료 서비스가 가입됐어요")
                .setContentText(name + " · " + fee)
                .setStyle(new NotificationCompat.BigTextStyle()
                    .bigText(name + " · " + fee + "\n" + raw))
                .setPriority(NotificationCompat.PRIORITY_MAX)
                .setCategory(NotificationCompat.CATEGORY_ALARM)
                .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
                .setAutoCancel(true)
                .setContentIntent(pi)
                .setFullScreenIntent(fsPi, true)
                .setWhen(System.currentTimeMillis())
                .setShowWhen(true);

            nm.notify(notificationId(id), b.build());
        } catch (SecurityException se) {
            // 알림 표시 권한이 없을 때 — 기록은 이미 저장돼 있습니다.
        } catch (Throwable ignored) {
        }
    }

    private static Intent alertIntent(Context c, String id) {
        Intent intent = new Intent(c, MainActivity.class);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        intent.putExtra("alert_id", id == null ? "" : id);
        return intent;
    }

    public static void notifyWeekly(Context c, int count) {
        try {
            ensureChannels(c);
            NotificationManagerCompat nm = NotificationManagerCompat.from(c);
            if (!nm.areNotificationsEnabled()) return;

            String text = count > 0
                ? "이번 주 유료 부가서비스 의심 알림 " + count + "건 — 눌러서 점검해 보세요"
                : "이번 주는 아직 조용해요 — 눌러서 점검해 보세요";

            Intent intent = new Intent(c, MainActivity.class);
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            intent.putExtra("open_check", true);
            PendingIntent pi = PendingIntent.getActivity(
                c, REQ_WEEKLY, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

            NotificationCompat.Builder b = new NotificationCompat.Builder(c, CH_WEEKLY)
                .setSmallIcon(R.drawable.ic_stat_guard)
                .setContentTitle("이번 주 안전 점검할까요?")
                .setContentText(text)
                .setStyle(new NotificationCompat.BigTextStyle()
                    .bigText(text + "\n앱을 열어 [점검하기]를 눌러 주세요."))
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setAutoCancel(true)
                .setContentIntent(pi);

            nm.notify(REQ_WEEKLY, b.build());
        } catch (SecurityException se) {
        } catch (Throwable ignored) {
        }
    }

    static String feeLabel(JSONObject d) {
        String amount = d.optString("amount", "");
        if (amount.isEmpty()) return "금액 확인 필요";
        String period = d.optString("period", "");
        String digits = amount.replaceAll("[^0-9]", "");
        String shown = digits;
        try {
            shown = String.format("%,d", Long.parseLong(digits));
        } catch (Exception ignored) {}
        return (period.isEmpty() ? "" : period + " ") + shown + "원";
    }

    private static int notificationId(String id) {
        if (id == null || id.isEmpty()) return 9001;
        return 9001 + Math.abs(id.hashCode() % 500);
    }
}
