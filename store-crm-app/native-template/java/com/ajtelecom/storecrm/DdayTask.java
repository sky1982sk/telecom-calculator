package com.ajtelecom.storecrm;

/** 알람이 필요한 일정 한 건. 웹앱이 넘겨 준 값만 담는다(서버 없음). */
public class DdayTask {
    public String id = "";
    public String customerId = "";
    public String name = "";
    public String type = "";
    public String typeLabel = "일정";
    public String title = "";
    public String dueDate = "";

    /** 같은 일정은 언제나 같은 알림 ID — 갱신해서 다시 울리게 한다. */
    public int notificationId() {
        int h = 17;
        String key = id;
        for (int i = 0; i < key.length(); i++) {
            h = 31 * h + key.charAt(i);
        }
        h = h & 0x7fffffff;
        if (h < 1000) h += 1000;
        return h;
    }
}
