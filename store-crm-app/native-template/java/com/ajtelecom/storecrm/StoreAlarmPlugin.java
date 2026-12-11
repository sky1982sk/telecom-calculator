package com.ajtelecom.storecrm;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

import androidx.activity.result.ActivityResult;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

/**
 * 앱과 안드로이드 사이의 다리.
 *
 * 웹 화면(localStorage)은 그대로 두고, 앱에서만 필요한 것만 여기서 처리한다.
 *  - D-Day 반복 알람 예약(AlarmScheduler)
 *  - 알림 권한·정확한 알람·배터리 예외 상태와 설정 화면 열기
 *  - 백업 JSON 내보내기(공유 시트) / 가져오기(파일 선택기)
 *  - 알림 탭으로 들어온 고객 열기
 * 고객 정보는 기기 안(SharedPreferences·localStorage)에만 있고 어디로도 보내지 않는다.
 */
@CapacitorPlugin(
        name = "StoreAlarm",
        permissions = {
                @Permission(alias = "notifications", strings = {"android.permission.POST_NOTIFICATIONS"})
        }
)
public class StoreAlarmPlugin extends Plugin {

    /* ─────────────── 알람 동기화 ─────────────── */

    @PluginMethod
    public void sync(PluginCall call) {
        try {
            JSArray tasks = call.getArray("tasks");
            AlarmScheduler.saveTasks(getContext(), tasks == null ? "[]" : tasks.toString());
            AlarmScheduler.pruneNotifications(getContext());
            AlarmScheduler.reschedule(getContext());
            JSObject ret = statusObject();
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("알람을 예약하지 못했습니다: " + e.getMessage());
        }
    }

    @PluginMethod
    public void getStatus(PluginCall call) {
        call.resolve(statusObject());
    }

    /* ─────────────── 권한 ─────────────── */

    @PluginMethod
    public void requestNotifications(PluginCall call) {
        if (getPermissionState("notifications") != PermissionState.GRANTED) {
            requestPermissionForAlias("notifications", call, "notificationPermissionCallback");
            return;
        }
        call.resolve(statusObject());
    }

    @PermissionCallback
    private void notificationPermissionCallback(PluginCall call) {
        if (call != null) call.resolve(statusObject());
    }

    @PluginMethod
    public void openNotificationSettings(PluginCall call) {
        try {
            Intent i;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                i.putExtra(Settings.EXTRA_APP_PACKAGE, getContext().getPackageName());
            } else {
                i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                i.setData(Uri.parse("package:" + getContext().getPackageName()));
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
            call.resolve();
        } catch (Exception e) {
            call.reject("설정 화면을 열지 못했습니다: " + e.getMessage());
        }
    }

    @PluginMethod
    public void openExactAlarmSettings(PluginCall call) {
        try {
            Intent i;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                i = new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM);
                i.setData(Uri.parse("package:" + getContext().getPackageName()));
            } else {
                i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                i.setData(Uri.parse("package:" + getContext().getPackageName()));
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
            call.resolve();
        } catch (Exception e) {
            call.reject("설정 화면을 열지 못했습니다: " + e.getMessage());
        }
    }

    @PluginMethod
    public void openBatterySettings(PluginCall call) {
        try {
            Intent i = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
            call.resolve();
        } catch (Exception e) {
            call.reject("설정 화면을 열지 못했습니다: " + e.getMessage());
        }
    }

    /* ─────────────── 알림 테스트 ─────────────── */

    @PluginMethod
    public void testNotification(PluginCall call) {
        try {
            AlarmScheduler.ensureChannel(getContext());
            JSObject ret = statusObject();
            if (!AlarmScheduler.notificationsEnabled(getContext())) {
                ret.put("shown", false);
                call.resolve(ret);
                return;
            }
            AlarmScheduler.showTestNotification(getContext());
            ret.put("shown", true);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("알림을 띄우지 못했습니다: " + e.getMessage());
        }
    }

    /* ─────────────── 백업 파일 ─────────────── */

    @PluginMethod
    public void shareBackup(PluginCall call) {
        String text = call.getString("text");
        String filename = call.getString("filename", "store-crm-backup.json");
        if (text == null || text.isEmpty()) {
            call.reject("내보낼 내용이 없습니다.");
            return;
        }
        try {
            java.io.File dir = new java.io.File(getContext().getCacheDir(), "backup");
            if (!dir.exists() && !dir.mkdirs()) {
                call.reject("임시 폴더를 만들지 못했습니다.");
                return;
            }
            String safe = filename.replaceAll("[\\\\/:*?\"<>|]", "_");
            java.io.File f = new java.io.File(dir, safe);
            java.io.FileOutputStream out = new java.io.FileOutputStream(f);
            out.write(text.getBytes("UTF-8"));
            out.close();

            Uri uri = androidx.core.content.FileProvider.getUriForFile(
                    getContext(), getContext().getPackageName() + ".fileprovider", f);

            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType("application/json");
            send.putExtra(Intent.EXTRA_STREAM, uri);
            send.putExtra(Intent.EXTRA_SUBJECT, "휴대폰 매장 고객관리 백업");
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);

            Intent chooser = Intent.createChooser(send, "백업 파일 보내기");
            chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            getContext().startActivity(chooser);

            JSObject ret = new JSObject();
            ret.put("shared", true);
            ret.put("name", safe);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("백업 파일을 만들지 못했습니다: " + e.getMessage());
        }
    }

    @PluginMethod
    public void pickBackup(PluginCall call) {
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("*/*");
            intent.putExtra(Intent.EXTRA_MIME_TYPES,
                    new String[]{"application/json", "text/plain", "application/octet-stream"});
            startActivityForResult(call, intent, "pickBackupResult");
        } catch (Exception e) {
            call.reject("파일 선택기를 열지 못했습니다: " + e.getMessage());
        }
    }

    @ActivityCallback
    private void pickBackupResult(PluginCall call, ActivityResult result) {
        if (call == null) return;
        JSObject ret = new JSObject();
        try {
            if (result == null || result.getResultCode() != android.app.Activity.RESULT_OK
                    || result.getData() == null || result.getData().getData() == null) {
                ret.put("cancelled", true);
                call.resolve(ret);
                return;
            }
            Uri uri = result.getData().getData();
            java.io.InputStream in = getContext().getContentResolver().openInputStream(uri);
            if (in == null) {
                call.reject("파일을 열지 못했습니다.");
                return;
            }
            java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            int total = 0;
            while ((n = in.read(buf)) > 0) {
                total += n;
                if (total > 8 * 1024 * 1024) {
                    in.close();
                    call.reject("파일이 너무 큽니다(8MB 이하).");
                    return;
                }
                bos.write(buf, 0, n);
            }
            in.close();
            ret.put("text", bos.toString("UTF-8"));
            ret.put("name", displayName(uri));
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("파일을 읽지 못했습니다: " + e.getMessage());
        }
    }

    private String displayName(Uri uri) {
        String name = "backup.json";
        try {
            android.database.Cursor c = getContext().getContentResolver()
                    .query(uri, null, null, null, null);
            if (c != null) {
                int idx = c.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);
                if (c.moveToFirst() && idx >= 0) {
                    String v = c.getString(idx);
                    if (v != null && !v.isEmpty()) name = v;
                }
                c.close();
            }
        } catch (Exception ignored) { }
        return name;
    }

    /* ─────────────── 알림 탭으로 들어온 고객 ─────────────── */

    @PluginMethod
    public void consumeOpenTarget(PluginCall call) {
        JSObject ret = new JSObject();
        String cid = MainActivity.pendingCustomerId;
        String tid = MainActivity.pendingTaskId;
        MainActivity.pendingCustomerId = null;
        MainActivity.pendingTaskId = null;
        ret.put("customerId", cid);
        ret.put("taskId", tid);
        call.resolve(ret);
    }

    /* ─────────────── 상태 ─────────────── */

    private JSObject statusObject() {
        Context ctx = getContext();
        JSObject o = new JSObject();
        o.put("notifications", AlarmScheduler.notificationsEnabled(ctx));
        o.put("permission", String.valueOf(getPermissionState("notifications")));
        o.put("exactAlarm", AlarmScheduler.canScheduleExact(ctx));
        o.put("batteryExempt", isBatteryExempt(ctx));
        long next = AlarmScheduler.nextAt(ctx);
        o.put("nextAt", next);
        o.put("nextAtText", next > 0 ? AlarmScheduler.describe(next) : "");
        o.put("pendingCount", AlarmScheduler.loadTasks(ctx).size());
        o.put("dueCount", AlarmScheduler.dueTasks(ctx).size());
        o.put("weekendAlarms", AlarmScheduler.INCLUDE_WEEKEND);
        JSArray slots = new JSArray();
        for (int h : AlarmScheduler.SLOT_HOURS) slots.put(h);
        o.put("slotHours", slots);
        o.put("statusBarHeight", dimenPx(ctx, "status_bar_height"));
        o.put("navBarHeight", dimenPx(ctx, "navigation_bar_height"));
        return o;
    }

    private boolean isBatteryExempt(Context ctx) {
        try {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return true;
            PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
            return pm != null && pm.isIgnoringBatteryOptimizations(ctx.getPackageName());
        } catch (Exception e) {
            return false;
        }
    }

    private int dimenPx(Context ctx, String name) {
        try {
            int id = ctx.getResources().getIdentifier(name, "dimen", "android");
            return id > 0 ? ctx.getResources().getDimensionPixelSize(id) : 0;
        } catch (Exception e) {
            return 0;
        }
    }
}
