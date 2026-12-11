/* 유료 부가서비스 경보 — 휴대폰을 껐다 켜거나 앱이 업데이트되면 주간 점검을 다시 예약
 */
package com.ajtelecom.paidguard;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class BootReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            String action = intent == null ? "" : intent.getAction();
            if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                    || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
                AlertNotifier.ensureChannels(context);
                if (DetectionStore.weeklyOn(context)) {
                    WeeklyCheckScheduler.schedule(context);
                } else {
                    WeeklyCheckScheduler.cancel(context);
                }
            }
        } catch (Throwable ignored) {
        }
    }
}
