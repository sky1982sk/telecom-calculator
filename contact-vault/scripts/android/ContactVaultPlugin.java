/* 어르신 연락처 안전금고 — 네이티브 플러그인
 * ---------------------------------------------------------------------------
 * 웹뷰만으로는 폰 주소록을 읽거나 쓸 수 없어서, Capacitor 플러그인으로 직접 만든다.
 * index.html 이 window.ContactVaultNative 로 이 플러그인을 부른다.
 *
 *   readContacts()                 폰 주소록의 (이름, 번호) 목록
 *   addContacts({contacts:[...]})  주소록에 추가(전화번호 기준 중복 방지)
 *   shareBackup({...})             백업 파일을 만들어 안드로이드 공유 시트로 넘김
 *   shareText({text, subject})     짧은 글(안심 소식)을 공유 시트로 넘김
 *   getItem/setItem/removeItem     금고 자료·비밀번호를 SharedPreferences 에 보관
 *   getWeeklyState()               주간 점검 알림 설정·알림 권한 상태
 *   setWeeklyCheck({enabled})      주간 점검 알림 켜기/끄기(켤 때 알림 권한 요청)
 *   openNotificationSettings()     폰 설정의 이 앱 알림 화면 열기
 *   takePendingAction()            알림을 눌러 들어온 경우 'weekly_check' 를 한 번 돌려줌
 *
 * 이 파일은 scripts/patch-android.py 가 android/ 프로젝트 안으로 복사한다.
 * (android/ 폴더는 CI 에서 `npx cap add android` 로 새로 만들기 때문에 원본은 여기에 둔다)
 */
package com.ajtelecom.contactvault;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ContentProviderOperation;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.provider.ContactsContract;
import android.provider.Settings;

import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.FileProvider;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Set;

@CapacitorPlugin(
    name = "ContactVault",
    permissions = {
        @Permission(alias = "read", strings = { Manifest.permission.READ_CONTACTS }),
        @Permission(alias = "write", strings = { Manifest.permission.WRITE_CONTACTS }),
        @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS })
    }
)
public class ContactVaultPlugin extends Plugin {

    private static final String PREFS = "contact_vault";

    /* 알림을 눌러 앱이 열렸을 때 화면에 알려 줄 동작. 한 번 읽으면 지웁니다. */
    private static volatile String pendingAction = "";

    public static void setPendingAction(String action) {
        pendingAction = action == null ? "" : action;
    }

    private SharedPreferences prefs() {
        return getContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /* ── 전화번호 정리(비교용) ───────────────────────────────────────── */
    private static String normalize(String raw) {
        if (raw == null) return "";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < raw.length(); i++) {
            char ch = raw.charAt(i);
            if (ch >= '0' && ch <= '9') sb.append(ch);
        }
        String d = sb.toString();
        if (d.startsWith("82") && d.length() >= 11) d = "0" + d.substring(2);
        return d;
    }

    /* ── 주소록 읽기 ─────────────────────────────────────────────────── */
    @PluginMethod
    public void readContacts(PluginCall call) {
        if (getPermissionState("read") != PermissionState.GRANTED) {
            requestPermissionForAlias("read", call, "readPermissionCallback");
            return;
        }
        doReadContacts(call);
    }

    @PermissionCallback
    private void readPermissionCallback(PluginCall call) {
        if (getPermissionState("read") == PermissionState.GRANTED) {
            doReadContacts(call);
        } else {
            call.reject("연락처를 읽으려면 권한이 필요해요", "PERMISSION_DENIED");
        }
    }

    private void doReadContacts(PluginCall call) {
        JSArray arr = new JSArray();
        /* 전화번호 하나를 한 사람으로 센다.
         * 안드로이드 주소록(CommonDataKinds.Phone)은 같은 번호가 구글·삼성·카카오 계정마다
         * 따로 들어 있으면 여러 줄로 나온다. 그래서 줄 수(805)가 실제 번호 수(680)보다 컸다.
         * 금고는 normalize 한 번호를 하나로 저장하므로, 읽을 때도 같은 기준으로 합쳐야
         * 화면의 '내 폰 연락처' 와 '금고 보관 중' 숫자가 같아진다. */
        LinkedHashMap<String, JSObject> byNumber = new LinkedHashMap<>();
        Cursor c = null;
        try {
            ContentResolver cr = getContext().getContentResolver();
            c = cr.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                new String[] {
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                    ContactsContract.CommonDataKinds.Phone.NUMBER
                },
                null, null, null
            );
            if (c != null) {
                int nameIdx = c.getColumnIndex(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME);
                int numIdx = c.getColumnIndex(ContactsContract.CommonDataKinds.Phone.NUMBER);
                while (c.moveToNext()) {
                    String name = nameIdx >= 0 ? c.getString(nameIdx) : "";
                    String number = numIdx >= 0 ? c.getString(numIdx) : "";
                    if (number == null || number.trim().isEmpty()) continue;
                    String key = normalize(number);
                    if (key.length() < 4) continue;   /* www/index.html 과 같은 기준(4자리 미만 제외) */
                    String niceName = name == null ? "" : name.trim();
                    JSObject got = byNumber.get(key);
                    if (got == null) {
                        JSObject o = new JSObject();
                        o.put("name", niceName);
                        o.put("number", number.trim());
                        o.put("norm", key);
                        byNumber.put(key, o);
                    } else if (got.optString("name", "").isEmpty() && !niceName.isEmpty()) {
                        /* 이름 없는 줄이 먼저 잡혔으면 이름 있는 줄의 이름을 쓴다 */
                        got.put("name", niceName);
                    }
                }
            }
        } catch (Exception e) {
            call.reject("연락처를 읽지 못했어요: " + e.getMessage(), "READ_FAILED");
            return;
        } finally {
            if (c != null) c.close();
        }
        for (JSObject o : byNumber.values()) {
            try {
                arr.put(o);
            } catch (Exception ignored) { }
        }
        JSObject ret = new JSObject();
        ret.put("contacts", arr);
        call.resolve(ret);
    }

    private Set<String> readExistingNumbers() {
        Set<String> out = new HashSet<>();
        Cursor c = null;
        try {
            c = getContext().getContentResolver().query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                new String[] { ContactsContract.CommonDataKinds.Phone.NUMBER },
                null, null, null
            );
            if (c != null) {
                while (c.moveToNext()) {
                    String n = c.getString(0);
                    String k = normalize(n);
                    if (!k.isEmpty()) out.add(k);
                }
            }
        } catch (Exception ignored) {
        } finally {
            if (c != null) c.close();
        }
        return out;
    }

    /* ── 주소록에 추가(지워진 연락처 되살리기) ──────────────────────── */
    @PluginMethod
    public void addContacts(PluginCall call) {
        if (getPermissionState("write") != PermissionState.GRANTED) {
            requestPermissionForAlias("write", call, "writePermissionCallback");
            return;
        }
        doAddContacts(call);
    }

    @PermissionCallback
    private void writePermissionCallback(PluginCall call) {
        if (getPermissionState("write") == PermissionState.GRANTED) {
            doAddContacts(call);
        } else {
            call.reject("주소록에 넣으려면 권한이 필요해요", "PERMISSION_DENIED");
        }
    }

    private void doAddContacts(PluginCall call) {
        JSArray input = call.getArray("contacts");
        if (input == null) {
            call.reject("연락처 목록이 없어요", "BAD_ARGS");
            return;
        }

        List<JSONObject> rows = new ArrayList<>();
        for (int i = 0; i < input.length(); i++) {
            try {
                rows.add(input.getJSONObject(i));
            } catch (Exception ignored) { }
        }

        Set<String> existing = readExistingNumbers();
        int added = 0, skipped = 0, failed = 0;

        ContentResolver cr = getContext().getContentResolver();
        for (JSONObject o : rows) {
            String name = o.optString("name", "").trim();
            String number = o.optString("number", "").trim();
            String key = normalize(number);
            if (key.isEmpty() || key.length() < 4) { failed++; continue; }
            if (existing.contains(key)) { skipped++; continue; }

            try {
                ArrayList<ContentProviderOperation> ops = new ArrayList<>();
                int rawIndex = ops.size();
                ops.add(
                    ContentProviderOperation.newInsert(ContactsContract.RawContacts.CONTENT_URI)
                        .withValue(ContactsContract.RawContacts.ACCOUNT_TYPE, null)
                        .withValue(ContactsContract.RawContacts.ACCOUNT_NAME, null)
                        .build()
                );
                if (!name.isEmpty()) {
                    ops.add(
                        ContentProviderOperation.newInsert(ContactsContract.Data.CONTENT_URI)
                            .withValueBackReference(ContactsContract.Data.RAW_CONTACT_ID, rawIndex)
                            .withValue(ContactsContract.Data.MIMETYPE, ContactsContract.CommonDataKinds.StructuredName.CONTENT_ITEM_TYPE)
                            .withValue(ContactsContract.CommonDataKinds.StructuredName.DISPLAY_NAME, name)
                            .build()
                    );
                }
                ops.add(
                    ContentProviderOperation.newInsert(ContactsContract.Data.CONTENT_URI)
                        .withValueBackReference(ContactsContract.Data.RAW_CONTACT_ID, rawIndex)
                        .withValue(ContactsContract.Data.MIMETYPE, ContactsContract.CommonDataKinds.Phone.CONTENT_ITEM_TYPE)
                        .withValue(ContactsContract.CommonDataKinds.Phone.NUMBER, number)
                        .withValue(ContactsContract.CommonDataKinds.Phone.TYPE, ContactsContract.CommonDataKinds.Phone.TYPE_MOBILE)
                        .build()
                );
                cr.applyBatch(ContactsContract.AUTHORITY, ops);
                existing.add(key);
                added++;
            } catch (Exception e) {
                failed++;
            }
        }

        JSObject ret = new JSObject();
        ret.put("added", added);
        ret.put("skipped", skipped);
        ret.put("failed", failed);
        call.resolve(ret);
    }

    /* ── 백업 파일 만들어 공유 시트(카카오톡 등)로 넘기기 ───────────── */
    @PluginMethod
    public void shareBackup(final PluginCall call) {
        String filename = call.getString("filename", "contact-vault-backup.txt");
        String content = call.getString("content", "");
        String mime = call.getString("mimeType", "text/plain");

        try {
            File dir = new File(getContext().getCacheDir(), "backup");
            if (!dir.exists() && !dir.mkdirs()) throw new Exception("폴더를 만들지 못함");
            String safeName = filename.replaceAll("[\\\\/:*?\"<>|]", "_");
            final File out = new File(dir, safeName);

            FileOutputStream fos = new FileOutputStream(out);
            fos.write(content.getBytes(Charset.forName("UTF-8")));
            fos.flush();
            fos.close();

            String authority = getContext().getPackageName() + ".fileprovider";
            Uri uri = FileProvider.getUriForFile(getContext(), authority, out);

            /* 카카오톡은 같은 인텐트에 EXTRA_TEXT 가 들어 있으면 그 글만 보내고
             * EXTRA_STREAM 파일은 버린다(텍스트만 가던 원인).
             * 파일을 보낼 때는 EXTRA_TEXT·EXTRA_SUBJECT 를 넣지 않고
             * EXTRA_STREAM + ClipData + 읽기 권한만 넘긴다. */
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType(mime);
            send.putExtra(Intent.EXTRA_STREAM, uri);
            send.setClipData(ClipData.newUri(getContext().getContentResolver(), safeName, uri));
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);

            /* 공유 시트에 뜨는 앱들에 파일 읽기 권한을 미리 준다
             * (클립데이터로도 전달되지만 삼성 파일·구글 드라이브 등은 미리 줘야 열린다) */
            try {
                PackageManager pm = getContext().getPackageManager();
                List<ResolveInfo> targets = pm.queryIntentActivities(send, 0);
                for (ResolveInfo ri : targets) {
                    if (ri.activityInfo != null && ri.activityInfo.packageName != null) {
                        getContext().grantUriPermission(
                            ri.activityInfo.packageName,
                            uri,
                            Intent.FLAG_GRANT_READ_URI_PERMISSION
                        );
                    }
                }
            } catch (Exception ignored) { }

            final Intent chooser = Intent.createChooser(send, "보낼 앱 선택");
            chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);

            Activity activity = getActivity();
            if (activity == null) {
                chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(chooser);
                JSObject ret = new JSObject();
                ret.put("ok", true);
                call.resolve(ret);
                return;
            }

            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        activity.startActivity(chooser);
                        JSObject ret = new JSObject();
                        ret.put("ok", true);
                        ret.put("path", out.getAbsolutePath());
                        call.resolve(ret);
                    } catch (Exception e) {
                        call.reject("공유 화면을 열지 못했어요: " + e.getMessage(), "SHARE_FAILED");
                    }
                }
            });
        } catch (Exception e) {
            call.reject("백업 파일을 만들지 못했어요: " + e.getMessage(), "SHARE_FAILED");
        }
    }

    /* ── 금고 자료·비밀번호 보관 ────────────────────────────────────── */
    @PluginMethod
    public void getItem(PluginCall call) {
        String key = call.getString("key");
        if (key == null) {
            call.reject("key 가 필요해요", "BAD_ARGS");
            return;
        }
        String value = prefs().getString(key, null);
        JSObject ret = new JSObject();
        ret.put("value", value == null ? JSONObject.NULL : value);
        call.resolve(ret);
    }

    @PluginMethod
    public void setItem(PluginCall call) {
        String key = call.getString("key");
        String value = call.getString("value");
        if (key == null || value == null) {
            call.reject("key 와 value 가 필요해요", "BAD_ARGS");
            return;
        }
        prefs().edit().putString(key, value).apply();
        JSObject ret = new JSObject();
        ret.put("ok", true);
        call.resolve(ret);
    }

    @PluginMethod
    public void removeItem(PluginCall call) {
        String key = call.getString("key");
        if (key == null) {
            call.reject("key 가 필요해요", "BAD_ARGS");
            return;
        }
        prefs().edit().remove(key).apply();
        JSObject ret = new JSObject();
        ret.put("ok", true);
        call.resolve(ret);
    }

    /* ── 짧은 글 공유 (자녀에게 안심 소식 보내기) ────────────────────── */
    @PluginMethod
    public void shareText(final PluginCall call) {
        String text = call.getString("text", "");
        String subject = call.getString("subject", "연락처 안전 점검 소식");
        if (text == null) text = "";

        try {
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType("text/plain");
            send.putExtra(Intent.EXTRA_SUBJECT, subject);
            send.putExtra(Intent.EXTRA_TEXT, text);

            final Intent chooser = Intent.createChooser(send, "보낼 앱 선택");
            Activity activity = getActivity();
            if (activity == null) {
                chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(chooser);
            } else {
                activity.startActivity(chooser);
            }
            JSObject ret = new JSObject();
            ret.put("ok", true);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("보내기 화면을 열지 못했어요: " + e.getMessage(), "SHARE_FAILED");
        }
    }

    /* ── 주간 점검 알림 설정 ────────────────────────────────────────── */
    @PluginMethod
    public void getWeeklyState(PluginCall call) {
        resolveWeeklyState(call);
    }

    @PluginMethod
    public void setWeeklyCheck(PluginCall call) {
        boolean enabled = Boolean.TRUE.equals(call.getBoolean("enabled", Boolean.TRUE));
        VaultPrefs.setWeeklyOn(getContext(), enabled);

        if (enabled) {
            VaultNotifier.ensureChannels(getContext());
            WeeklyCheckScheduler.schedule(getContext());
            /* 알림 표시 권한은 Android 13(API 33)+ 에서만 물어본다. 그 아래는 설치 때 허용된다. */
            if (Build.VERSION.SDK_INT >= 33
                    && getPermissionState("notifications") != PermissionState.GRANTED) {
                requestPermissionForAlias("notifications", call, "notificationPermissionCallback");
                return;
            }
        } else {
            WeeklyCheckScheduler.cancel(getContext());
        }
        resolveWeeklyState(call);
    }

    @PermissionCallback
    private void notificationPermissionCallback(PluginCall call) {
        /* 권한을 거절해도 설정은 켜진 상태로 둡니다(나중에 설정에서 켜면 동작). */
        resolveWeeklyState(call);
    }

    private void resolveWeeklyState(PluginCall call) {
        Context ctx = getContext();
        boolean enabled = VaultPrefs.weeklyOn(ctx);
        boolean granted = (Build.VERSION.SDK_INT < 33)
            || getPermissionState("notifications") == PermissionState.GRANTED;
        boolean shown = true;
        try {
            shown = NotificationManagerCompat.from(ctx).areNotificationsEnabled();
        } catch (Throwable ignored) {
        }
        JSObject ret = new JSObject();
        ret.put("enabled", enabled);
        ret.put("notifications", granted);
        ret.put("notificationsEnabled", shown);
        call.resolve(ret);
    }

    /** 알림 표시 권한을 다시 요청(설정 화면의 '알림 켜기'). */
    @PluginMethod
    public void requestNotificationPermission(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33
                || getPermissionState("notifications") == PermissionState.GRANTED) {
            resolveWeeklyState(call);
            return;
        }
        requestPermissionForAlias("notifications", call, "notificationPermissionCallback");
    }

    /** 폰 설정의 이 앱 알림 화면을 연다(한 번 거절해 다시 묻지 못할 때). */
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
            JSObject ret = new JSObject();
            ret.put("ok", true);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("설정 화면을 열지 못했어요", "OPEN_FAILED");
        }
    }

    /* ── 알림을 눌러 들어온 동작 꺼내기 ─────────────────────────────── */
    @PluginMethod
    public void takePendingAction(PluginCall call) {
        String action = pendingAction;
        pendingAction = "";
        JSObject ret = new JSObject();
        ret.put("action", action == null ? "" : action);
        call.resolve(ret);
    }
}
