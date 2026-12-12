# 어르신 연락처 안전금고 — 안드로이드 앱 (Capacitor)

어르신이 실수로 휴대폰 주소록의 연락처를 지워도 되살릴 수 있게 하는 아주 단순한 앱입니다.
화면은 큰 글씨와 큰 버튼, 그리고 매주 일요일 오전 10시 안전 점검 알림이 전부입니다.

- 앱 ID(패키지명): `com.ajtelecom.contactvault`
- 앱 이름: `어르신 연락처 안전금고`
- 버전: `1.0.5` (versionCode 6)

- 웹 자산: `www/` (외부 CDN 없음 → 오프라인 동작)
- 네이티브: Capacitor 8 + 직접 작성한 주소록 플러그인 + `@capacitor-community/admob` 8(하단 배너 1개)
- 시안: `mini-apps/senior-contact-vault/index.html` (미니앱으로 먼저 보여 준 화면)

## 화면의 버튼

| 버튼 | 하는 일 | 안드로이드 |
| --- | --- | --- |
| 🩺 점검하기 (주간 안전 점검 카드) | 폰 주소록과 금고를 비교해 약 2초 뒤 결과를 크게 보여 준다. **전화번호 N개, 잘 있어요 / 이번 주 새로 저장된 번호 M개 / 지워진 번호 K개**. K가 0이면 초록 **안전해요**, 1개 이상이면 빨강 **확인이 필요해요** + 선택한 번호만 [지금 바로 되살리기] | `READ_CONTACTS` |
| 💬 자녀에게 안심 소식 보내기 (점검 결과 아래) | “부모님 폰 이번 주 연락처 N개 모두 안전해요!” 한 줄을 공유 시트(카카오톡 등)로 보낸다 | `ACTION_SEND`(text/plain) |
| 🔒 내 연락처 금고에 저장하기 | 폰 주소록을 읽어 **금고에 추가만** 한다(금고에 있는 것은 절대 지우지 않음). 새로 생긴 연락처가 있으면 “새로 생긴 연락처 N명이 있어요, 금고에 넣을까요?”라고 먼저 묻는다 | `READ_CONTACTS` |
| 🔄 지워진 연락처 다시 불러오기 | 금고와 폰 주소록을 비교해 폰에서 사라진 것만 찾아 **연락처마다 체크박스**로 보여 준다(기본 전체 선택). 체크한 번호만 폰에 다시 넣는다(전화번호 기준이라 중복 생성 없음). “내가 지운 번호예요 · 금고에서 빼기” 는 확인 한 번 뒤 **금고에서도 삭제**해, 다음 점검부터 지워진 번호로 잡히지 않는다 | `WRITE_CONTACTS` |
| 💬 금고 파일 카카오톡으로 보내기 | `.html`(**권장** · 카톡에서 파일 말풍선으로 받히고, 눌러서 내용을 바로 볼 수도 있음) · `.txt`(메일·PC용, 카톡에서는 장문 텍스트로 보여 저장 안 됨) · `.vcf`(메일·파일 앱용) 백업 파일을 만들어 안드로이드 공유 시트로 넘긴다 | FileProvider + `ACTION_SEND` |
| 📂 금고 파일에서 불러오기 | 파일 선택 화면(SAF)에서 `.html`/`.htm`/`.txt`/`.vcf`를 골라 읽어 금고에 병합하고, 폰에 없는 번호만 채운다. `.html` 은 안에 든 JSON 블록(잠긴 파일은 암호화 블록)을 읽는다 | `<input type=file>` → WebView 파일 선택 |

## 매주 일요일 오전 10시 안전 점검 알림

- `WeeklyCheckScheduler` 가 `AlarmManager.setAndAllowWhileIdle` 로 다음 일요일 10:00 알람을 예약한다
  (정확한 알람 권한 `SCHEDULE_EXACT_ALARM` 을 쓰지 않아 '알람 및 리마인더' 권한을 따로 켜지 않아도 된다. 대신 몇 분 늦게 울릴 수 있다).
- 알람이 울리면 `WeeklyCheckReceiver` → `VaultNotifier` 가 “이번 주 연락처 안전 점검할까요?” 알림을 띄우고 다음 주를 다시 예약한다.
- 휴대폰을 껐다 켜거나 앱이 업데이트되면 `BootReceiver`(`BOOT_COMPLETED`·`MY_PACKAGE_REPLACED`)가 다시 예약한다.
- 알림을 누르면 `MainActivity` 가 `cv_action=weekly_check` 를 읽어 웹 화면 `window.__cvCheckPending()` 을 부르고, 곧바로 점검 화면이 열린다(앱이 이미 떠 있으면 `onNewIntent`, 다른 앱에 있다 돌아오면 `resume` 이벤트).
- 알림 표시 권한(Android 13+)은 첫 저장/점검 때 한 번만 묻고, 거절하면 설정 시트에 “폰에서 알림이 꺼져 있어요 · 알림 켜기”가 나타난다. 첫 실행에 갑자기 묻지 않는다.
- 설정에서 켜고 끌 수 있다(기본 켜짐). 끄면 알람을 취소하고 메인 카드에 “알림 꺼짐”으로 표시한다.


- **비밀번호는 선택 사항**입니다. 기본은 꺼져 있고, ⚙ 설정에서 4자리를 정할 때만 앱을 열 때 물어봅니다.
  비밀번호를 켜면 백업 파일도 같은 비밀번호로 잠깁니다(AES-256-GCM, PBKDF2-SHA256 120,000회). 잠긴 파일은 `AJCV1:` 로 시작합니다.
- **광고**는 하단 배너 1개뿐입니다. 지금 빌드는 **Google 공식 AdMob 테스트 ID**입니다(실제 광고 아님).

## 1.0.5 에서 고친 것 (2026-12-12, 카카오톡에서 .txt 가 '장문 텍스트'로만 오던 문제)

1. **카카오톡은 `.txt`(text/plain)를 파일이 아니라 '장문 텍스트 메시지(전체보기)'로 받는다** (성근 님 스크린샷 확인)
   - 증상: `.txt` 백업을 카톡으로 받으면 말풍선이 텍스트 전체보기로 바뀌고, 텍스트 뷰어 안에도 저장 버튼이 없어 어르신이 파일로 저장할 수 없었다.
   - 반면 같은 카톡방의 `.html` 파일(`휴대폰-매장-고객관리-PC용-2.html`)은 **유효기간·용량이 표시되는 정상 파일 말풍선**으로 받히고 바로 저장/다운로드할 수 있었다.
   - 수정: 보내기의 기본(권장)을 **`.html`(`text/html`)** 로 바꿨다.
2. **`.html` 백업 파일 모양**
   - 사람이 카톡에서 그냥 눌러 브라우저로 열어도 깔끔한 한글 표로 보인다: 제목 `어르신 연락처 안전금고 백업`, `보관 N명 · 12월 12일 오전 10:25`, `번호 / 이름 / 전화번호` 표.
   - 앱이 읽을 자료는 `<script type="application/json" id="contact-vault-data">` 안에 `{"app":"contact-vault","version":1,"count":N,"createdAt":"…","contacts":[{"name":"…","number":"…"}]}` 로 넣는다.
     JSON 안의 `<` `>` `&` 는 `\u003c` 등으로 바꿔 script 태그가 일찍 닫히지 않게 한다.
   - 비밀번호를 켜면 표 없이 **“잠긴 연락처 백업 파일입니다. 어르신 연락처 안전금고 앱에서 불러오기를 누르세요.”** 안내만 보이고,
     암호문은 `<script type="application/json" id="contact-vault-encrypted">` 의 `encrypted`(기존 `AJCV1:` 포맷, AES-256-GCM)에 담는다.
     파일 이름도 `어르신_연락처_안전금고_잠금_YYYYMMDD-HHMM.html` 이 된다.
3. **불러오기 파서 확장**
   - `#filePick` 의 `accept` 에 `.html,.htm,text/html,application/xhtml+xml` 을 추가했다.
   - 파일 이름이 `.html`/`.htm` 이거나 내용이 `<!DOCTYPE&lt;html` 로 시작하면 HTML 백업으로 보고 `contact-vault-data` → 없으면 `contact-vault-encrypted` 블록을 꺼낸다.
     잠긴 파일은 4자리를 물어 `decryptText()` 로 푼 뒤 JSON 연락처를 읽는다.
   - 기존 `.txt`(평문·`AJCV1:` 잠금)와 `.vcf` 파싱은 그대로 둔다.
4. **보내기 시트**
   - [권장] **카톡용 백업 파일(.html)로 보내기** 를 가장 큰 초록 버튼으로 두고,
     아래에 `연락처 파일(.vcf)`(카톡에서는 연락처 카드로만 보여 저장 안 됨) / `텍스트 파일(.txt)`(카톡에서는 장문 텍스트로 보여 파일로 저장 안 됨)를 작은 보조 버튼으로 구분했다.
   - 확인 테스트: `python3 tests/qa_v105.py` (67항목) — 보내기 시트 구성, `.html` 내용(표·JSON·MIME·파일명),
     브라우저로 열었을 때 표가 보이는지, 평문·잠금 `.html` 왕복(내보내기→새 화면에서 불러오기), 틀린 비밀번호 거부, `.txt`/`.vcf` 회귀.

## 1.0.4 에서 고친 것 (2026-12-12, 카카오톡에서 .vcf 가 '연락처 카드'로만 오던 문제)

1. **`.vcf` 맨 앞에 전화번호 없는 더미 카드가 있던 문제**
   - 증상: 카카오톡으로 받은 `.vcf` 를 삼성 연락처 앱으로 열면 `어르신 연락처 안전금고 백업`(번호 없음) 카드 하나만 열렸다.
   - 원인: `buildVcf()` 가 `['BEGIN:VCARD', 'VERSION:3.0', 'FN:어르신 연락처 안전금고 백업', 'END:VCARD']` 로 시작했다.
   - 수정: 더미 카드를 없애고 `var out = []` 로 시작한다. 번호가 없는 항목은 카드로 만들지 않는다.
     이제 카드 수가 금고 인원수와 같고, 첫 카드부터 실제 연락처다.
2. **카카오톡은 `.vcf` 를 파일이 아니라 '연락처 카드'로 받는다** (성근 님 스크린샷 확인)
   - 카카오톡은 인텐트의 MIME `text/x-vcard` 를 보고 연락처 카드로 그린다. 길게 눌러도 `저장하기/다운로드` 가 없고 [답장·공유·책갈피·캡처·삭제]만 뜨며, 탭하면 연락처 한 건 추가 화면으로 간다.
   - 그래서 보내기 창을 바꿨다. **`.txt` 를 '권장' 배지와 함께 가장 크게** 두고(카카오톡에서 파일로 저장되고, 새 폰에서는 이 앱의 '금고 파일에서 불러오기'로 되살린다),
     `.vcf` 는 아래에 작게 두면서 `메일·파일 앱으로 보낼 때 쓰세요. 카카오톡에서는 '연락처 카드'로만 보여 저장이 안 돼요.` 라고 적었다.
   - MIME 은 `text/x-vcard` 그대로 뒀다(연락처 앱·메일에서 바로 열리는 표준 형식). `application/octet-stream` 으로 바꾸면 카카오톡이 파일로 받을 수도 있지만,
     받은 사람이 내려받은 파일을 열 때 연락처 앱이 뜨지 않을 위험이 있어 확인 없이 바꾸지 않았다.
   - 확인 테스트: `python3 tests/qa_v104.py` (28항목) — 더미 카드 없음, 첫 줄부터 실제 카드, 카드 수 = 금고 인원수, 전화번호 없는 카드 없음,
     내려받은 `.vcf` 파일까지 같은지, 보내기 창에서 `.txt` 가 '권장'으로 더 크게 보이는지.

## 1.0.3 에서 고친 것 (2026-12-11, 성근 님이 폰에서 직접 확인한 버그 2개)

1. **'내 폰 연락처 805명' vs '금고 보관 중 680명' 숫자가 달랐던 문제**
   - 원인: `readContacts()` 가 `CommonDataKinds.Phone`(번호 목록)의 **줄 수**를 그대로 돌려줬다.
     같은 번호가 구글·삼성·카카오 계정마다 따로 들어 있으면 같은 번호가 여러 줄로 나오고,
     한 사람이 번호를 2개 가지고 있으면 2줄이 된다. 그래서 805줄 → 금고는 번호 하나를 한 사람으로 저장해 680명.
   - 수정: 네이티브 `readContacts()` 가 **정규화한 번호 하나 = 한 줄** 로 합쳐서 돌려주고,
     화면(`dedupeContacts()`)도 같은 기준으로 한 번 더 합친다. `norm()`(JS)과 `normalize()`(Java)도 글자 단위까지 같게 맞췄다.
     이제 저장하면 `내 폰 연락처 N명` = `금고 보관 중 N명` 으로 맞는다.
2. **'금고 파일 카카오톡으로 보내기' 가 파일 없이 글만 가던 문제**
   - 원인: `ACTION_SEND` 인텐트에 `EXTRA_STREAM`(파일)과 함께 `EXTRA_TEXT` 를 넣었는데,
     카카오톡은 `EXTRA_TEXT` 가 있으면 그 글만 보내고 파일을 버린다.
   - 수정: 파일을 보낼 때는 **`EXTRA_TEXT`·`EXTRA_SUBJECT` 를 넣지 않고**
     `EXTRA_STREAM` + `ClipData.newUri()` + `FLAG_GRANT_READ_URI_PERMISSION` 만 넘긴다.
     공유 시트에 뜨는 앱들에는 `grantUriPermission()` 으로 읽기 권한을 미리 준다.
   - 확인 테스트: `python3 tests/qa_v103.py` (16항목) — 중복 번호 7줄 → 4명으로 세고,
     저장 직후 두 숫자가 같은지, `shareBackup` 에 글이 섞이지 않는지 본다.

## 폴더 구조

```
contact-vault/
├─ www/
│  ├─ index.html            화면 전체(점검 카드·점검 화면·버튼·잠금 화면·설정·확인 모달)
│  ├─ bridge.js             네이티브 플러그인 ContactVault 연결(웹에선 미리보기 모드)
│  ├─ admob.js              AdMob 배너 브리지(웹에선 아무 것도 안 함)
│  └─ privacy-policy.html   개인정보처리방침 사본(sync-privacy.py 가 만든다)
├─ scripts/
│  ├─ android/ContactVaultPlugin.java  주소록 읽기·쓰기, 백업/글 공유, 자료 보관, 주간 설정·알림 권한
│  ├─ android/VaultPrefs.java          알람·수신기가 읽는 설정(주간 점검 켜짐)
│  ├─ android/WeeklyCheckScheduler.java 매주 일요일 오전 10시 알람 예약
│  ├─ android/WeeklyCheckReceiver.java  알람이 울리면 알림 표시 + 다음 주 예약
│  ├─ android/VaultNotifier.java        “이번 주 연락처 안전 점검할까요?” 알림
│  ├─ android/BootReceiver.java         재부팅·앱 업데이트 후 알람 재예약
│  ├─ android/MainActivity.java         뒤로가기 처리 + 알림 진입(cv_action)
│  ├─ patch-android.py      cap add 이후 권한·FileProvider·receiver·플러그인·AdMob·버전·서명 주입
│  ├─ sync-privacy.py       ..(저장소 루트)/privacy-contact-vault.html → www/
│  └─ make-assets.py        아이콘·스플래시·스토어 이미지 생성(Pillow)
├─ assets/  store/          아이콘 원본 · Play Console 이미지
├─ tests/qa_app.py          화면 동작 점검(Playwright, 96개 항목) + 스토어 스크린샷
├─ capacitor.config.json
└─ package.json
```

이 앱은 저장소 `sky1982sk/telecom-calculator` 안의 `contact-vault/` 폴더에 있습니다.
(새 저장소를 만들 권한이 GitHub 연결에 없어, 1호 앱과 같은 저장소의 하위 폴더로 두었습니다.)

## 빌드 (GitHub Actions)

워크플로 파일은 **`contact-vault/ci/build-contact-vault.yml`** 에 있습니다.
지금 GitHub 연결(Pickle 앱)에 **workflows 권한이 없어** `.github/workflows/` 로 옮겨 푸시하면
`refusing to allow a GitHub App to create or update workflow … without workflows permission` 으로 거부됩니다.
권한이 열리면 아래처럼 옮기고 푸시하면 Actions 가 그대로 빌드합니다.

```bash
mkdir -p .github/workflows && git mv contact-vault/ci/build-contact-vault.yml .github/workflows/
```

그 워크플로는 `contact-vault/` 안에서 아래를 자동으로 합니다.

1. Node 22 · JDK 21, `npm install`
2. 개인정보처리방침 복사 → `npx cap add android`(없을 때) → `npx cap sync android`
3. `python3 scripts/patch-android.py` — 권한 4개, FileProvider, 주간 점검 receiver 2개, 플러그인 Java, AdMob 앱 ID, versionCode/Name, 서명
4. `npx @capacitor/assets generate --android` 로 아이콘·스플래시 생성
5. `./gradlew assembleDebug` (APK) · `./gradlew bundleRelease` (AAB)
6. 아티팩트 `contact-vault-apk`, `contact-vault-aab` 업로드

```bash
# 수동 실행
gh workflow run build-contact-vault.yml -R sky1982sk/telecom-calculator
gh run download <run-id> -R sky1982sk/telecom-calculator -n contact-vault-apk
```

서명 정보(`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`)가 Secrets 에 없으면
**무서명 AAB** 와 **디버그 키로 서명된 APK** 가 나옵니다. APK 는 그대로 폰에 설치해 확인할 수 있습니다.

## 실기기 확인이 필요한 항목

- 주소록 권한 허용/거부 흐름(두 번째부터는 Android 가 다시 묻지 않음)
- 실제 주소록에서 지운 연락처가 복구되는지(삼성·구글 계정 주소록 모두)
- 카카오톡에서 `.txt`·`.vcf` 파일이 실제로 보내지고 열리는지
- 카카오톡으로 받은 파일을 ‘금고 파일에서 불러오기’로 골랐을 때 읽히는지
- 잠긴 백업 파일을 다른 폰에서 비밀번호로 여는지
- **일요일 오전 10시 알림이 실제로 오는지**(Doze 상태에서 몇 분 늦을 수 있음), 알림을 눌렀을 때 점검 화면이 바로 뜨는지
- **재부팅 뒤에도 알람이 살아 있는지**(`adb shell dumpsys alarm | grep ajtelecom`)
- 알림 권한을 거절했을 때 설정 시트의 “알림 켜기”가 폰 설정 화면을 여는지
- 안심 소식이 카카오톡 공유 시트로 전달되는지

## 빌드 (이 작업 환경에서 직접 — Actions 권한이 없을 때 쓴 방법)

2026-12-11 에는 Node 22 · JDK 21 · Android SDK(cmdline-tools, platform 36, build-tools 36)를
작업 폴더에 직접 내려받아 같은 순서를 로컬에서 돌려 APK·AAB 를 만들었습니다.

```bash
# 준비: JDK 21, Node 22, ANDROID_HOME(platform-tools · platforms;android-36 · build-tools;36.0.0)
npm install
python3 scripts/sync-privacy.py
npx cap add android && npx cap sync android
python3 scripts/patch-android.py
npx @capacitor/assets generate --android
cd android && ./gradlew assembleDebug assembleRelease bundleRelease --no-daemon --max-workers=1
# 서명하려면: KEYSTORE_FILE / KEYSTORE_PASSWORD / KEY_ALIAS / KEY_PASSWORD 환경변수 지정
```

> 메모리를 4GB 정도만 쓰는 환경에서는 기본 Gradle 힙으로 `bundleRelease` 가
> “Gradle build daemon disappeared”로 죽습니다. `android/gradle.properties` 의
> `org.gradle.jvmargs` 를 `-Xmx1280m -Xss512k -XX:MaxMetaspaceSize=512m -XX:+UseSerialGC` 로 두고,
> `assembleRelease` 와 `bundleRelease` 를 **한 번에 묶지 말고 따로** 돌리며
> `--max-workers=1`, `MALLOC_ARENA_MAX=2` 로 실행하면 됩니다(1.0.2 빌드 때 확인).

## 버전 올리기

`package.json` 의 `version`(versionName)과 `androidVersionCode`(정수)를 함께 올리고 커밋·푸시하면 됩니다.

## 웹 미리보기

```bash
python3 -m http.server 8080 --directory android-app/telecom-calculator/contact-vault/www
# 브라우저에서 http://localhost:8080 — 체험용 버튼이 함께 보인다
```
