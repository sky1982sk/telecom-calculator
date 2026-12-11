package com.ajtelecom.storecrm;

import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;

import com.getcapacitor.BridgeActivity;

/**
 * 앱의 유일한 화면. 웹 자산(www/)을 그대로 띄우고,
 * 알림을 탭해서 들어온 경우 어느 고객을 열지 기억해 둔다(웹 쪽이 주기적으로 가져간다).
 *
 * 안드로이드 뒤로가기(제스처·하드웨어 버튼)는 웹 화면이 판단한다.
 *   window.__crmHandleBack() 이 true  → 앱 안에서 처리했다(모달을 닫았다) = 앱을 끄지 않는다
 *   window.__crmHandleBack() 이 false → 닫을 창이 없다 = 앱을 종료(finish)한다
 * 웹 화면이 응답하지 않을 때(0.7초)는 안전하게 앱을 종료한다.
 *
 * OnBackPressedDispatcher 를 쓰므로 Android 13~16 의 예측형 뒤로가기에서도 같은 방식으로 동작한다.
 */
public class MainActivity extends BridgeActivity {

    /** 알림 탭으로 열 고객. 웹 쪽 StoreAlarm.consumeOpenTarget() 이 가져가면 비운다. */
    static String pendingCustomerId = null;
    static String pendingTaskId = null;

    private static final String BACK_JS =
        "(function(){try{return (window.__crmHandleBack && window.__crmHandleBack()) === true;}"
            + "catch(e){return false;}})()";

    private boolean backPending = false;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(StoreAlarmPlugin.class);
        super.onCreate(savedInstanceState);
        try {
            AlarmScheduler.ensureChannel(this);
        } catch (Exception ignored) { }
        readTarget(getIntent());
        installBackHandler();
    }

    @Override
    public void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        readTarget(intent);
    }

    private void installBackHandler() {
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                handleBack();
            }
        });
    }

    private void handleBack() {
        if (backPending) return; // 앞선 판단이 끝나기 전에 또 눌리면 무시한다
        WebView webView = (getBridge() != null) ? getBridge().getWebView() : null;
        if (webView == null) {
            finish();
            return;
        }

        backPending = true;
        final Handler handler = new Handler(Looper.getMainLooper());
        final Runnable timeout = new Runnable() {
            @Override
            public void run() {
                if (backPending) {
                    backPending = false;
                    finish();
                }
            }
        };
        handler.postDelayed(timeout, 700);

        try {
            webView.evaluateJavascript(BACK_JS, value -> {
                backPending = false;
                handler.removeCallbacks(timeout);
                if (!"true".equals(value)) finish();
            });
        } catch (Exception e) {
            backPending = false;
            handler.removeCallbacks(timeout);
            finish();
        }
    }

    private void readTarget(Intent intent) {
        if (intent == null) return;
        String cid = intent.getStringExtra("customerId");
        if (cid == null || cid.isEmpty()) return;
        pendingCustomerId = cid;
        pendingTaskId = intent.getStringExtra("taskId");
    }
}
