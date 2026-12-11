/* 유료 부가서비스 경보 — 주 1회 안심 점검 알림 예약
 * ---------------------------------------------------------------------------
 * 매주 일요일 오전 10시에 1주일 동안 감지된 '유료 부가서비스 의심 알림' 건수를
 * 알림으로 알려 드립니다. 정확한 시각이 꼭 필요하지 않아 배터리를 아끼는
 * setInexactRepeating 을 씁니다(별도 알람 권한 필요 없음).
 */
package com.ajtelecom.paidguard;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;

import java.util.Calendar;

public final class WeeklyCheckScheduler {

    private static final int REQUEST_CODE = 7301;
    private static final String ACTION = "com.ajtelecom.paidguard.WEEKLY_CHECK";

    private WeeklyCheckScheduler() {}

    public static void schedule(Context c) {
        try {
            AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
            if (am == null) return;
            PendingIntent pi = pending(c);
            am.cancel(pi);
            am.setInexactRepeating(
                AlarmManager.RTC_WAKEUP,
                nextSundayTen(),
                AlarmManager.INTERVAL_DAY * 7L,
                pi);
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

    private static PendingIntent pending(Context c) {
        Intent i = new Intent(c, WeeklyCheckReceiver.class);
        i.setAction(ACTION);
        return PendingIntent.getBroadcast(
            c, REQUEST_CODE, i,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** 다음 일요일 오전 10시(오늘이 일요일이고 아직 10시 전이면 오늘). */
    private static long nextSundayTen() {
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
}
