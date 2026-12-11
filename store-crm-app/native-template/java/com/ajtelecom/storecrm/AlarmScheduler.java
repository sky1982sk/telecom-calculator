package com.ajtelecom.storecrm;

import android.app.AlarmManager;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.util.Log;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * D-Day 알람의 두뇌.
 *
 * - 웹앱은 '아직 처리하지 않은 일정'(dueDate 포함)을 {@link #saveTasks(Context, String)} 로 넘긴다.
 * - 예약 시각은 영업일(월~금) 10:00 · 12:00 · 14:00 · 16:00 · 18:00 — 요구사항의 '영업시간 중 2시간마다'.
 * - 알람이 울릴 때 그 시점의 날짜로 D-Day 여부를 다시 계산하므로,
 *   앱을 한동안 열지 않아도 예정일이 된 고객의 알람이 계속 울린다.
 * - 앱에서 [완료]를 누르면 그 일정이 넘어오지 않으므로 알림이 사라지고,
 *   미처리 일정이 하나도 없으면 알람 예약 자체를 취소한다.
 */
public final class AlarmScheduler {

    private static final String TAG = "StoreCrmAlarm";
    private static final String PREFS = "store_crm_alarm";
    private static final String KEY_TASKS = "tasks_json";
    private static final String KEY_NEXT_AT = "next_at";
    private static final String KEY_POSTED = "posted_ids";

    /** 영업시간 안의 알람 시각(시). 마지막 알람은 18시. */
    static final int[] SLOT_HOURS = {10, 12, 14, 16, 18};
    /** 주말에도 울릴지. 매장 주말 휴무·주말→월요일 이월 규칙에 맞춰 기본은 끔. */
    static final boolean INCLUDE_WEEKEND = false;

    static final String CHANNEL_ID = "dday_alarm";

    private AlarmScheduler() {}

    /* ─────────────── 저장 ─────────────── */

    static SharedPreferences prefs(Context ctx) {
        return ctx.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static void saveTasks(Context ctx, String json) {
        prefs(ctx).edit().putString(KEY_TASKS, json == null ? "[]" : json).apply();
    }

    static String loadTasksJson(Context ctx) {
        return prefs(ctx).getString(KEY_TASKS, "[]");
    }

    static List<DdayTask> loadTasks(Context ctx) {
        List<DdayTask> out = new ArrayList<>();
        String raw = loadTasksJson(ctx);
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                DdayTask t = new DdayTask();
                t.id = o.optString("id", "");
                t.customerId = o.optString("customerId", "");
                t.name = o.optString("name", "");
                t.type = o.optString("type", "");
                t.typeLabel = o.optString("typeLabel", "일정");
                t.title = o.optString("title", "");
                t.dueDate = o.optString("dueDate", "");
                if (t.id.isEmpty() || t.dueDate.length() != 10) continue;
                out.add(t);
            }
        } catch (Exception e) {
            Log.w(TAG, "일정 목록을 읽지 못했습니다: " + e.getMessage());
        }
        return out;
    }

    /* ─────────────── 날짜 ─────────────── */

    static String todayISO() {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
    }

    static int daysFromToday(String isoDate) {
        try {
            SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
            f.setLenient(false);
            Date due = f.parse(isoDate);
            Date today = f.parse(todayISO());
            if (due == null || today == null) return 0;
            long diff = due.getTime() - today.getTime();
            return (int) Math.round(diff / 86400000.0);
        } catch (Exception e) {
            return 0;
        }
    }

    /** D-Day 가 된(오늘이 예정일이거나 이미 지난) 일정만. */
    static List<DdayTask> dueTasks(Context ctx) {
        String today = todayISO();
        List<DdayTask> out = new ArrayList<>();
        for (DdayTask t : loadTasks(ctx)) {
            if (t.dueDate.compareTo(today) <= 0) out.add(t);
        }
        return out;
    }

    /* ─────────────── 예약 ─────────────── */

    /** 오늘 또는 다음 영업일의 다음 알람 시각(ms). */
    static long nextSlotMillis() {
        return nextSlotMillisFrom(System.currentTimeMillis());
    }

    /** 기준 시각을 넘겨 계산하는 버전 — 테스트(tests/native)에서 쓴다. */
    static long nextSlotMillisFrom(long nowMillis) {
        Calendar now = Calendar.getInstance();
        now.setTimeInMillis(nowMillis);
        for (int dayOffset = 0; dayOffset < 10; dayOffset++) {
            Calendar day = (Calendar) now.clone();
            day.add(Calendar.DAY_OF_YEAR, dayOffset);
            int dow = day.get(Calendar.DAY_OF_WEEK);
            boolean weekend = (dow == Calendar.SATURDAY || dow == Calendar.SUNDAY);
            if (weekend && !INCLUDE_WEEKEND) continue;
            for (int hour : SLOT_HOURS) {
                Calendar slot = (Calendar) day.clone();
                slot.set(Calendar.HOUR_OF_DAY, hour);
                slot.set(Calendar.MINUTE, 0);
                slot.set(Calendar.SECOND, 5);
                slot.set(Calendar.MILLISECOND, 0);
                if (slot.getTimeInMillis() > nowMillis + 2000L) {
                    return slot.getTimeInMillis();
                }
            }
        }
        // 여기까지 오지 않지만, 안전하게 2시간 뒤로 잡는다.
        return nowMillis + 2L * 60L * 60L * 1000L;
    }

    static String describe(long millis) {
        return new SimpleDateFormat("M월 d일(E) HH:mm", Locale.KOREAN).format(new Date(millis));
    }

    /* ─────────────── 알림 채널 ─────────────── */

    static void ensureChannel(Context ctx) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel ch = nm.getNotificationChannel(CHANNEL_ID);
        if (ch == null) {
            ch = new NotificationChannel(CHANNEL_ID, "D-Day 알람", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("해지·수금 예정일이 된 고객을 알려 줍니다. 앱에서 완료를 누르면 꺼집니다.");
            ch.enableVibration(true);
            ch.setLockscreenVisibility(NotificationCompat.VISIBILITY_PRIVATE);
            nm.createNotificationChannel(ch);
        }
    }

    static boolean notificationsEnabled(Context ctx) {
        return NotificationManagerCompat.from(ctx).areNotificationsEnabled();
    }

    /* ─────────────── AlarmManager ─────────────── */

    private static PendingIntent tickIntent(Context ctx) {
        Intent i = new Intent(ctx, DdayAlarmReceiver.class);
        i.setAction(DdayAlarmReceiver.ACTION_TICK);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(ctx, 1001, i, flags);
    }

    static boolean canScheduleExact(Context ctx) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return false;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) return am.canScheduleExactAlarms();
        return true;
    }

    /** 미처리 일정이 있으면 다음 알람을 잡고, 없으면 예약을 취소한다. */
    static long reschedule(Context ctx) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return 0L;
        PendingIntent pi = tickIntent(ctx);
        if (loadTasks(ctx).isEmpty()) {
            am.cancel(pi);
            prefs(ctx).edit().putLong(KEY_NEXT_AT, 0L).apply();
            return 0L;
        }
        long at = nextSlotMillis();
        try {
            if (canScheduleExact(ctx)) {
                am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            } else {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            }
            prefs(ctx).edit().putLong(KEY_NEXT_AT, at).apply();
        } catch (SecurityException e) {
            Log.w(TAG, "정확한 알람 권한이 없어 대략 시각으로 예약합니다: " + e.getMessage());
            try {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
                prefs(ctx).edit().putLong(KEY_NEXT_AT, at).apply();
            } catch (Exception e2) {
                prefs(ctx).edit().putLong(KEY_NEXT_AT, 0L).apply();
                return 0L;
            }
        } catch (Exception e) {
            Log.w(TAG, "알람을 예약하지 못했습니다: " + e.getMessage());
            return 0L;
        }
        return at;
    }

    static long nextAt(Context ctx) {
        return prefs(ctx).getLong(KEY_NEXT_AT, 0L);
    }

    /* ─────────────── 알림 띄우기 ─────────────── */

    /** D-Day 가 된 일정마다 알림 한 건. 같은 일정은 같은 알림 ID로 갱신하며 다시 울린다. */
    static int notifyDue(Context ctx) {
        ensureChannel(ctx);
        if (!notificationsEnabled(ctx)) {
            Log.i(TAG, "알림이 꺼져 있어 이번 차례는 건너뜁니다.");
            return 0;
        }
        List<DdayTask> due = dueTasks(ctx);
        NotificationManagerCompat nm = NotificationManagerCompat.from(ctx);
        java.util.Set<String> posted = new java.util.HashSet<>();
        int count = 0;

        for (DdayTask t : due) {
            int nid = t.notificationId();
            int dplus = daysFromToday(t.dueDate) * -1; // 0=오늘, 1=D+1 …
            String when = dplus <= 0 ? "오늘" : ("D+" + dplus);
            String head = (t.name.isEmpty() ? "고객" : t.name) + " · " + t.typeLabel + " (" + when + ")";
            String body = (t.title.isEmpty() ? t.typeLabel : t.title)
                    + " — 예정일 " + t.dueDate + ". 앱에서 [완료]를 누르면 이 알림이 꺼집니다.";

            Intent open = new Intent(ctx, MainActivity.class);
            open.setAction("com.ajtelecom.storecrm.OPEN_TASK");
            open.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            open.putExtra("customerId", t.customerId);
            open.putExtra("taskId", t.id);

            PendingIntent content = PendingIntent.getActivity(
                    ctx, 2000 + nid, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_IMMUTABLE : 0));

            NotificationCompat.Builder b = new NotificationCompat.Builder(ctx, CHANNEL_ID)
                    .setSmallIcon(R.drawable.ic_stat_dday)
                    .setContentTitle(head)
                    .setContentText(body)
                    .setStyle(new NotificationCompat.BigTextStyle().bigText(body))
                    .setContentIntent(content)
                    .setAutoCancel(true)
                    .setOnlyAlertOnce(false)
                    .setCategory(NotificationCompat.CATEGORY_REMINDER)
                    .setPriority(NotificationCompat.PRIORITY_HIGH)
                    .setGroup("storecrm_dday")
                    .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                    .setWhen(System.currentTimeMillis())
                    .setShowWhen(true);

            try {
                nm.notify(nid, b.build());
                posted.add(String.valueOf(nid));
                count++;
            } catch (SecurityException e) {
                Log.w(TAG, "알림 권한이 없습니다: " + e.getMessage());
                break;
            }
        }

        // 처리가 끝나 더 이상 D-Day 가 아닌 일정의 알림은 지운다.
        java.util.Set<String> before = prefs(ctx).getStringSet(KEY_POSTED, new java.util.HashSet<String>());
        for (String old : new java.util.HashSet<>(before)) {
            if (posted.contains(old)) continue;
            try {
                nm.cancel(Integer.parseInt(old));
            } catch (Exception ignored) { }
        }
        prefs(ctx).edit().putStringSet(KEY_POSTED, posted).apply();
        return count;
    }

    /** 앱에서 완료 처리한 일정의 알림만 지운다(새 알림은 띄우지 않음 — 앱을 보는 중이므로). */
    static void pruneNotifications(Context ctx) {
        NotificationManagerCompat nm = NotificationManagerCompat.from(ctx);
        java.util.Set<String> still = new java.util.HashSet<>();
        for (DdayTask t : dueTasks(ctx)) still.add(String.valueOf(t.notificationId()));
        java.util.Set<String> before = new java.util.HashSet<>(
                prefs(ctx).getStringSet(KEY_POSTED, new java.util.HashSet<String>()));
        for (String old : before) {
            if (still.contains(old)) continue;
            try {
                nm.cancel(Integer.parseInt(old));
            } catch (Exception ignored) { }
        }
        prefs(ctx).edit().putStringSet(KEY_POSTED, still).apply();
    }

    /** 알림이 실제로 뜨는지 확인하는 테스트 알림. */
    static void showTestNotification(Context ctx) {
        ensureChannel(ctx);
        Intent open = new Intent(ctx, MainActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) flags |= PendingIntent.FLAG_IMMUTABLE;
        PendingIntent pi = PendingIntent.getActivity(ctx, 9009, open, flags);
        NotificationCompat.Builder b = new NotificationCompat.Builder(ctx, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_stat_dday)
                .setContentTitle("알림 테스트")
                .setContentText("이 알림이 보이면 D-Day 알람도 정상입니다. (테스트 알림은 30초 뒤 사라집니다)")
                .setStyle(new NotificationCompat.BigTextStyle().bigText("이 알림이 보이면 D-Day 알람도 정상입니다. 영업일 10·12·14·16·18시에 미처리 고객을 알려 줍니다."))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setTimeoutAfter(30000L);
        NotificationManagerCompat.from(ctx).notify(9999, b.build());
    }

    static void cancelAllNotifications(Context ctx) {
        NotificationManagerCompat nm = NotificationManagerCompat.from(ctx);
        java.util.Set<String> before = prefs(ctx).getStringSet(KEY_POSTED, new java.util.HashSet<String>());
        for (String old : new java.util.HashSet<>(before)) {
            try {
                nm.cancel(Integer.parseInt(old));
            } catch (Exception ignored) { }
        }
        prefs(ctx).edit().putStringSet(KEY_POSTED, new java.util.HashSet<String>()).apply();
    }
}

