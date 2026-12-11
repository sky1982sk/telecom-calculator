/* 어르신 연락처 안전금고 — 주간 안전 점검 알림 예약
 * ---------------------------------------------------------------------------
 * 매주 일요일 오전 10시에 "이번 주 연락처 안전 점검할까요?" 알림을 띄웁니다.
 *
 *   · 정확한 알람 권한(SCHEDULE_EXACT_ALARM)을 쓰지 않습니다. 어르신 폰에서
 *     '알람 및 리마인더' 권한을 따로 켜야 하는 부담을 주지 않으려고,
 *     잠든 화면(Doze)에서도 울리는 setAndAllowWhileIdle 을 씁니다.
 *     → 알림이 10시 정각에서 몇 분 늦게 올 수 있습니다.
 *   · 한 번 울릴 때마다 수신기(WeeklyCheckReceiver)가 다음 주를 다시 예약합니다.
 *   · 휴대폰을 껐다 켜거나 앱이 업데이트되면 BootReceiver 가 다시 예약합니다.
 */
package com.ajtelecom.contactvault;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import java.util.Calendar;

public final class WeeklyCheckScheduler {

    private static final int REQUEST_CODE = 7402;
    private static final String ACTION = "com.ajtelecom.contactvault.WEEKLY_CHECK";

    private WeeklyCheckScheduler() {}

    public static void schedule(Context c) {
        try {
            AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
            if (am == null) return;
            PendingIntent pi = pending(c);
            am.cancel(pi);
            long at = nextSundayTen();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            } else {
                am.set(AlarmManager.RTC_WAKEUP, at, pi);
            }
        } catch (Throwable ignored) {
        }
    }

    public static void cancel(Context c) {
        try {
            AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
            if (am == null) return;
            am.cancel(pending(c));
        } catch (Throwable ignored) {
        }
    }

    /** 다음 일요일 오전 10시(오늘이 일요일이고 아직 10시 전이면 오늘). */
    public static long nextSundayTen() {
        Calendar cal = Calendar.getInstance();
        cal.set(Calendar.HOUR_OF_DAY, 10);
        cal.set(Calendar.MINUTE, 0);
        cal.set(Calendar.SECOND, 0);
        cal.set(Calendar.MILLISECOND, 0);

        int today = cal.get(Calendar.DAY_OF_WEEK);
        int add = (Calendar.SUNDAY - today + 7) % 7;
        if (add == 0 && System.currentTimeMillis() > cal.getTimeInMillis()) add = 7;
        cal.add(Calendar.DAY_OF_MONTH, add);
        return cal.getTimeInMillis();
    }

    private static PendingIntent pending(Context c) {
        Intent i = new Intent(c, WeeklyCheckReceiver.class);
        i.setAction(ACTION);
        return PendingIntent.getBroadcast(
            c, REQUEST_CODE, i,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
