/* 어르신 연락처 안전금고 — 주간 점검 알람 수신
 * 매주 일요일 오전 10시에 깨어나 "이번 주 연락처 안전 점검할까요?" 알림을 띄우고
 * 다음 주 알람을 다시 예약합니다.
 */
package com.ajtelecom.contactvault;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class WeeklyCheckReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            if (VaultPrefs.weeklyOn(context)) {
                VaultNotifier.notifyWeekly(context);
                WeeklyCheckScheduler.schedule(context);
            }
        } catch (Throwable ignored) {
        }
    }
}
