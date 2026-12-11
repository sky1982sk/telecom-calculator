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
 *   startSiren / stopSiren   경보음('삐뽀삐뽀' 사이렌) 재생·정지
 *
 * 경보음 규칙 (2026-12-11 사용자 요청)
 *   · 폰이 무음(RINGER_MODE_SILENT)이면 소리·진동 모두 내지 않습니다.
 *   · 폰이 진동(RINGER_MODE_VIBRATE)이면 소리는 내지 않고 진동만 울립니다.
 *   · 폰이 소리(RINGER_MODE_NORMAL)이고 앱 설정의 '경보 소리'가 켜져 있을 때만
 *     STREAM_ALARM(USAGE_ALARM)으로 재생합니다. 그래야 미디어 볼륨이 낮아도
 *     알람 볼륨 기준으로 크게 울립니다.
 *   · 1.38초 루프를 두 번(딱 2번 '삐뽀삐뽀') 울리고 약 3초(3,000ms) 뒤
 *     소리·진동 모두 스스로 멈춥니다(v1.0.2). 화면이 닫히거나 앱이
 *     백그라운드로 가면(handleOnPause) 즉시 멈춥니다.
 *
 * scripts/patch-android.py 가 android/app/src/main/java/com/ajtelecom/paidguard/
 * 로 복사하고 MainActivity 에 registerPlugin 합니다.
 */
package com.ajtelecom.paidguard;

import android.Manifest;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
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

    /* ── 경보음(사이렌) ─────────────────────────────── */
    /* 1.38초 루프 × 2회 ≈ 2.76초 → 약 3초에서 자동 정지 (v1.0.2) */
    private static final int SIREN_MAX_MS = 3000;
    private static final long[] ALARM_VIBRATION = new long[] { 0, 420, 180, 420, 180, 700 };

    private MediaPlayer sirenPlayer;
    private Vibrator sirenVibrator;
    private boolean sirenVibrating;
    private final Handler sirenHandler = new Handler(Looper.getMainLooper());
    private Runnable sirenStopTask;

    /**
     * 경보음 재생. 폰 벨소리 모드와 앱 설정을 함께 보고 소리·진동을 정합니다.
     *   무음 → 아무것도 안 함 / 진동 → 진동만 / 소리 → 알람 볼륨 사이렌(+진동)
     */
    @PluginMethod
    public void startSiren(PluginCall call) {
        Context ctx = getContext();
        int ringer = ringerMode(ctx);
        JSObject r = new JSObject();
        r.put("ringer", ringerName(ringer));
        r.put("siren", false);
        r.put("vibrate", false);

        stopSirenInternal();

        if (ringer == AudioManager.RINGER_MODE_SILENT) {
            // 무음 모드 — 소리도 진동도 내지 않습니다.
            r.put("ok", false);
            r.put("reason", "silent_mode");
            call.resolve(r);
            return;
        }

        boolean soundOn = DetectionStore.soundOn(ctx);
        boolean vibOn = DetectionStore.vibrateOn(ctx);
        boolean vibrated = false;
        boolean played = false;

        if (ringer == AudioManager.RINGER_MODE_NORMAL && soundOn) {
            played = playSiren(ctx);
        }
        if (vibOn) vibrated = startVibration(ctx);

        if (played || vibrated) {
            sirenStopTask = new Runnable() {
                @Override public void run() { stopSirenInternal(); }
            };
            sirenHandler.postDelayed(sirenStopTask, SIREN_MAX_MS);
        }

        r.put("ok", played || vibrated);
        r.put("siren", played);
        r.put("vibrate", vibrated);
        if (!played && !vibrated) r.put("reason", soundOn || vibOn ? "ringer_mode" : "sound_off");
        call.resolve(r);
    }

    @PluginMethod
    public void stopSiren(PluginCall call) {
        stopSirenInternal();
        JSObject r = new JSObject();
        r.put("ok", true);
        call.resolve(r);
    }

    private boolean playSiren(Context ctx) {
        try {
            MediaPlayer mp = new MediaPlayer();
            AudioAttributes attrs = new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build();
            mp.setAudioAttributes(attrs);

            AssetFileDescriptor afd = ctx.getResources().openRawResourceFd(R.raw.siren);
            if (afd == null) return false;
            try {
                mp.setDataSource(afd.getFileDescriptor(), afd.getStartOffset(), afd.getLength());
            } finally {
                afd.close();
            }
            mp.setLooping(true);
            mp.setVolume(1f, 1f);
            mp.prepare();
            mp.start();
            sirenPlayer = mp;
            return true;
        } catch (Throwable t) {
            sirenPlayer = null;
            return false;
        }
    }

    private boolean startVibration(Context ctx) {
        try {
            Vibrator vib;
            if (Build.VERSION.SDK_INT >= 31) {
                VibratorManager vm = (VibratorManager) ctx.getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
                vib = vm == null ? null : vm.getDefaultVibrator();
            } else {
                vib = (Vibrator) ctx.getSystemService(Context.VIBRATOR_SERVICE);
            }
            if (vib == null || !vib.hasVibrator()) return false;
            long[] pattern = ALARM_VIBRATION;
            int repeat = 0;   // 처음부터 반복
            if (Build.VERSION.SDK_INT >= 26) {
                vib.vibrate(VibrationEffect.createWaveform(pattern, repeat));
            } else {
                vib.vibrate(pattern, repeat);
            }
            sirenVibrator = vib;
            sirenVibrating = true;
            return true;
        } catch (Throwable t) {
            sirenVibrator = null;
            sirenVibrating = false;
            return false;
        }
    }

    private void stopSirenInternal() {
        if (sirenStopTask != null) {
            try { sirenHandler.removeCallbacks(sirenStopTask); } catch (Throwable ignored) {}
            sirenStopTask = null;
        }
        MediaPlayer mp = sirenPlayer;
        sirenPlayer = null;
        if (mp != null) {
            try { if (mp.isPlaying()) mp.stop(); } catch (Throwable ignored) {}
            try { mp.release(); } catch (Throwable ignored) {}
        }
        Vibrator vib = sirenVibrator;
        sirenVibrator = null;
        if (vib != null && sirenVibrating) {
            sirenVibrating = false;
            try { vib.cancel(); } catch (Throwable ignored) {}
        }
    }

    private static int ringerMode(Context ctx) {
        try {
            AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
            return am == null ? AudioManager.RINGER_MODE_NORMAL : am.getRingerMode();
        } catch (Throwable t) {
            return AudioManager.RINGER_MODE_NORMAL;
        }
    }

    private static String ringerName(int mode) {
        if (mode == AudioManager.RINGER_MODE_SILENT) return "silent";
        if (mode == AudioManager.RINGER_MODE_VIBRATE) return "vibrate";
        return "normal";
    }

    /** 앱이 화면에서 벗어나면(백그라운드) 경보음을 바로 멈춥니다. */
    @Override
    protected void handleOnPause() {
        stopSirenInternal();
        super.handleOnPause();
    }

    @Override
    protected void handleOnDestroy() {
        stopSirenInternal();
        super.handleOnDestroy();
    }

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
