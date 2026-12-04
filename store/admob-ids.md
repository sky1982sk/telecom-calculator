# AdMob·Play Console 발급 결과 (2026-12-03)

## AdMob (가입 완료)

- Google 계정: `sky1982sk@gmail.com` (금고 `google.com`)
- 게시자 ID: `pub-7021579781662474`
- 애드센스 고객 ID: `565-381-6283`
- 시간대: `(GMT+09:00) 서울 (Asia/Seoul)` / 통화 표시: **미국 달러(USD US$)** (계정 화면에서 변경 불가 상태)
- 계정 상태: 운영중 / **결제 설정 미완료** (결제 프로필 작성 전까지 앱 검토 보류)

### 발급된 ID — 코드에 넣을 값

| 항목 | 값 | 넣는 곳 |
| --- | --- | --- |
| AdMob 앱 ID | `ca-app-pub-7021579781662474~1624977705` | `www/` 빌드 시 `ADMOB_APP_ID` (AndroidManifest `com.google.android.gms.ads.APPLICATION_ID`) |
| 배너 광고 단위 ID | `ca-app-pub-7021579781662474/5025341671` | `www/admob.js` 의 `CONFIG.adId` |

- 앱: `통신비 계산기` (Android, 스토어 미등록으로 등록) — 앱 화면 https://admob.google.com/v2/apps/1624977705/overview
- 광고 단위: `통신비계산기_하단배너` (배너) — 생성 후 광고 게재까지 최대 1시간 소요 안내

### 출시 빌드 전 남은 코드 작업 — 2026-12-04 완료

1. [x] `www/admob.js` → `CONFIG.adId` 를 위 배너 ID로, `isTesting: false` 로 변경 (v1.0.2)
2. [x] GitHub 저장소 Secrets 에 `ADMOB_APP_ID` = `ca-app-pub-7021579781662474~1624977705` 등록
   → **대신 코드 기본값으로 넣었음**: 이 저장소는 Secrets 목록·등록 API 가 403(연결된 GitHub 앱에 Secrets 권한 없음)이라,
   `scripts/patch-android.py` 의 `PUBLISHED_ADMOB_APP_ID` 기본값으로 실제 ID가 들어간다(Secret이 있어도 우선).
3. [x] 실제 기기 테스트는 `isTesting` 을 잠시 `true` 로 바꿔 빌드하거나 테스트 기기를 AdMob 테스트 기기로 등록

### v1.0.2 빌드·서명 결과 (2026-12-04)

- Actions run `47300573562` 성공 → 로그에 `admob_app_id = ca-app-pub-7021579781662474~1624977705`, `versionCode 3 / versionName 1.0.2`
- Actions 는 키스토어 Secret 이 없어 **무서명** AAB 를 만든다 → 워크스페이스에서 보관 키스토어로 jarsigner 서명(아래 재현 명령)
- 산출물: `dist/telecom-calculator-release-v1.0.2.aab` (sha256 `b94ea50d…c8a1f2`), `dist/telecom-calculator-release-v1.0.2.apk`

```bash
# AAB 서명 (JDK 필요)
jarsigner -keystore /workspace/keys/telecom-calculator-release.jks \
  -storepass '<키스토어 암호>' -keypass '<키 암호>' \
  -sigalg SHA256withRSA -digestalg SHA-256 \
  -signedjar out.aab in-unsigned.aab telecom-calculator

# 확인
jarsigner -verify out.aab
java -jar bundletool.jar validate --bundle=out.aab
java -jar bundletool.jar dump manifest --bundle=out.aab | head -3
```

## Play Console (계정 없음 — 가입 중단, 결제 직전)

- `sky1982sk@gmail.com` 으로 **개발자 계정 없음** → 계정 만들기 화면에서 진행
- 계정 유형: 개인 / 개발자 이름 입력: `AJ통신` (3단계까지 입력, 아직 미제출·미결제)
- 현재 멈춘 단계: **4단계 결제 프로필** (Google 결제 프로필 선택 또는 만들기)
  - 계정에 이미 있는 결제 프로필 4개: 튀르키예 / **대한민국(대구 서구 달서로 172 엘지유플러스 41794)** / 페루 / 인도 — 모두 법적 이름 `전성근`
  - 대한민국 프로필은 "전체 주소 필요" 표시 → 주소 보완 필요 (이 프로필은 Google Play 구매 등 다른 Google 결제와 공유됨)
- 이후 남은 단계: 공개 프로필(공개 이메일 인증) → 내 정보 → 앱 → Google에서 연락하는 방법(전화번호) → 약관 → **등록비 US$25 결제**
- 본인 인증(신분증)은 계정 생성 후 **앱 게시 전**에 필요
- 개인 계정은 2023-11-13 이후 생성분부터 **비공개 테스트 12명 × 14일 연속** 후 프로덕션 신청 가능 (조직 계정은 해당 없음, 단 D-U-N-S 번호·사업자 서류 필요)
