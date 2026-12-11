/* 유료 부가서비스 경보 — 알림 감시 서비스 (NotificationListenerService)
 * ---------------------------------------------------------------------------
 * Google Play 에서 까다로운 READ_SMS 대신 '알림 접근' 권한을 씁니다.
 * 폰에 도착한 알림(문자·카톡·통신사 앱 등)의 글자에서 유료 결제·부가서비스
 * 말을 찾고, 찾으면 기록을 이 휴대폰 안에만 남긴 뒤 큰 소리 알림을 띄웁니다.
 *
 *   · 알림 내용은 기기 밖으로 전송하지 않습니다(네트워크 코드 없음).
 *   · 사용자가 '감시 끄기'를 하면 아무것도 기록하지 않습니다.
 *   · 같은 내용의 알림이 30분 안에 반복되면 한 번만 기록합니다.
 *
 * scripts/patch-android.py 가 android/app/src/main/java/com/ajtelecom/paidguard/
 * 로 복사하고, AndroidManifest.xml 에 BIND_NOTIFICATION_LISTENER_SERVICE 로 등록합니다.
 */
package com.ajtelecom.paidguard;

import android.app.Notification;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import org.json.JSONObject;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class PaidNotificationListener extends NotificationListenerService {

    /* 이 앱·시스템 잡음은 살펴보지 않습니다. */
    private static final String[] SKIP_PACKAGES = {
        "com.ajtelecom.paidguard",
        "com.android.systemui",
        "android",
        "com.google.android.gms",
        "com.android.settings",
        "com.google.android.googlequicksearchbox",
        "com.sec.android.app.launcher",
        "com.android.launcher3",
        "com.sec.android.inputmethod",
        "com.google.android.inputmethod.latin"
    };

    /* 이 말이 보이면 바로 경보합니다. */
    private static final String[] STRONG = {
        "부가서비스", "월정액", "정기결제", "소액결제", "가입완료", "가입 완료",
        "유료전환", "유료 전환", "유료가입", "유료 가입", "구독", "유료"
    };

    /* '결제'는 은행·카드 알림에도 흔해서, 이런 맥락과 함께일 때만 경보합니다. */
    private static final String[] CONTEXT = {
        "자동결제", "자동 결제", "정기", "소액", "부가", "월정액",
        "구독", "유료", "승인", "결제완료", "결제 완료", "가입"
    };

    private static final Pattern AMOUNT = Pattern.compile("([0-9][0-9,]{1,9})\\s*원");
    private static final int MAX_TEXT = 700;

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        try {
            handle(sbn);
        } catch (Throwable ignored) {
            // 알림 하나 처리에 실패해도 서비스는 계속 살아 있어야 합니다.
        }
    }

    private void handle(StatusBarNotification sbn) {
        if (sbn == null) return;
        Context ctx = getApplicationContext();
        if (!DetectionStore.guardOn(ctx)) return;

        String pkg = sbn.getPackageName();
        if (pkg == null || pkg.isEmpty() || isSkipped(pkg)) return;

        Notification n = sbn.getNotification();
        if (n == null) return;
        if ((n.flags & Notification.FLAG_ONGOING_EVENT) != 0) return;
        if ((n.flags & Notification.FLAG_GROUP_SUMMARY) != 0) return;

        Bundle extras = n.extras;
        if (extras == null) return;

        String title = text(extras.getCharSequence(Notification.EXTRA_TITLE));
        String body = text(extras.getCharSequence(Notification.EXTRA_TEXT));
        String big = text(extras.getCharSequence(Notification.EXTRA_BIG_TEXT));
        String sub = text(extras.getCharSequence(Notification.EXTRA_SUB_TEXT));

        CharSequence[] lines = extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES);
        StringBuilder lineBuf = new StringBuilder();
        if (lines != null) {
            for (CharSequence line : lines) {
                String t = text(line);
                if (t.isEmpty()) continue;
                if (lineBuf.length() > 0) lineBuf.append('\n');
                lineBuf.append(t);
            }
        }

        StringBuilder sb = new StringBuilder();
        if (!title.isEmpty()) sb.append(title).append('\n');
        if (!big.isEmpty()) sb.append(big).append('\n');
        if (!body.isEmpty()) sb.append(body).append('\n');
        if (!sub.isEmpty()) sb.append(sub).append('\n');
        if (lineBuf.length() > 0) sb.append(lineBuf);

        String full = sb.toString().trim();
        if (full.length() < 6) return;
        if (full.length() > MAX_TEXT) full = full.substring(0, MAX_TEXT);

        String keyword = matchKeyword(full);
        if (keyword == null) return;

        String name = DetectionStore.pickName(title, full);
        String sig = signature(pkg, name);

        // 내가 직접 가입한 서비스로 등록해 둔 것은 다시 경보하지 않습니다.
        if (DetectionStore.isException(ctx, sig)) return;
        // 같은 알림이 여러 번 갱신되어도 기록은 한 번만.
        if (DetectionStore.isDuplicate(ctx, pkg, full)) return;

        JSONObject detection = new JSONObject();
        try {
            detection.put("ts", System.currentTimeMillis());
            detection.put("pkg", pkg);
            detection.put("app", appLabel(pkg));
            detection.put("title", title);
            detection.put("text", full);
            detection.put("keyword", keyword);
            detection.put("name", name);
            detection.put("sig", sig);
            detection.put("test", false);
            detection.put("status", "pending");

            Matcher m = AMOUNT.matcher(full);
            if (m.find()) {
                String amount = m.group(1).replace(",", "");
                detection.put("amount", amount);
                String period = "";
                int start = m.start();
                String before = full.substring(Math.max(0, start - 10), start);
                String after = full.substring(m.end(), Math.min(full.length(), m.end() + 8));
                if (before.contains("월") || after.contains("정기") || after.contains("매월")) {
                    period = "월";
                }
                detection.put("period", period);
            } else {
                detection.put("amount", "");
                detection.put("period", "");
            }
        } catch (Exception e) {
            return;
        }

        DetectionStore.add(ctx, detection);
        AlertNotifier.ensureChannels(ctx);
        AlertNotifier.notifyDetection(ctx, detection);
    }

    private static boolean isSkipped(String pkg) {
        for (String skip : SKIP_PACKAGES) {
            if (pkg.equals(skip) || pkg.startsWith(skip + ".")) return true;
        }
        return false;
    }

    private static String matchKeyword(String text) {
        // 글에서 가장 먼저 나온 말을 대표 키워드로 삼는다(같은 자리면 STRONG 순서).
        String best = null;
        int bestPos = Integer.MAX_VALUE;
        for (String k : STRONG) {
            int idx = text.indexOf(k);
            if (idx >= 0 && idx < bestPos) {
                bestPos = idx;
                best = normalizeKeyword(k);
            }
        }
        if (best != null) return best;
        if (text.contains("결제")) {
            for (String k : CONTEXT) {
                if (text.contains(k)) return "결제";
            }
        }
        return null;
    }

    private static String normalizeKeyword(String k) {
        if ("가입 완료".equals(k)) return "가입완료";
        if ("유료 전환".equals(k)) return "유료전환";
        if ("유료 가입".equals(k)) return "유료가입";
        return k;
    }

    private static String text(CharSequence cs) {
        return cs == null ? "" : cs.toString().trim();
    }

    private String appLabel(String pkg) {
        try {
            PackageManager pm = getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString();
        } catch (Exception e) {
            return pkg;
        }
    }

    /** 정상 등록 판단에 쓰는 서명: 앱 + 서비스 이름. */
    static String signature(String pkg, String name) {
        String n = name == null ? "" : name.toLowerCase().replaceAll("[^0-9a-z가-힣]", "");
        if (n.length() > 40) n = n.substring(0, 40);
        return pkg + "|" + n;
    }
}
