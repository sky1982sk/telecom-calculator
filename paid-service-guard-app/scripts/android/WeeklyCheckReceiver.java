/* 유료 부가서비스 경보 — 주 1회 안심 점검 알람 수신
 * 매주 일요일 오전 10시에 깨어나 이번 주 감지 건수를 알림으로 알려 줍니다.
 */
package com.ajtelecom.paidguard;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class WeeklyCheckReceiver extends BroadcastReceiver {

    private static final long WEEK_MS = 7L * 24L * 60L * 60L * 1000L;

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            if (!DetectionStore.weeklyOn(context)) return;
            int count = DetectionStore.countSince(context, System.currentTimeMillis() - WEEK_MS);
            AlertNotifier.notifyWeekly(context, count);
            // 알람이 취소되었더라도 다음 주를 다시 예약해 둡니다.
            WeeklyCheckScheduler.schedule(context);
        } catch (Throwable ignored) {
        }
    }
}
