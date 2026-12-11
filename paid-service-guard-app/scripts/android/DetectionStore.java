/* 유료 부가서비스 경보 — 감지 기록·설정 저장소
 * ---------------------------------------------------------------------------
 * 모든 자료는 이 휴대폰의 앱 전용 저장 공간(SharedPreferences)에만 있습니다.
 * 서버로 보내는 코드는 이 앱 어디에도 없습니다.
 *
 * scripts/patch-android.py 가 android/app/src/main/java/com/ajtelecom/paidguard/
 * 로 복사합니다.
 */
package com.ajtelecom.paidguard;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.UUID;

public final class DetectionStore {

    public static final String PREFS = "paid_guard";

    private static final String KEY_DETECTIONS = "detections";
    private static final String KEY_EXCEPTIONS = "exceptions";
    private static final int MAX_DETECTIONS = 200;

    private DetectionStore() {}

    public static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /* ── 설정 ─────────────────────────────────────────────────────── */
    public static String prefKey(String name) {
        return "settings_" + name;
    }

    public static String getString(Context c, String name, String def) {
        String v = prefs(c).getString(prefKey(name), def);
        return v == null ? def : v;
    }

    public static void putString(Context c, String name, String value) {
        prefs(c).edit().putString(prefKey(name), value == null ? "" : value).apply();
    }

    public static boolean getBool(Context c, String name, boolean def) {
        return prefs(c).getBoolean(prefKey(name), def);
    }

    public static void putBool(Context c, String name, boolean value) {
        prefs(c).edit().putBoolean(prefKey(name), value).apply();
    }

    public static boolean guardOn(Context c) { return getBool(c, "guard", true); }
    public static boolean soundOn(Context c) { return getBool(c, "sound", true); }
    public static boolean vibrateOn(Context c) { return getBool(c, "vib", true); }
    public static boolean weeklyOn(Context c) { return getBool(c, "weekly", true); }

    /* ── 감지 기록 ────────────────────────────────────────────────── */
    public static JSONArray detections(Context c) {
        String raw = prefs(c).getString(KEY_DETECTIONS, "[]");
        try {
            JSONArray arr = new JSONArray(raw == null || raw.isEmpty() ? "[]" : raw);
            return arr;
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    public static void saveDetections(Context c, JSONArray arr) {
        prefs(c).edit().putString(KEY_DETECTIONS, arr.toString()).apply();
    }

    /** 새 감지 하나를 맨 앞에 넣고, 최대 보관 수를 넘으면 오래된 것부터 지운다. */
    public static JSONObject add(Context c, JSONObject detection) {
        JSONArray arr = detections(c);
        JSONArray out = new JSONArray();

        String id = detection.optString("id", "");
        if (id.isEmpty()) {
            id = UUID.randomUUID().toString();
            try { detection.put("id", id); } catch (JSONException ignored) {}
        }
        long ts = detection.optLong("ts", 0L);
        if (ts <= 0L) {
            ts = System.currentTimeMillis();
            try { detection.put("ts", ts); } catch (JSONException ignored) {}
        }
        if (detection.optString("status", "").isEmpty()) {
            try { detection.put("status", "pending"); } catch (JSONException ignored) {}
        }

        out.put(detection);
        for (int i = 0; i < arr.length() && out.length() < MAX_DETECTIONS; i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item == null) continue;
            if (id.equals(item.optString("id", ""))) continue;
            out.put(item);
        }
        saveDetections(c, out);
        return detection;
    }

    public static JSONObject findById(Context c, String id) {
        JSONArray arr = detections(c);
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item != null && id.equals(item.optString("id", ""))) return item;
        }
        return null;
    }

    public static void updateStatus(Context c, String id, String status) {
        JSONArray arr = detections(c);
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item == null || !id.equals(item.optString("id", ""))) continue;
            try { item.put("status", status); } catch (JSONException ignored) {}
        }
        saveDetections(c, arr);
    }

    public static void delete(Context c, String id) {
        JSONArray arr = detections(c);
        JSONArray out = new JSONArray();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item == null) continue;
            if (id.equals(item.optString("id", ""))) continue;
            out.put(item);
        }
        saveDetections(c, out);
    }

    public static void clearDetections(Context c) {
        prefs(c).edit().putString(KEY_DETECTIONS, "[]").apply();
    }

    /** 같은 앱에서 같은 내용의 알림이 30분 안에 또 오면 새 기록을 만들지 않는다. */
    public static boolean isDuplicate(Context c, String pkg, String text) {
        long from = System.currentTimeMillis() - 30L * 60L * 1000L;
        String norm = normalize(text);
        JSONArray arr = detections(c);
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item == null) continue;
            if (item.optLong("ts", 0L) < from) continue;
            if (!pkg.equals(item.optString("pkg", ""))) continue;
            if (norm.equals(normalize(item.optString("text", "")))) return true;
        }
        return false;
    }

    /** 최근 7일 감지 건수(매장 시연 기록은 빼고). */
    public static int countSince(Context c, long from) {
        int n = 0;
        JSONArray arr = detections(c);
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item == null) continue;
            if (item.optBoolean("test", false)) continue;
            if (item.optLong("ts", 0L) < from) continue;
            n++;
        }
        return n;
    }

    /* ── 정상 등록(다시 경보하지 않을 서비스) ─────────────────────── */
    public static JSONArray exceptions(Context c) {
        String raw = prefs(c).getString(KEY_EXCEPTIONS, "[]");
        try {
            return new JSONArray(raw == null || raw.isEmpty() ? "[]" : raw);
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    private static void saveExceptions(Context c, JSONArray arr) {
        prefs(c).edit().putString(KEY_EXCEPTIONS, arr.toString()).apply();
    }

    public static boolean isException(Context c, String sig) {
        if (sig == null || sig.isEmpty()) return false;
        JSONArray arr = exceptions(c);
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item != null && sig.equals(item.optString("sig", ""))) return true;
        }
        return false;
    }

    public static JSONArray addException(Context c, String sig, String name) {
        JSONArray arr = exceptions(c);
        if (!isException(c, sig)) {
            JSONObject item = new JSONObject();
            try {
                item.put("sig", sig);
                item.put("name", name == null ? "" : name);
                item.put("ts", System.currentTimeMillis());
            } catch (JSONException ignored) {}
            JSONArray out = new JSONArray();
            out.put(item);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject old = arr.optJSONObject(i);
                if (old != null) out.put(old);
            }
            saveExceptions(c, out);
            return out;
        }
        return arr;
    }

    public static JSONArray removeException(Context c, String sig) {
        JSONArray arr = exceptions(c);
        JSONArray out = new JSONArray();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject item = arr.optJSONObject(i);
            if (item == null) continue;
            if (sig.equals(item.optString("sig", ""))) continue;
            out.put(item);
        }
        saveExceptions(c, out);
        return out;
    }

    /* ── 도움 함수 ────────────────────────────────────────────────── */
    public static String normalize(String s) {
        if (s == null) return "";
        return s.replaceAll("\\s+", " ").trim();
    }

    /** 알림에서 서비스 이름으로 보여 줄 한 줄을 고른다. */
    public static String pickName(String title, String text) {
        if (text != null) {
            String[] lines = text.split("\n");
            for (String line : lines) {
                String t = line.trim();
                if (t.isEmpty()) continue;
                if (t.startsWith("[")) continue;
                if (t.contains("가입완료") || t.contains("가입 완료") || t.contains("승인")
                        || t.contains("결제") || t.contains("구독") || t.contains("신청")) {
                    return cleanName(t);
                }
            }
            for (String line : lines) {
                String t = line.trim();
                if (t.isEmpty() || t.startsWith("[")) continue;
                return cleanName(t);
            }
        }
        if (title != null && !title.trim().isEmpty()) return cleanName(title.trim());
        return "유료 알림";
    }

    private static String cleanName(String t) {
        String s = t;
        String[] tails = {" 가입완료", " 가입 완료", "가입완료", " 승인", " 안내", " 알림"};
        for (String tail : tails) {
            if (s.endsWith(tail)) s = s.substring(0, s.length() - tail.length()).trim();
        }
        if (s.length() > 60) s = s.substring(0, 60).trim();
        return s.isEmpty() ? t : s;
    }
}
