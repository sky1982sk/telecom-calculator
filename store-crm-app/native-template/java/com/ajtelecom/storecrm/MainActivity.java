package com.ajtelecom.storecrm;

import android.content.Intent;
import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

/**
 * 앱의 유일한 화면. 웹 자산(www/)을 그대로 띄우고,
 * 알림을 탭해서 들어온 경우 어느 고객을 열지 기억해 둔다(웹 쪽이 주기적으로 가져간다).
 */
public class MainActivity extends BridgeActivity {

    /** 알림 탭으로 열 고객. 웹 쪽 StoreAlarm.consumeOpenTarget() 이 가져가면 비운다. */
    static String pendingCustomerId = null;
    static String pendingTaskId = null;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(StoreAlarmPlugin.class);
        super.onCreate(savedInstanceState);
        try {
            AlarmScheduler.ensureChannel(this);
        } catch (Exception ignored) { }
        readTarget(getIntent());
    }

    @Override
    public void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        readTarget(intent);
    }

    private void readTarget(Intent intent) {
        if (intent == null) return;
        String cid = intent.getStringExtra("customerId");
        if (cid == null || cid.isEmpty()) return;
        pendingCustomerId = cid;
        pendingTaskId = intent.getStringExtra("taskId");
    }
}
