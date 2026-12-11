# 유료 부가서비스 경보 (4호)

부모님(어르신) 폰에 모르는 **유료 부가서비스·소액결제**가 가입되면 큰 글씨·큰 소리로
알려 드리는 안드로이드 앱입니다. 매장에서 고객에게 직접 보여 주는 **시연 화면**도 들어 있습니다.

- 패키지 `com.ajtelecom.paidguard` · 앱 이름 `유료 부가서비스 경보` · versionName `1.0.2` / versionCode `3`
- 원본 화면(미니앱): `mini-apps/paid-service-guard/index.html` (id `3860229c-b616-41a7-a2dd-9cde7438154d`)
- 개인정보처리방침: https://sky1982sk.github.io/telecom-calculator/privacy-paid-guard.html

## 무엇을 하나

| 기능 | 구현 |
| --- | --- |
| 유료 알림 감지 | **알림 접근 권한**(`NotificationListenerService`)으로 문자·카톡·통신사 앱 알림의 글자에서 `유료`, `부가서비스`, `월정액`, `정기결제`, `소액결제`, `가입완료`, `유료전환`, `구독`, `결제`를 찾습니다. 폰 안에서만 판별하고 서버로 보내지 않습니다(`READ_SMS` 미사용). |
| 경보 | 감지 즉시 큰 소리·진동 알림 → 앱을 열면 **빨간 큰 글씨 경보 화면**(나가는 돈·온 곳·원문·114/100 전화·보호자 문자/복사·정상 등록) |
| 경보음(v1.0.2) | 경보 화면이 뜨면 **'삐뽀삐뽀' 사이렌**(`res/raw/siren.wav`, 960↔720Hz, 1.38초 루프)을 **네이티브 MediaPlayer + `USAGE_ALARM`(알람 볼륨)** 으로 **약 3초(3,000ms, 딱 2번 '삐뽀삐뽀')만 울리고 자동 정지**. 폰이 **무음**이면 소리·진동 모두 없음, **진동**이면 진동만, **소리** 모드이고 앱 설정의 경보 소리가 켜져 있을 때만 소리가 나옴. 화면 닫기·[경보음 끄기]·[정상 등록]·[전화 걸기]·뒤로 가기·백그라운드 진입 시 즉시 정지. 웹 미리보기에서는 예전 AudioContext 뾱뾱 소리 |
| 정상 등록 | ‘내가 직접 가입한 거 맞아요’를 누르면 그 서비스(앱+이름)는 다시 경보하지 않습니다. |
| 주 1회 안전 점검 | 매주 일요일 오전 10시 `AlarmManager`(inexact repeating)로 **“이번 주 안전 점검할까요?”** 알림 → 누르면 점검 화면의 큰 **[점검하기]** → 결과가 초록 `안전해요`(0건) 또는 빨간 경보(1건 이상, 114/100·보호자 문의). 결과 화면에 **[자녀에게 안심 소식 보내기]**(공유 시트). 설정에서 끌 수 있습니다. |
| 자사 앱 홍보 | 평상시 화면에 `AJ통신 추천 앱`(1호 계산기·2호 매장 고객관리·3호 연락처 금고, 출시 준비 중) + 플레이스토어 검색 버튼 |
| 광고 | 평상시 화면 하단 **배너 1개**(Google AdMob). 경보 화면에는 광고 없음. 현재 **Google 공식 테스트 ID** 로 빌드 |
| 뒤로 가기 | 경보 화면이 열려 있으면 닫기, 아니면 앱 종료(`@capacitor/app` `backButton` → `exitApp()`) |
| 제외 | 새 앱 설치 경보·프라이빗 DNS 도우미는 넣지 않았습니다(사용자 확정). |

## 폴더

```
paid-service-guard-app/
  www/                 화면(정적 HTML·CSS·JS) — 그대로 열어도 미리보기로 동작
    index.html  app.css  app.js  bridge.js  admob.js
  scripts/
    patch-android.py   cap add/sync 뒤 매니페스트·권한·서비스·서명·버전 패치
    make-siren.py      경보음 siren.wav 생성(16-bit 44100Hz 모노, '삐뽀삐뽀' 960↔720Hz)
    android/res/raw/siren.wav   앱 res/raw 로 복사되는 경보음 원본
    make-assets.py     아이콘·스플래시·스토어 이미지 생성
    android/*.java     네이티브(플러그인·알림 서비스·저장소·알림·주간 알람)
  tests/
    qa_app.py          Chromium 자동 점검 91항목 + 스토어 스크린샷
    qa_native_logic.py 컴파일된 자바의 알림 판별 함수 실행 점검
  store/               STORE_LISTING.md · 아이콘 512 · 프로모션 그래픽 · 스크린샷
  ci/                  GitHub Actions 워크플로(워크플로 권한이 열리면 .github/workflows 로 이동)
```

## 빌드 (이 작업 환경 기준)

```bash
cd android-app/telecom-calculator/paid-service-guard-app
export JAVA_HOME=/workspace/tmp/tc/jdk-21.0.13.1+2 ANDROID_HOME=/workspace/tmp/tc/android-sdk \
       HOME=/workspace GRADLE_USER_HOME=/workspace/tmp/tc/gradle-home \
       NODE_OPTIONS="--require /workspace/tmp/tc/shim.js" MALLOC_ARENA_MAX=2
export PATH=$JAVA_HOME/bin:/workspace/tmp/tc/node-v22.14.0-linux-x64/bin:$PATH
npx cap sync android && python3 scripts/patch-android.py
cd android
export KEYSTORE_FILE=/workspace/keys/paid-guard-release.jks \
       KEYSTORE_PASSWORD=... KEY_ALIAS=paid-guard KEY_PASSWORD=...
./gradlew assembleDebug assembleRelease bundleRelease --no-daemon --max-workers=1 \
  -x lintVitalAnalyzeRelease -x lintVitalRelease
```

메모리 4GB 환경 주의점
- `gradle.properties` 의 `org.gradle.jvmargs` 를 `-Xmx1024m -Xss512k -XX:MaxMetaspaceSize=256m -XX:+UseSerialGC` 로 낮춰야 합니다.
- 릴리스 lint(`lintVitalAnalyzeRelease`)가 Metaspace 부족으로 죽어서 `app/build.gradle` 에
  `lint { checkReleaseBuilds false; abortOnError false }` 를 넣고, 빌드에서도 lintVital 작업을 제외합니다.
- 이 환경은 `/etc/passwd` 가 없어 `npx cap` 이 실패하므로 `NODE_OPTIONS` shim 이 필요합니다.

## 점검

```bash
LD_LIBRARY_PATH=/workspace/.tmp/sysroot/usr/lib/x86_64-linux-gnu python3 tests/qa_app.py
python3 tests/qa_native_logic.py
```

- 웹 점검 91항목: 평상시 화면·권한 안내(접근/알림 표시)·시연 3종·경보 화면·통신사 전화·
  보호자 문자/복사·정상 등록·뒤로 가기(닫기/종료)·설정 저장·감시 끄기·내역 지우기·
  앱을 열 때 새 감지 자동 경보·주간 점검(점검하기/안전/경보/안심 소식)·추천 앱·320px 넘침·콘솔 오류.
- 네이티브 로직 점검: 컴파일된 `PaidNotificationListener.matchKeyword` / `DetectionStore.pickName`
  /`signature` 를 android.jar 클래스패스에서 실제 실행해 감지·비감지 18개 경우를 확인.
- 실기기에서만 확인 가능한 것: 알림 접근 권한 켜는 흐름, 실제 문자·카톡 감지, 알림 소리/진동,
  주 1회 알람 도착, 테스트 배너 노출.

## 출시 전 할 일

1. AdMob 실제 앱 ID·배너 단위 발급 → `www/admob.js`(`CONFIG.adId`, `isTesting=false`)와
   `scripts/patch-android.py`(`PUBLISHED_ADMOB_APP_ID`) 교체 후 재빌드.
2. Play Console ‘특수 접근 권한’ 신고에 알림 접근 사용 목적 작성(`store/STORE_LISTING.md` 참고).
3. 키스토어 백업: `/workspace/keys/paid-guard-release.jks` (보관 정보 `keys/유료-부가서비스-경보-키스토어-보관정보.md`).
