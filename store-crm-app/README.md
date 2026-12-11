# 휴대폰 매장 고객관리 — 안드로이드 앱

전국 판매점 사장님용 사후관리 도구(미니앱 `휴대폰 매장 고객관리`)를 그대로 안드로이드 앱으로 감싼 것입니다.
원본 화면(`web-tools/store-crm/index.html`)은 한 줄도 고치지 않고 복사해 쓰고, 앱에서만 필요한 기능을
`www/native-bridge.js` 한 파일과 안드로이드 네이티브 코드로 붙였습니다.

- 앱 ID: `com.ajtelecom.storecrm`
- 앱 이름: `휴대폰 매장 고객관리`
- 완전 오프라인 · 서버 없음 · 로그인 없음 · 광고 없음
- 고객 정보는 기기 안(localStorage · SharedPreferences)에만 저장

## 폴더 구조

```
store-crm-app/
├─ www/                          ← 앱에 그대로 들어가는 웹 자산 (webDir)
│  ├─ index.html                 원본 미니앱 + 앱용 연결고리 3줄 (scripts/sync-web.py 가 생성)
│  ├─ native-bridge.js           앱 전용 브리지 (웹 브라우저에서는 스스로 꺼짐)
│  └─ privacy-policy.html        앱 안에서 볼 개인정보처리방침 사본
├─ native-template/              `cap add android` 뒤에 주입하는 네이티브 코드
│  ├─ java/com/ajtelecom/storecrm/
│  │  ├─ MainActivity.java           웹 화면 + 알림 탭으로 들어온 고객 기억
│  │  ├─ StoreAlarmPlugin.java       웹 ↔ 안드로이드 다리 (Capacitor 플러그인)
│  │  ├─ AlarmScheduler.java         알람 예약·알림·채널
│  │  ├─ DdayAlarmReceiver.java      알람이 울릴 때
│  │  ├─ BootReceiver.java           재부팅·앱 업데이트 뒤 재예약
│  │  └─ DdayTask.java               일정 한 건
│  └─ res/                       알림 아이콘(단색) · FileProvider 경로
├─ scripts/
│  ├─ sync-web.py                원본 미니앱 → www/index.html (패치 4곳)
│  ├─ patch-android.py           네이티브 코드 복사 · 매니페스트/문자열/버전/서명 주입
│  ├─ make-assets.py             아이콘·스플래시 원본 생성 (Pillow)
│  └─ build-local.sh             이 작업 환경에서 APK·AAB 빌드 (CI 못 쓸 때)
├─ tests/
│  ├─ qa_web.py                  Chromium 으로 화면·브리지 동작 28개 항목 점검
│  ├─ make_screens.py            스토어 스크린샷(1215×2160) 촬영
│  └─ native/AlarmLogicTest.java 알람 시각 계산 테스트 (17건, PC JVM)
├─ docs/drive-sync-plan.md       PC ↔ 폰 구글 드라이브 동기화 설계·준비 절차
├─ STORE_LISTING.md              플레이스토어 등록 정보 초안
├─ ci/build-store-crm.yml        GitHub Actions 워크플로 (권한 때문에 .github 로 못 올림 — 사본)
├─ store/screenshots/            스토어 스크린샷
├─ assets/                       아이콘·스플래시 원본
├─ privacy-policy.html           원본 (GitHub Pages 호스팅용)
├─ capacitor.config.json
├─ package.json
└─ ../../.github/workflows/build-store-crm.yml   APK·AAB 자동 빌드
```

## D-Day 반복 알람 (앱의 핵심)

요구사항: **D-Day가 된 고객은 사장님이 `[완료]`를 누를 때까지 영업시간(10:00~19:30) 중 2시간마다 알람이 울린다.**

| 항목 | 동작 |
| --- | --- |
| 언제 | 영업일(월~금) **10:00 · 12:00 · 14:00 · 16:00 · 18:00** (마지막 18시 = 마감 19:30의 2시간 간격 끝) |
| 무엇을 | 아직 처리하지 않은 일정 중 **예정일이 오늘이거나 지난 것** — 일정마다 알림 1건 |
| 반복 | 같은 일정은 같은 알림 ID로 **갱신하며 다시 울림**(지워도 다음 차례에 다시 뜸) |
| 끄는 법 | 앱에서 그 일정의 **완료(체크)** 를 누르면 → 웹이 목록에서 빼고 네이티브가 그 알림을 지움 |
| 모두 끝나면 | 미처리 일정이 하나도 없으면 알람 예약 자체를 취소 |
| 알림 탭 | 그 고객 카드가 펼쳐진 채로 고객 목록 탭이 열림 |
| 앱이 꺼져 있어도 | AlarmManager 예약이라 앱을 열지 않아도 울림 |
| 재부팅 뒤 | BootReceiver 가 다시 예약 |

구현 메모

- 웹은 2초마다(그리고 화면이 다시 보일 때) 미처리 일정 목록을 `StoreAlarm.sync()` 로 넘긴다. 내용이 같으면 호출하지 않는다.
- 목록에는 **아직 예정일이 오지 않은 일정도 함께** 넘긴다. 그래야 앱을 한 달간 열지 않아도 그날이 되면 알람이 울린다.
- 정확한 시각 예약은 `SCHEDULE_EXACT_ALARM` 이 허용된 경우에만 쓰고, 아니면 `setAndAllowWhileIdle`(대략 시각)로 떨어진다.
  앱 안 '알람 · 알림 설정' 카드에서 상태 확인과 설정 화면 이동이 가능하다.
- 주말에는 울리지 않는다(`AlarmScheduler.INCLUDE_WEEKEND = false`). 매장 휴무·주말→월요일 이월 규칙에 맞춘 기본값이며,
  필요하면 이 상수만 `true` 로 바꾸면 된다.

### 권한

| 권한 | 쓰임 |
| --- | --- |
| `POST_NOTIFICATIONS` (Android 13+) | 알림 표시. 첫 실행 뒤 '알림 허용' 버튼 또는 자동 요청 |
| `SCHEDULE_EXACT_ALARM` | 2시간 간격을 정확히 맞추기 위함. 없으면 대략 시각 |
| `RECEIVE_BOOT_COMPLETED` | 재부팅 후 알람 재예약 |
| `VIBRATE` | 알림 진동 |

배터리 최적화 예외는 강제로 요청하지 않고(플레이 정책상 제한) 설정 화면으로만 안내한다.

## 백업 · 복원

| 방향 | 동작 |
| --- | --- |
| 내보내기 | 원본과 같은 JSON(`app: phone-store-crm`, `version`, `exportedAt`, `customers`, `tasks`)을 만들어 **폰 공유 시트**로 넘김 → 카카오톡·드라이브·파일 저장 |
| 가져오기 | **파일 선택기**(SAF)로 JSON 선택 → 원본의 '추가로 합치기 / 전부 바꾸기' 화면 그대로 |

PC용 HTML(`downloads/휴대폰-매장-고객관리-PC용.html`)과 **같은 JSON**을 주고받으므로 양쪽 데이터를 맞출 수 있다.
브리지는 `data-action="export"`·`"import"` 클릭을 가로채 네이티브 공유/선택기로 보낸다(웹 브라우저에서는 원래 다운로드/파일 선택).

## 빌드 (GitHub Actions)

`main` 에 `www/**`, `native-template/**`, `scripts/**` 등이 바뀌면 자동 빌드된다. 수동 실행은 Actions → Build Android → Run workflow.

1. Node 22 · JDK 21
2. `python3 scripts/sync-web.py` (원본 미니앱 → www/index.html)
3. `npx cap add android` → `npx cap sync android`
4. `python3 scripts/patch-android.py` (네이티브 코드·권한·앱 이름·버전·서명 설정 주입)
5. `npx @capacitor/assets generate --android`
6. `./gradlew assembleDebug` (APK) · `./gradlew bundleRelease` (AAB)
7. 아티팩트: `store-crm-apk`, `store-crm-aab`

서명 정보(`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`)가 Secrets 에 없으면
AAB 는 **서명 없이** 나온다. 그때는 내려받아 보관 키스토어로 직접 서명한다.

```bash
jarsigner -keystore store-crm-upload.jks -storepass '<암호>' -keypass '<암호>' \
  -sigalg SHA256withRSA -digestalg SHA-256 \
  -signedjar store-crm-release-signed.aab store-crm-release.aab storecrm
jarsigner -verify store-crm-release-signed.aab   # jar verified
```

> 업로드 키스토어는 잃어버리면 같은 앱을 다시 올릴 수 없다. `/workspace/keys/` 에 보관하고 별도 백업한다.

### 로컬 확인 (빌드 없이)

```bash
python3 scripts/sync-web.py
python3 -m http.server 8080 --directory www     # 브라우저에서 http://localhost:8080
LD_LIBRARY_PATH=/workspace/.tmp/sysroot/usr/lib/x86_64-linux-gnu python3 tests/qa_web.py
```

## 버전 올리기

`package.json` 의 `version`(versionName)과 `androidVersionCode`(정수)를 함께 올리고 커밋한다.

## 원본 미니앱을 고쳤을 때

```bash
python3 scripts/sync-web.py   # 패치 지점이 1곳이 아니면 경고하고 멈춘다
```

`sync-web.py` 가 덧붙이는 것은 4곳뿐이다.

1. `window.__crmDebug` 에 앱용 함수 노출(고객 열기·탭 전환·가져오기·내보내기·모달 닫기)
2. 내보낼 JSON 문자열을 `window.__crmBackupText` 에 남김
3. 앱에서는 `a.click()`(다운로드)을 건너뜀
4. `native-bridge.js` 스크립트 한 줄 추가

## 아직 안 된 것 / 다음 단계

- **구글 드라이브 자동 동기화(PC ↔ 폰)**: 설계와 화면은 준비 중이며, Google Cloud OAuth 클라이언트
  (Android: 패키지 `com.ajtelecom.storecrm` + 업로드 키 SHA-1, Web: `https://sky1982sk.github.io`)가
  있어야 동작한다. 자세한 절차는 `docs/drive-sync-plan.md`.
- 플레이스토어 등록(Play Console)은 이 저장소 범위 밖이다.
- 광고는 넣지 않았다.
