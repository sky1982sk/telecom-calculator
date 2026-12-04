# 통신비 계산기 — 안드로이드 앱 (Capacitor)

휴대폰 요금 계산기(`web-tools/phone-calculator`)와 인터넷 요금 계산기(`web-tools/internet-calculator`)를
하나의 안드로이드 앱으로 묶은 프로젝트입니다. 앱 안에서 **휴대폰 요금 ↔ 인터넷 요금**을 하단 탭으로 오가며 씁니다.

- 앱 ID: `com.geumhwa.telecomcalc`
- 앱 이름: `통신비 계산기`
- 웹 자산: `www/` (정적 HTML·CSS·JS, 외부 CDN 없음 → 오프라인 동작)
- 네이티브: Capacitor 8 + `@capacitor-community/admob` 8 (배너 광고)

## 폴더 구조

```
telecom-calculator/
├─ www/                      ← 앱에 그대로 들어가는 웹 자산 (webDir)
│  ├─ index.html             앱 껍데기: 하단 탭(휴대폰·인터넷·ⓘ) + 광고 자리 + 앱 정보 시트
│  ├─ phone.html             휴대폰 요금 계산기 (기존 단일 파일 그대로)
│  ├─ internet.html          인터넷 요금 계산기 (기존 단일 파일 그대로)
│  ├─ shell.js               탭 전환·상태 기억·뒤로가기·개인정보처리방침 열기
│  ├─ admob.js               AdMob 배너 브리지 (웹에서는 아무 동작 안 함)
│  └─ privacy-policy.html    앱 안에서 여는 개인정보처리방침 (자동 복사본)
├─ assets/                   아이콘·스플래시 원본 (icon-only/foreground/background/splash)
├─ store/                    Play Console 업로드용 이미지 (512 아이콘, 1024×500 그래픽)
├─ scripts/
│  ├─ make-assets.py         assets·store 이미지 생성 (Pillow)
│  ├─ sync-calculators.py    web-tools 계산기 → www/ 복사
│  ├─ sync-privacy.py        privacy-policy.html → www/ 복사
│  └─ patch-android.py       cap add 이후 AdMob 앱 ID·버전·서명 설정 주입
├─ .github/workflows/build-android.yml   APK/AAB 자동 빌드
├─ capacitor.config.json
├─ package.json
├─ privacy-policy.html       원본 (웹 호스팅용)
└─ STORE_LISTING.md          스토어 등록 정보 초안 + 출시 체크리스트
```

## 통합 화면이 동작하는 방식

`www/index.html` 은 두 계산기를 **iframe 두 개로 동시에 띄워 두고** 하단 탭으로 보여 줄 쪽만 바꿉니다.

- 두 계산기의 HTML/CSS/JS를 한 페이지에 합치면 `:root` 변수·`.card` 같은 클래스 이름과 `p1-…` 같은 id가 서로 부딪히므로,
  원본을 **한 글자도 고치지 않고** 그대로 쓰기 위해 iframe을 골랐습니다.
- iframe은 숨겨져 있어도 살아 있으므로, 탭을 오가도 입력값과 스크롤 위치가 그대로 남습니다.
- 각 계산기의 `localStorage`(각각 `phoneCalc.v1`, `internetCalc.v1`)는 같은 출처에서 계속 쓸 수 있어,
  웹 버전에서 쓰던 값도 앱에서 이어집니다.
- 마지막으로 보던 탭은 `telecomApp.v1` 에 기억합니다.
- 안드로이드 뒤로가기: 개인정보처리방침 → 앱 정보 시트 → 인터넷 탭이면 휴대폰 탭으로 → 그다음 앱 종료.

### 계산기 원본을 고칠 때

`web-tools/` 의 계산기를 수정한 뒤 아래 한 줄로 앱 번들에 다시 가져오면 됩니다.

```bash
python3 android-app/telecom-calculator/scripts/sync-calculators.py
# 또는 프로젝트 폴더 안에서: python3 scripts/sync-calculators.py
```

두 파일은 원본을 한 글자도 고치지 않고 그대로 복사합니다(해시로 갱신 여부를 표시).

## 광고 자리와 안전한 광고 훅

- `www/index.html` 의 `.ad-slot` 이 화면 맨 아래에 배너 자리를 예약합니다. **광고가 실제로 로드됐을 때만** 높이가 열립니다.
- `www/admob.js` 는 `window.Capacitor` 로 네이티브 플러그인을 찾고, **네이티브가 아니면 즉시 빠져나갑니다.**
  그래서 웹·미니앱·파일로 열어도 오류가 없고, `window.TelecomAds` 는 빈 함수만 남습니다.
- 출시 전 바꿀 값은 `admob.js` 의 `CONFIG` 입니다.

```js
var CONFIG = {
  adId: 'ca-app-pub-7021579781662474/5025341671', // 실제 배너 광고 단위 ID
  isTesting: false,                                // 실광고
  ...
};
```

AdMob 앱 ID(`ca-app-pub-7021579781662474~1624977705`)는 `scripts/patch-android.py` 의 기본값으로 들어 있어
Secrets 가 비어 있어도 출시 빌드에 적용됩니다. 로그에서 `- strings.xml: admob_app_id = ...` 로 확인하세요.

## 로컬 미리보기 (빌드 없이 웹으로 확인)

```bash
python3 -m http.server 8080 --directory android-app/telecom-calculator/www
# 브라우저에서 http://localhost:8080
```

## 안드로이드 빌드

### GitHub Actions (권장 — 이 저장소를 GitHub에 올리면 끝)

`.github/workflows/build-android.yml` 이 아래를 자동으로 합니다.

1. Node 22 · JDK 21 설치 (`npm install`)
2. `privacy-policy.html` → `www/` 복사
3. `npx cap add android` (android/ 폴더가 없을 때) → `npx cap sync android`
4. `scripts/patch-android.py` 로 AdMob 앱 ID·versionCode/versionName·릴리스 서명 주입
5. `npx @capacitor/assets generate --android` 로 아이콘·스플래시 생성
6. `./gradlew assembleDebug` (APK) · `./gradlew bundleRelease` (AAB)
7. 아티팩트 업로드: `telecom-calculator-apk`, `telecom-calculator-aab`

서명 정보(`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`)와
`ADMOB_APP_ID` 는 저장소 Secrets 에 넣습니다. 없으면 서명 없는 산출물이 나옵니다.

### 로컬 빌드 (Node 22 · JDK 21 · Android SDK 필요)

```bash
cd android-app/telecom-calculator
npm install
python3 scripts/sync-privacy.py
npx cap add android
npx cap sync android
ADMOB_APP_ID='ca-app-pub-XXXX~YYYY' python3 scripts/patch-android.py
npx @capacitor/assets generate --android
cd android && ./gradlew assembleDebug        # app/build/outputs/apk/debug/app-debug.apk
```

## 버전 올리기

`package.json` 의 두 값을 함께 올린 뒤 커밋·푸시하면 GitHub Actions 가 그 값을 그대로 넣어 빌드합니다.

- `version` : versionName (예: `1.0.1`) — 화면의 버전 표시에도 쓰입니다.
- `androidVersionCode` : versionCode (정수, 올릴 때마다 +1) — 같은 값으로는 덮어쓰기 업데이트가 안 됩니다.

`android/` 폴더는 CI 가 `npx cap add android` 로 그때그때 만들기 때문에 저장소에 없습니다.
그래서 `android/app/build.gradle` 을 직접 고치지 않고 `scripts/patch-android.py` 가 빌드 직전에 값을 넣습니다
(직접 입력하려면 워크플로의 `workflow_dispatch` 입력 `version_name`·`version_code` 로도 지정할 수 있습니다).

## 출시용 AAB 서명 (중요)

워크플로는 키스토어가 Secret 으로 없으면 **무서명 AAB** 를 만듭니다(APK 확인용 디버그 빌드도 같이 나옵니다).
플레이에 올릴 AAB 는 보관 키스토어로 직접 서명해야 합니다.

```bash
# 1) Actions 아티팩트(telcom-calculator-aab)에서 무서명 AAB 내려받기
# 2) 보관 키스토어(/workspace/keys/telecom-calculator-release.jks)로 서명
jarsigner -keystore telecom-calculator-release.jks \
  -storepass '<키스토어 암호>' -keypass '<키 암호>' \
  -sigalg SHA256withRSA -digestalg SHA-256 \
  -signedjar out.aab in.aab telecom-calculator
jarsigner -verify out.aab          # 'jar verified' + 자체서명 경고(정상)
```

2026-12-04 v1.0.2 빌드(run `47300573562`)부터는 이 방식으로 서명해 `dist/` 에 두었습니다.
검증 결과·재현 명령은 [`store/admob-ids.md`](store/admob-ids.md) 에 있습니다.

## 검증 (2026-12-03 실행)

`tests/qa_app.py` 가 정적 서버를 띄우고 Chromium(Playwright)으로 앱 화면을 직접 열어 30개 항목을 확인합니다.

```bash
python3 tests/qa_app.py           # 점검 + store/screenshots 캡처
python3 tests/qa_app.py --no-shots
```

확인 항목: 두 계산기 로드·계산 결과 렌더, 하단 탭 전환, 탭을 오가도 입력값 유지, 새로고침 후 localStorage 유지,
마지막 탭 기억, 가로 넘침 없음, 광고 훅이 웹에서 비활성(자리도 차지하지 않음), 앱 정보 시트,
개인정보처리방침 열람, 콘솔·페이지 오류 없음.

> 이 작업 환경의 Chromium 은 `LD_LIBRARY_PATH=/workspace/.tmp/sysroot/usr/lib/x86_64-linux-gnu` 를 지정해야 실행됩니다.
> 일반 PC나 GitHub Actions 에서는 그냥 `python3 tests/qa_app.py` 로 돌면 됩니다.

## 계산 기준

계산 로직은 기존 웹 계산기와 완전히 동일합니다(요금제 하한, 18개월 선택약정 전환, 추가지원금 상한 폐지,
인터넷 할인반환금·사은품 반환 등). 자세한 기준은 각 원본 폴더의 `README.md`
(`web-tools/phone-calculator/README.md`, `web-tools/internet-calculator/README.md`)를 보세요.

계산 결과는 참고용이며 실제 청구액은 통신사·프로모션에 따라 달라질 수 있습니다.
