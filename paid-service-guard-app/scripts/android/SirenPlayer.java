/* 유료 부가서비스 경보 — 경보음(삐뽀삐뽀) 재생기 (v1.0.3)
 * ---------------------------------------------------------------------------
 * 알림 감시 서비스(NotificationListenerService)가 유료 문자를 찾은 '그 순간'
 * 화면이 아직 안 떠 있어도 소리·진동이 바로 나도록, 앱 화면(웹뷰)과 상관없이
 * 네이티브에서 사이렌을 울립니다. 화면이 뜬 뒤 app.js 가 다시 startSiren 을
 * 불러도 같은 감지(alert_id)로는 한 번만 울리게 중복을 막습니다.
 *
 * 경보음 규칙 (2026-12-11 사용자 요청, v1.0.2 그대로)
 *   · 폰이 무음(RINGER_MODE_SILENT)이면 소리·진동 모두 내지 않습니다.
 *   · 폰이 진동(RINGER_MODE_VIBRATE)이면 소리는 내지 않고 진동만 울립니다.
 *   · 폰이 소리(RINGER_MODE_NORMAL)이고 앱 설정의 '경보 소리'가 켜져 있을 때만
 *     STREAM_ALARM(USAGE_ALARM)으로 재생합니다. 그래야 미디어 볼륨이 낮아도
 *     알람 볼륨 기준으로 크게 울립니다.
 *   · 1.38초 루프를 두 번(딱 2번 '삐뽀삐뽀') 울리고 약 3초(3,000ms) 뒤
 *     소리·진동 모두 스스로 멈춥니다.
 *
 * 중복 방지
 *   · 같은 감지(alert_id)로는 30초 안에 다시 울리지 않습니다.
 *   · 감지 id 가 없거나 달라도 4초 안에 또 부르면 울리지 않습니다.
 *
 * scripts/patch-android.py 가 android/app/src/main/java/com/ajtelecom/paidguard/
 * 로 복사합니다.
 */
package com.ajtelecom.paidguard;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;

public final class SirenPlayer {

    /* 1.38초 루프 × 2회 ≈ 2.76초 → 약 3초에서 자동 정지 (v1.0.2) */
    private static final int MAX_MS = 3000;
    private static final long DEDUPE_MS = 4000L;      // 같은 감지가 아니어도 4초 안 중복 금지
    private static final long SAME_ALERT_MS = 30000L; // 같은 감지(alert_id)는 30초 안 한 번만
    private static final long[] ALARM_VIBRATION = new long[] { 0, 420, 180, 420, 180, 700 };

    private static MediaPlayer player;
    private static Vibrator vibrator;
    private static boolean vibrating;
    private static Runnable stopTask;
    private static String lastKey = "";
    private static long lastAt = 0L;

    private static final Handler HANDLER = new Handler(Looper.getMainLooper());

    private SirenPlayer() {}

    /** 재생 결과 — 화면(플러그인)이 그대로 돌려주는 값. */
    public static final class Result {
        public final boolean sound;
        public final boolean vibrate;
        public final int ringer;
        public final String reason;

        Result(boolean sound, boolean vibrate, int ringer, String reason) {
            this.sound = sound;
            this.vibrate = vibrate;
            this.ringer = ringer;
            this.reason = reason;
        }
    }

    /**
     * 경보음을 울립니다.
     * @param key 같은 감지인지 구분하는 값(감지 id). 없으면 "".
     */
    public static synchronized Result play(Context context, String key) {
        Context ctx = context == null ? null : context.getApplicationContext();
        if (ctx == null) return new Result(false, false, AudioManager.RINGER_MODE_NORMAL, "no_context");

        int ringer = ringerMode(ctx);
        if (ringer == AudioManager.RINGER_MODE_SILENT) {
            // 무음 모드 — 소리도 진동도 내지 않습니다.
            stop();
            return new Result(false, false, ringer, "silent_mode");
        }

        long now = System.currentTimeMillis();
        String k = key == null ? "" : key;
        if (lastAt > 0L) {
            boolean sameAlert = !k.isEmpty() && k.equals(lastKey);
            if (now - lastAt < DEDUPE_MS) {
                return new Result(false, false, ringer, "duplicate");
            }
            if (sameAlert && now - lastAt < SAME_ALERT_MS) {
                return new Result(false, false, ringer, "duplicate");
            }
        }

        stop();

        boolean wantSound = ringer == AudioManager.RINGER_MODE_NORMAL && DetectionStore.soundOn(ctx);
        boolean wantVibrate = DetectionStore.vibrateOn(ctx);
        boolean played = wantSound && startSound(ctx);
        boolean vibrated = wantVibrate && startVibration(ctx);

        if (played || vibrated) {
            lastKey = k;
            lastAt = now;
            stopTask = new Runnable() {
                @Override public void run() { stop(); }
            };
            HANDLER.postDelayed(stopTask, MAX_MS);
        }

        String reason;
        if (played || vibrated) reason = "played";
        else if (ringer == AudioManager.RINGER_MODE_VIBRATE) reason = "ringer_mode";
        else reason = "sound_off";
        return new Result(played, vibrated, ringer, reason);
    }

    /** 소리·진동을 즉시 멈춥니다. */
    public static synchronized void stop() {
        if (stopTask != null) {
            try { HANDLER.removeCallbacks(stopTask); } catch (Throwable ignored) {}
            stopTask = null;
        }
        MediaPlayer mp = player;
        player = null;
        if (mp != null) {
            try { if (mp.isPlaying()) mp.stop(); } catch (Throwable ignored) {}
            try { mp.release(); } catch (Throwable ignored) {}
        }
        Vibrator vib = vibrator;
        vibrator = null;
        if (vib != null && vibrating) {
            vibrating = false;
            try { vib.cancel(); } catch (Throwable ignored) {}
        }
    }

    private static boolean startSound(Context ctx) {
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
            player = mp;
            return true;
        } catch (Throwable t) {
            player = null;
            return false;
        }
    }

    private static boolean startVibration(Context ctx) {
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
            vibrator = vib;
            vibrating = true;
            return true;
        } catch (Throwable t) {
            vibrator = null;
            vibrating = false;
            return false;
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

    public static String ringerName(int mode) {
        if (mode == AudioManager.RINGER_MODE_SILENT) return "silent";
        if (mode == AudioManager.RINGER_MODE_VIBRATE) return "vibrate";
        return "normal";
    }
}
