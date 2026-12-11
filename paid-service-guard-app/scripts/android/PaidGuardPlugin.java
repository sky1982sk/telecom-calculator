/* 유료 부가서비스 경보 — 네이티브 플러그인
 * ---------------------------------------------------------------------------
 * index.html(app.js) 이 window.Capacitor.Plugins.PaidGuard 로 이 플러그인을 부릅니다.
 *
 *   getStatus / getDetections / getSettings / setSettings
 *   setDetectionStatus / deleteDetection / clearDetections
 *   addException / removeException / getExceptions
 *   testDetection            매장 시연용 기록
 *   openNotificationAccess   '설정 → 알림 접근' 화면 열기
 *   requestNotificationPermission  안드로이드 13+ 알림 표시 권한
 *   dial / sendSms / share / openStoreSearch
 *   syncWeekly               주 1회 안심 점검 알림 예약/해제
 *   consumeCheckRequest      주간 점검 알림을 눌러 들어왔는지(한 번만 true)
 *
 * scripts/patch-android.py 가 android/app/src/main/java/com/ajtelecom/paidguard/
 * 로 복사하고 MainActivity 에 registerPlugin 합니다.
 */
package com.ajtelecom.paidguard;

import android.Manifest;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.app.NotificationManagerCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Set;

@CapacitorPlugin(
    name = "PaidGuard",
    permissions = {
        @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS })
    }
)
public class PaidGuardPlugin extends Plugin {

    /* ── 상태 ────────────────────────────────────────────────────── */
    @PluginMethod
    public void getStatus(PluginCall call) {
        Context ctx = getContext();
        JSObject r = new JSObject();
        r.put("notificationAccess", hasNotificationAccess(ctx));
        r.put("postNotifications", NotificationManagerCompat.from(ctx).areNotificationsEnabled());
        r.put("weekly", DetectionStore.weeklyOn(ctx));
        r.put("platform", "android");
        call.resolve(r);
    }

    private boolean hasNotificationAccess(Context ctx) {
        try {
            Set<String> pkgs = NotificationManagerCompat.getEnabledListenerPackages(ctx);
            return pkgs != null && pkgs.contains(ctx.getPackageName());
        } catch (Throwable t) {
            return false;
        }
    }

    /* ── 감지 기록 ───────────────────────────────────────────────── */
    @PluginMethod
    public void getDetections(PluginCall call) {
        JSObject r = new JSObject();
        r.put("items", DetectionStore.detections(getContext()));
        call.resolve(r);
    }

    @PluginMethod
    public void clearDetections(PluginCall call) {
        DetectionStore.clearDetections(getContext());
        JSObject r = new JSObject();
        r.put("ok", true);
        call.resolve(r);
    }

    @PluginMethod
    public void deleteDetection(PluginCall call) {
        String id = call.getString("id", "");
        Context ctx = getContext();
        if (id != null && !id.isEmpty()) DetectionStore.delete(ctx, id);
        JSObject r = new JSObject();
        r.put("items", DetectionStore.detections(ctx));
        call.resolve(r);
    }

    @PluginMethod
    public void setDetectionStatus(PluginCall call) {
        String id = call.getString("id", "");
        String status = call.getString("status", "pending");
        if (id != null && !id.isEmpty()) DetectionStore.updateStatus(getContext(), id, status);
        JSObject r = new JSObject();
        r.put("ok", true);
        call.resolve(r);
    }

    /* ── 설정 ───────────────────────────────────────────────────── */
    @PluginMethod
    public void getSettings(PluginCall call) {
        call.resolve(settingsObject(getContext()));
    }

    @PluginMethod
    public void setSettings(PluginCall call) {
        Context ctx = getContext();

        Boolean guard = call.getBoolean("guard");
        if (guard != null) DetectionStore.putBool(ctx, "guard", guard.booleanValue());

        Boolean sound = call.getBoolean("sound");
        if (sound != null) DetectionStore.putBool(ctx, "sound", sound.booleanValue());

        Boolean vib = call.getBoolean("vib");
        if (vib != null) DetectionStore.putBool(ctx, "vib", vib.booleanValue());

        Boolean weekly = call.getBoolean("weekly");
        if (weekly != null) {
            DetectionStore.putBool(ctx, "weekly", weekly.booleanValue());
            if (weekly.booleanValue()) WeeklyCheckScheduler.schedule(ctx);
            else WeeklyCheckScheduler.cancel(ctx);
        }

        String carrier = call.getString("carrier");
        if (carrier != null) DetectionStore.putString(ctx, "carrier", carrier);

        String gname = call.getString("gname");
        if (gname != null) DetectionStore.putString(ctx, "gname", gname);

        String gphone = call.getString("gphone");
        if (gphone != null) DetectionStore.putString(ctx, "gphone", gphone);

        if (sound != null || vib != null) AlertNotifier.ensureChannels(ctx);

        call.resolve(settingsObject(ctx));
    }

    private JSObject settingsObject(Context ctx) {
        JSObject r = new JSObject();
        r.put("guard", DetectionStore.guardOn(ctx));
        r.put("carrier", DetectionStore.getString(ctx, "carrier", "skt"));
        r.put("gname", DetectionStore.getString(ctx, "gname", ""));
        r.put("gphone", DetectionStore.getString(ctx, "gphone", ""));
        r.put("sound", DetectionStore.soundOn(ctx));
        r.put("vib", DetectionStore.vibrateOn(ctx));
        r.put("weekly", DetectionStore.weeklyOn(ctx));
        return r;
    }

    /* ── 정상 등록(다시 경보하지 않을 서비스) ─────────────────────── */
    @PluginMethod
    public void getExceptions(PluginCall call) {
        JSObject r = new JSObject();
        r.put("items", DetectionStore.exceptions(getContext()));
        call.resolve(r);
    }

    @PluginMethod
    public void addException(PluginCall call) {
        String id = call.getString("id", "");
        Context ctx = getContext();
        JSONObject detection = id == null ? null : DetectionStore.findById(ctx, id);
        JSONArray exceptions;
        if (detection != null) {
            String sig = detection.optString("sig", "");
            String name = detection.optString("name", detection.optString("title", ""));
            exceptions = DetectionStore.addException(ctx, sig, name);
            DetectionStore.updateStatus(ctx, id, "normal");
        } else {
            exceptions = DetectionStore.exceptions(ctx);
        }
        JSObject r = new JSObject();
        r.put("exceptions", exceptions);
        call.resolve(r);
    }

    @PluginMethod
    public void removeException(PluginCall call) {
        String sig = call.getString("sig", "");
        JSONArray exceptions = DetectionStore.removeException(getContext(), sig == null ? "" : sig);
        JSObject r = new JSObject();
        r.put("exceptions", exceptions);
        call.resolve(r);
    }

    /* ── 매장 시연 ──────────────────────────────────────────────── */
    @PluginMethod
    public void testDetection(PluginCall call) {
        String kind = call.getString("kind", "yt");
        Context ctx = getContext();
        JSONObject d = sample(kind == null ? "yt" : kind);
        try {
            d.put("ts", System.currentTimeMillis());
            d.put("pkg", "sample.ajtelecom.paidguard");
            d.put("test", true);
            d.put("status", "pending");
            d.put("sig", "test:" + kind);
        } catch (Exception ignored) {}
        DetectionStore.add(ctx, d);
        JSObject out = toJS(d);
        if (out != null) call.resolve(out);
        else call.reject("sample_failed");
    }

    private static JSONObject sample(String kind) {
        JSONObject d = new JSONObject();
        String app = "문자";
        String title;
        String text;
        String name;
        String keyword;
        String amount;
        String period;

        if ("mic".equals(kind)) {
            title = "SKT 소액결제 안내";
            text = "[Web발신]\nSKT 소액결제 승인\n19,800원 · OO게임 아이템\n본인이 아니라면 114";
            name = "OO게임 아이템 소액결제";
            keyword = "소액결제";
            amount = "19800";
            period = "";
        } else if ("tel".equals(kind)) {
            app = "T월드";
            title = "[부가서비스] 가입완료";
            text = "[Web발신]\nT월드 [부가서비스]\n지니뮤직 스마트음악 가입완료\n월 4,900원 · T월드 앱에서 해지";
            name = "지니뮤직 스마트음악";
            keyword = "부가서비스";
            amount = "4900";
            period = "월";
        } else {
            title = "[Web발신] OO안심";
            text = "[Web발신]\n유튜브 제휴 OO안심 서비스 가입완료\n월 5,500원 정기결제 · 첫 달 무료\n해지 문의 1544-0000";
            name = "OO안심 (유튜브 제휴)";
            keyword = "가입완료";
            amount = "5500";
            period = "월";
        }

        try {
            d.put("app", app);
            d.put("title", title);
            d.put("text", text);
            d.put("name", name);
            d.put("keyword", keyword);
            d.put("amount", amount);
            d.put("period", period);
        } catch (Exception ignored) {}
        return d;
    }

    /* ── 알림 접근 권한 ─────────────────────────────────────────── */
    @PluginMethod
    public void openNotificationAccess(PluginCall call) {
        Context ctx = getContext();
        boolean opened = false;

        // 안드로이드 11+ 는 이 앱의 스위치 화면으로 바로 이동할 수 있습니다.
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                ComponentName cn = new ComponentName(ctx, PaidNotificationListener.class);
                Intent detail = new Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS);
                detail.putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, cn.flattenToString());
                detail.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(detail);
                opened = true;
            } catch (Throwable ignored) {
                opened = false;
            }
        }

        if (!opened) {
            try {
                Intent i = new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(i);
                opened = true;
            } catch (Throwable t) {
                try {
                    Intent fallback = new Intent(Settings.ACTION_SETTINGS);
                    fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    ctx.startActivity(fallback);
                    opened = true;
                } catch (Throwable t2) {
                    opened = false;
                }
            }
        }

        JSObject r = new JSObject();
        r.put("ok", opened);
        call.resolve(r);
    }

    @PluginMethod
    public void openNotificationSettings(PluginCall call) {
        Context ctx = getContext();
        boolean opened = false;
        try {
            Intent i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
            i.putExtra(Settings.EXTRA_APP_PACKAGE, ctx.getPackageName());
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(i);
            opened = true;
        } catch (Throwable t) {
            try {
                Intent fallback = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + ctx.getPackageName()));
                fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(fallback);
                opened = true;
            } catch (Throwable t2) {
                opened = false;
            }
        }
        JSObject r = new JSObject();
        r.put("ok", opened);
        call.resolve(r);
    }

    @PluginMethod
    public void requestNotificationPermission(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33) {
            JSObject r = new JSObject();
            r.put("granted", true);
            call.resolve(r);
            return;
        }
        if (getPermissionState("notifications") == PermissionState.GRANTED) {
            JSObject r = new JSObject();
            r.put("granted", true);
            call.resolve(r);
            return;
        }
        requestPermissionForAlias("notifications", call, "notificationPermissionCallback");
    }

    @PermissionCallback
    private void notificationPermissionCallback(PluginCall call) {
        JSObject r = new JSObject();
        r.put("granted", getPermissionState("notifications") == PermissionState.GRANTED);
        call.resolve(r);
    }

    /* ── 전화·문자·공유·스토어 ──────────────────────────────────── */
    @PluginMethod
    public void dial(PluginCall call) {
        String number = digits(call.getString("number", "114"));
        try {
            Intent i = new Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + number));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
        } catch (Throwable ignored) {}
        JSObject r = new JSObject();
        r.put("ok", true);
        call.resolve(r);
    }

    @PluginMethod
    public void sendSms(PluginCall call) {
        String number = digits(call.getString("number", ""));
        String body = call.getString("body", "");
        boolean ok = false;
        if (!number.isEmpty()) {
            try {
                Intent i = new Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + number));
                i.putExtra("sms_body", body == null ? "" : body);
                i.putExtra(Intent.EXTRA_TEXT, body == null ? "" : body);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(i);
                ok = true;
            } catch (Throwable ignored) {}
        }
        JSObject r = new JSObject();
        r.put("ok", ok);
        call.resolve(r);
    }

    @PluginMethod
    public void share(PluginCall call) {
        String text = call.getString("text", "");
        boolean ok = false;
        try {
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType("text/plain");
            send.putExtra(Intent.EXTRA_TEXT, text == null ? "" : text);
            Intent chooser = Intent.createChooser(send, "보호자에게 보내기");
            chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(chooser);
            ok = true;
        } catch (Throwable ignored) {}
        JSObject r = new JSObject();
        r.put("shared", ok);
        call.resolve(r);
    }

    @PluginMethod
    public void openStoreSearch(PluginCall call) {
        String q = call.getString("q", "AJ통신");
        String query = Uri.encode(q == null ? "AJ통신" : q);
        boolean ok = false;
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse("market://search?q=" + query));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
            ok = true;
        } catch (Throwable t) {
            try {
                Intent w = new Intent(Intent.ACTION_VIEW,
                    Uri.parse("https://play.google.com/store/search?q=" + query));
                w.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(w);
                ok = true;
            } catch (Throwable ignored) {}
        }
        JSObject r = new JSObject();
        r.put("ok", ok);
        call.resolve(r);
    }

    /* ── 주 1회 안심 점검 ───────────────────────────────────────── */
    @PluginMethod
    public void syncWeekly(PluginCall call) {
        Context ctx = getContext();
        if (DetectionStore.weeklyOn(ctx)) WeeklyCheckScheduler.schedule(ctx);
        else WeeklyCheckScheduler.cancel(ctx);
        JSObject r = new JSObject();
        r.put("ok", true);
        r.put("weekly", DetectionStore.weeklyOn(ctx));
        call.resolve(r);
    }

    /** 주간 점검 알림을 눌러 앱이 열렸으면 true 를 한 번만 돌려준다. */
    @PluginMethod
    public void consumeCheckRequest(PluginCall call) {
        Context ctx = getContext();
        boolean pending = DetectionStore.prefs(ctx).getBoolean("open_check_pending", false);
        if (pending) {
            DetectionStore.prefs(ctx).edit().putBoolean("open_check_pending", false).apply();
        }
        JSObject r = new JSObject();
        r.put("open", pending);
        call.resolve(r);
    }

    /* ── 도움 함수 ──────────────────────────────────────────────── */
    private static String digits(String s) {
        if (s == null) return "";
        return s.replaceAll("[^0-9+]", "");
    }

    private static JSObject toJS(JSONObject obj) {
        if (obj == null) return null;
        try {
            return JSObject.fromJSONObject(obj);
        } catch (Exception e) {
            return null;
        }
    }
}
