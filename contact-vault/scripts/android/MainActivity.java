package com.ajtelecom.contactvault;

import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;

import com.getcapacitor.BridgeActivity;

/**
 * 앱의 유일한 화면.
 *
 * 안드로이드 뒤로가기(제스처·하드웨어 버튼)는 웹 화면이 판단한다.
 *   window.__cvHandleBack() 이 true  → 앱 안에서 처리했다(모달·시트를 닫았다) = 앱을 끄지 않는다
 *   window.__cvHandleBack() 이 false → 닫을 창이 없다 = 앱을 종료(finish)한다
 * 웹 화면이 응답하지 않을 때(0.7초)는 안전하게 앱을 종료한다.
 *
 * OnBackPressedDispatcher 를 쓰므로 Android 13~16 의 예측형 뒤로가기에서도 같은 방식으로 동작한다.
 */
public class MainActivity extends BridgeActivity {

    private static final String BACK_JS =
        "(function(){try{return (window.__cvHandleBack && window.__cvHandleBack()) === true;}"
            + "catch(e){return false;}})()";

    private boolean backPending = false;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(ContactVaultPlugin.class);
        super.onCreate(savedInstanceState);
        installBackHandler();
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
}
