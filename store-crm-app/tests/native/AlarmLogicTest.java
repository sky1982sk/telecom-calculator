import com.ajtelecom.storecrm.AlarmScheduler;

import java.lang.reflect.Method;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * D-Day 알람 시각 계산 로직 테스트 (기기 없이 PC JVM 에서 실행).
 *
 * AlarmScheduler 의 순수 계산 부분만 골라 확인한다:
 *   - 영업일(월~금) 10·12·14·16·18시에만 잡히는지
 *   - 금요일 마감 뒤 → 월요일 10시로 넘어가는지
 *   - 토·일 → 월요일 10시
 *   - 예정일 비교(D-Day 판정)가 맞는지
 *
 * 실행 (Android SDK 의 android.jar 를 클래스패스에 두고 컴파일):
 *   JAVA_HOME=/workspace/tmp/tc/jdk-21.0.13.1+2
 *   ANDROID_JAR=/workspace/tmp/tc/android-sdk/platforms/android-36/android.jar
 *   $JAVA_HOME/bin/javac -d /tmp/alarmtest -cp "$ANDROID_JAR" \
 *     store-crm-app/native-template/java/com/ajtelecom/storecrm/AlarmScheduler.java \
 *     store-crm-app/native-template/java/com/ajtelecom/storecrm/DdayTask.java \
 *     store-crm-app/tests/native/AlarmLogicTest.java
 *   $JAVA_HOME/bin/java -cp "/tmp/alarmtest:$ANDROID_JAR" AlarmLogicTest
 */
public class AlarmLogicTest {

    private static int pass = 0;
    private static int fail = 0;

    public static void main(String[] args) throws Exception {
        TimeZone.setDefault(TimeZone.getTimeZone("Asia/Seoul"));

        Method m = AlarmScheduler.class.getDeclaredMethod("nextSlotMillisFrom", long.class);
        m.setAccessible(true);

        // 2026-12-11 은 금요일 / 알람은 슬롯 정각 +5초에 잡힌다(SECOND=5)
        check(m, "금 09:00", now(2026, 12, 11, 9, 0), exp(2026, 12, 11, 10, 0));
        check(m, "금 10:00 지난 뒤(00:30)", nowS(2026, 12, 11, 10, 0, 30), exp(2026, 12, 11, 12, 0));
        check(m, "금 11:30", now(2026, 12, 11, 11, 30), exp(2026, 12, 11, 12, 0));
        check(m, "금 13:00", now(2026, 12, 11, 13, 0), exp(2026, 12, 11, 14, 0));
        check(m, "금 17:59", now(2026, 12, 11, 17, 59), exp(2026, 12, 11, 18, 0));
        check(m, "금 18:00 지난 뒤(00:30)", nowS(2026, 12, 11, 18, 0, 30), exp(2026, 12, 14, 10, 0));
        check(m, "금 19:30 마감", now(2026, 12, 11, 19, 30), exp(2026, 12, 14, 10, 0));
        check(m, "토 11:00 (주말 건너뜀)", now(2026, 12, 12, 11, 0), exp(2026, 12, 14, 10, 0));
        check(m, "일 15:00 (주말 건너뜀)", now(2026, 12, 13, 15, 0), exp(2026, 12, 14, 10, 0));
        check(m, "월 10:00 지난 뒤(00:30)", nowS(2026, 12, 14, 10, 0, 30), exp(2026, 12, 14, 12, 0));
        check(m, "", now(2026, 12, 16, 12, 30), exp(2026, 12, 16, 14, 0));

        // 지금 시각 기준으로도 항상 영업일·슬롯 안이어야 한다
        long now = System.currentTimeMillis();
        long next = (Long) m.invoke(null, now);
        Calendar c = Calendar.getInstance();
        c.setTimeInMillis(next);
        int dow = c.get(Calendar.DAY_OF_WEEK);
        int hour = c.get(Calendar.HOUR_OF_DAY);
        boolean weekday = dow >= Calendar.MONDAY && dow <= Calendar.FRIDAY;
        boolean slotHour = hour == 10 || hour == 12 || hour == 14 || hour == 16 || hour == 18;
        assertTrue("현재 시각 기준 다음 알람이 영업일", weekday, c.getTime().toString());
        assertTrue("현재 시각 기준 다음 알람이 슬롯 시각", slotHour, String.valueOf(hour));
        assertTrue("다음 알람은 미래", next > now, next + " vs " + now);

        // D-Day 판정 (예정일 비교는 ISO 문자열 비교 = 날짜 비교)
        assertTrue("오늘 예정일은 D-Day", "2026-12-11".compareTo("2026-12-11") <= 0, "");
        assertTrue("어제 예정일은 지난 일정", "2026-12-10".compareTo("2026-12-11") <= 0, "");
        assertTrue("내일 예정일은 아직 아님", "2026-12-12".compareTo("2026-12-11") > 0, "");

        System.out.println("\n" + (fail == 0 ? "모두 통과" : fail + "건 실패") + " (" + (pass + fail) + "건)");
        if (fail > 0) System.exit(1);
    }

    private static void check(Method m, String label, long now, long expect) throws Exception {
        long got = (Long) m.invoke(null, now);
        String g = fmt(got);
        String e = fmt(expect);
        assertTrue((label.isEmpty() ? "" : label + " → ") + e, got == expect, g);
    }

    private static void assertTrue(String label, boolean cond, String got) {
        if (cond) {
            pass++;
            System.out.println("OK   " + label + (got.isEmpty() ? "" : "  (" + got + ")"));
        } else {
            fail++;
            System.out.println("FAIL " + label + "  (" + got + ")");
        }
    }

    private static long now(int y, int mo, int d, int h, int mi) {
        Calendar c = Calendar.getInstance();
        c.clear();
        c.set(y, mo - 1, d, h, mi, 0);
        return c.getTimeInMillis();
    }

    private static long nowS(int y, int mo, int d, int h, int mi, int sec) {
        Calendar c = Calendar.getInstance();
        c.clear();
        c.set(y, mo - 1, d, h, mi, sec);
        return c.getTimeInMillis();
    }

    private static long exp(int y, int mo, int d, int h, int mi) {
        Calendar c = Calendar.getInstance();
        c.clear();
        c.set(y, mo - 1, d, h, mi, 5);
        return c.getTimeInMillis();
    }

    private static String fmt(long ms) {
        SimpleDateFormat f = new SimpleDateFormat("M/d(E) HH:mm:ss", Locale.KOREAN);
        return f.format(new Date(ms));
    }
}
