/* 어르신 연락처 안전금고 — 네이티브 플러그인
 * ---------------------------------------------------------------------------
 * 웹뷰만으로는 폰 주소록을 읽거나 쓸 수 없어서, Capacitor 플러그인으로 직접 만든다.
 * index.html 이 window.ContactVaultNative 로 이 플러그인을 부른다.
 *
 *   readContacts()                 폰 주소록의 (이름, 번호) 목록
 *   addContacts({contacts:[...]})  주소록에 추가(전화번호 기준 중복 방지)
 *   shareBackup({...})             백업 파일을 만들어 안드로이드 공유 시트로 넘김
 *   getItem/setItem/removeItem     금고 자료·비밀번호를 SharedPreferences 에 보관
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
import android.database.Cursor;
import android.net.Uri;
import android.provider.ContactsContract;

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
import java.util.List;
import java.util.Set;

@CapacitorPlugin(
    name = "ContactVault",
    permissions = {
        @Permission(alias = "read", strings = { Manifest.permission.READ_CONTACTS }),
        @Permission(alias = "write", strings = { Manifest.permission.WRITE_CONTACTS })
    }
)
public class ContactVaultPlugin extends Plugin {

    private static final String PREFS = "contact_vault";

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
                    JSObject o = new JSObject();
                    o.put("name", name == null ? "" : name.trim());
                    o.put("number", number.trim());
                    o.put("norm", normalize(number));
                    try {
                        arr.put(o);
                    } catch (Exception ignored) { }
                }
            }
        } catch (Exception e) {
            call.reject("연락처를 읽지 못했어요: " + e.getMessage(), "READ_FAILED");
            return;
        } finally {
            if (c != null) c.close();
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
        String subject = call.getString("subject", "어르신 연락처 안전금고 백업");
        String text = call.getString("text", "");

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

            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType(mime);
            send.putExtra(Intent.EXTRA_STREAM, uri);
            send.putExtra(Intent.EXTRA_SUBJECT, subject);
            if (text != null && !text.isEmpty()) send.putExtra(Intent.EXTRA_TEXT, text);
            send.setClipData(ClipData.newRawUri("", uri));
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);

            final Intent chooser = Intent.createChooser(send, "보낼 앱 선택");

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
}
