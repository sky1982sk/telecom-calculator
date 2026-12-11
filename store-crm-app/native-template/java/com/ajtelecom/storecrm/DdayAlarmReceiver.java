package com.ajtelecom.storecrm;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * D-Day 알람이 울리는 지점.
 * 알림을 띄운 뒤 다음 알람(2시간 뒤 영업시간 슬롯)을 다시 예약한다.
 */
public class DdayAlarmReceiver extends BroadcastReceiver {

    public static final String ACTION_TICK = "com.ajtelecom.storecrm.ALARM_TICK";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        if (!ACTION_TICK.equals(intent.getAction())) return;
        try {
            AlarmScheduler.notifyDue(context);
        } finally {
            AlarmScheduler.reschedule(context);
        }
    }
}
