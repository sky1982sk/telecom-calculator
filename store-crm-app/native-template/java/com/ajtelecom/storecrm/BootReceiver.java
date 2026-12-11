package com.ajtelecom.storecrm;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * 재부팅·앱 업데이트·시간 변경 뒤 알람을 다시 잡는다.
 * (알람은 기기의 AlarmManager 에만 있어서 재부팅하면 사라진다.)
 */
public class BootReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) return;
        String a = intent.getAction();
        boolean target = Intent.ACTION_BOOT_COMPLETED.equals(a)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)
                || Intent.ACTION_TIME_CHANGED.equals(a)
                || Intent.ACTION_TIMEZONE_CHANGED.equals(a)
                || "android.intent.action.QUICKBOOT_POWERON".equals(a);
        if (!target) return;
        AlarmScheduler.ensureChannel(context);
        AlarmScheduler.reschedule(context);
    }
}
