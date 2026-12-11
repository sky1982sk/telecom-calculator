/* 어르신 연락처 안전금고 — 주간 점검 알림 띄우기
 * ---------------------------------------------------------------------------
 * 일요일 오전 10시에 울린 알람이 이 알림을 띄웁니다.
 * 알림을 누르면 앱이 열리면서 곧바로 주간 점검 화면이 뜹니다
 * (MainActivity 가 intent 의 cv_action=weekly_check 를 읽어 화면에 전달).
 *
 * 알림 표시 권한(Android 13+)이 없으면 조용히 넘어갑니다. 권한은 앱 설정에서
 * 주간 점검을 켤 때 자연스럽게 묻습니다.
 */
package com.ajtelecom.contactvault;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

public final class VaultNotifier {

    public static final String CH_WEEKLY = "weekly_check";

    private static final int REQ_WEEKLY = 7401;

    private VaultNotifier() {}

    public static void ensureChannels(Context c) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel ch = new NotificationChannel(
            CH_WEEKLY, "주간 안전 점검", NotificationManager.IMPORTANCE_DEFAULT);
        ch.setDescription("매주 일요일 오전 10시에 연락처 안전 점검을 알려 드려요.");
        ch.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);
        nm.createNotificationChannel(ch);
    }

    public static void notifyWeekly(Context c) {
        try {
            ensureChannels(c);
            NotificationManagerCompat nm = NotificationManagerCompat.from(c);
            if (!nm.areNotificationsEnabled()) return;

            Intent intent = new Intent(c, MainActivity.class);
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                | Intent.FLAG_ACTIVITY_CLEAR_TOP
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            intent.putExtra("cv_action", "weekly_check");

            PendingIntent pi = PendingIntent.getActivity(
                c, REQ_WEEKLY, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

            NotificationCompat.Builder b = new NotificationCompat.Builder(c, CH_WEEKLY)
                .setSmallIcon(R.drawable.ic_stat_vault)
                .setContentTitle("이번 주 연락처 안전 점검할까요?")
                .setContentText("일요일 아침이에요. 눌러서 1분 만에 확인해 보세요.")
                .setStyle(new NotificationCompat.BigTextStyle().bigText(
                    "이번 주 연락처 안전 점검할까요?\n"
                    + "눌러서 1분 만에 확인해 보세요. 지워진 번호가 있으면 바로 되살릴 수 있어요."))
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setCategory(NotificationCompat.CATEGORY_REMINDER)
                .setAutoCancel(true)
                .setContentIntent(pi)
                .setWhen(System.currentTimeMillis())
                .setShowWhen(true);

            nm.notify(REQ_WEEKLY, b.build());
        } catch (SecurityException se) {
            // 알림 표시 권한이 없을 때 — 알람은 다음 주에 다시 울립니다.
        } catch (Throwable ignored) {
        }
    }
}
