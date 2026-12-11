/* 어르신 연락처 안전금고 — 휴대폰을 껐다 켜거나 앱이 업데이트되면 주간 점검 알람 다시 예약
 * (알람은 재부팅하면 사라지기 때문에 BOOT_COMPLETED 를 받아 되살립니다)
 */
package com.ajtelecom.contactvault;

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
                VaultNotifier.ensureChannels(context);
                if (VaultPrefs.weeklyOn(context)) {
                    WeeklyCheckScheduler.schedule(context);
                } else {
                    WeeklyCheckScheduler.cancel(context);
                }
            }
        } catch (Throwable ignored) {
        }
    }
}
