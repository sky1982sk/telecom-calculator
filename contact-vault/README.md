# 어르신 연락처 안전금고 — 안드로이드 앱 (Capacitor)

어르신이 실수로 휴대폰 주소록의 연락처를 지워도 되살릴 수 있게 하는 아주 단순한 앱입니다.
화면은 큰 글씨·큰 버튼 4개가 전부입니다.

- 앱 ID(패키지명): `com.ajtelecom.contactvault`
- 앱 이름: `어르신 연락처 안전금고`
- 웹 자산: `www/` (외부 CDN 없음 → 오프라인 동작)
- 네이티브: Capacitor 8 + 직접 작성한 주소록 플러그인 + `@capacitor-community/admob` 8(하단 배너 1개)
- 시안: `mini-apps/senior-contact-vault/index.html` (미니앱으로 먼저 보여 준 화면)

## 화면의 4개 버튼

| 버튼 | 하는 일 | 안드로이드 |
| --- | --- | --- |
| 🔒 내 연락처 금고에 저장하기 | 폰 주소록을 읽어 **금고에 추가만** 한다(금고에 있는 것은 절대 지우지 않음). 새로 생긴 연락처가 있으면 “새로 생긴 연락처 N명이 있어요, 금고에 넣을까요?”라고 먼저 묻는다. 저장 시각·보관 인원을 크게 표시 | `READ_CONTACTS` |
| 🔄 지워진 연락처 다시 불러오기 | 금고와 폰 주소록을 비교해 폰에서 사라진 것만 찾아 “지워진 N명 찾았어요” → 버튼 한 번으로 그 N명만 주소록에 다시 넣는다(전화번호 기준이라 중복 생성 없음) | `WRITE_CONTACTS` |
| 💬 금고 파일 카카오톡으로 보내기 | `.txt`(이름 \| 번호) 또는 `.vcf` 백업 파일을 만들어 안드로이드 공유 시트로 넘긴다 | FileProvider + `ACTION_SEND` |
| 📂 금고 파일에서 불러오기 | 파일 선택 화면(SAF)에서 `.txt`/`.vcf`를 골라 읽어 금고에 병합하고, 폰에 없는 번호만 채운다 | `<input type=file>` → WebView 파일 선택 |

- **비밀번호는 선택 사항**입니다. 기본은 꺼져 있고, ⚙ 설정에서 4자리를 정할 때만 앱을 열 때 물어봅니다.
  비밀번호를 켜면 백업 파일도 같은 비밀번호로 잠깁니다(AES-256-GCM, PBKDF2-SHA256 120,000회). 잠긴 파일은 `AJCV1:` 로 시작합니다.
- **광고**는 하단 배너 1개뿐입니다. 지금 빌드는 **Google 공식 AdMob 테스트 ID**입니다(실제 광고 아님).

## 폴더 구조

```
contact-vault/
├─ www/
│  ├─ index.html            화면 전체(4개 버튼 · 잠금 화면 · 설정 · 확인 모달)
│  ├─ bridge.js             네이티브 플러그인 ContactVault 연결(웹에선 미리보기 모드)
│  ├─ admob.js              AdMob 배너 브리지(웹에선 아무 것도 안 함)
│  └─ privacy-policy.html   개인정보처리방침 사본(sync-privacy.py 가 만든다)
├─ scripts/
│  ├─ android/ContactVaultPlugin.java   주소록 읽기·쓰기, 백업 공유, 자료 보관(네이티브 원본)
│  ├─ patch-android.py      cap add 이후 권한·FileProvider·플러그인·AdMob·버전·서명 주입
│  ├─ sync-privacy.py       ..(저장소 루트)/privacy-contact-vault.html → www/
│  └─ make-assets.py        아이콘·스플래시·스토어 이미지 생성(Pillow)
├─ assets/  store/          아이콘 원본 · Play Console 이미지
├─ tests/qa_app.py          화면 동작 점검(Playwright, 45개 항목) + 스토어 스크린샷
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
3. `python3 scripts/patch-android.py` — 권한 2개, FileProvider, 플러그인 Java, AdMob 앱 ID, versionCode/Name, 서명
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
> `org.gradle.jvmargs` 를 `-Xmx1024m -Xss512k -XX:MaxMetaspaceSize=256m -XX:+UseSerialGC` 로 낮추고
> `--max-workers=1`, `MALLOC_ARENA_MAX=2` 로 돌리면 됩니다.

## 버전 올리기

`package.json` 의 `version`(versionName)과 `androidVersionCode`(정수)를 함께 올리고 커밋·푸시하면 됩니다.

## 웹 미리보기

```bash
python3 -m http.server 8080 --directory android-app/telecom-calculator/contact-vault/www
# 브라우저에서 http://localhost:8080 — 체험용 버튼이 함께 보인다
```
