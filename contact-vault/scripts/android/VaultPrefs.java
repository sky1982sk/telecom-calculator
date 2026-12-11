/* 어르신 연락처 안전금고 — 알람·알림 쪽에서 읽는 설정
 * ---------------------------------------------------------------------------
 * 화면(www/index.html)은 금고 자료와 설정을 플러그인(ContactVaultPlugin)을 거쳐
 * SharedPreferences("contact_vault") 에 저장합니다.
 * 알람 수신기·부팅 수신기는 화면이 떠 있지 않아도 돌아가므로, 같은 파일을
 * 직접 읽고 씁니다. 키 이름과 기본값은 index.html 의 K_WEEKLY 와 맞춰야 합니다.
 *
 *   cvault.weekly.v1 = {"enabled": true}   매주 일요일 오전 10시 점검 알림
 *   값이 없으면 '켜짐'으로 봅니다(앱을 처음 켜면 주간 점검을 예약).
 */
package com.ajtelecom.contactvault;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

public final class VaultPrefs {

    public static final String FILE = "contact_vault";
    public static final String K_WEEKLY = "cvault.weekly.v1";

    private VaultPrefs() {}

    public static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    /** 주간 점검 알림이 켜져 있는지. 저장된 값이 없으면 켜짐. */
    public static boolean weeklyOn(Context c) {
        try {
            String raw = prefs(c).getString(K_WEEKLY, null);
            if (raw == null || raw.trim().isEmpty()) return true;
            return new JSONObject(raw).optBoolean("enabled", true);
        } catch (Throwable ignored) {
            return true;
        }
    }

    public static void setWeeklyOn(Context c, boolean on) {
        try {
            JSONObject o = new JSONObject();
            o.put("enabled", on);
            prefs(c).edit().putString(K_WEEKLY, o.toString()).apply();
        } catch (Throwable ignored) {
        }
    }
}
