#!/usr/bin/env bash
# 로컬(이 작업 환경)에서 APK·AAB 를 빌드한다. GitHub Actions 를 못 쓸 때(워크플로 파일 권한이 없을 때) 쓰는 경로.
#
# 준비물(이 환경에 이미 있음):
#   JDK 21      /workspace/tmp/tc/jdk-21.0.13.1+2
#   Node 22     /workspace/tmp/tc/node-v22.14.0-linux-x64
#   Android SDK /workspace/tmp/tc/android-sdk      (platforms/android-36, build-tools/35.0.0)
#   Gradle 캐시 /workspace/tmp/tc/gradle-home
#
# 사용:
#   cd store-crm-app
#   KEYSTORE_FILE=/workspace/keys/store-crm-upload.jks \
#   KEYSTORE_PASSWORD=... KEY_ALIAS=storecrm KEY_PASSWORD=... \
#   bash scripts/build-local.sh
#
# 서명 정보를 주지 않으면 AAB 는 서명 없이 나온다(그때는 dist 에서 jarsigner 로 서명).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export JAVA_HOME="${JAVA_HOME:-/workspace/tmp/tc/jdk-21.0.13.1+2}"
export ANDROID_HOME="${ANDROID_HOME:-/workspace/tmp/tc/android-sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export GRADLE_USER_HOME="${GRADLE_USER_HOME:-/workspace/tmp/tc/gradle-home}"
export PATH="$JAVA_HOME/bin:/workspace/tmp/tc/node-v22.14.0-linux-x64/bin:$ANDROID_HOME/build-tools/35.0.0:$PATH"

# 이 환경은 passwd 항목이 없어 Node 의 os.userInfo() 가 실패한다 → Capacitor CLI 가 죽지 않게 스텁
STUB=/workspace/tmp/stub-userinfo.js
if [ ! -f "$STUB" ]; then
  cat > "$STUB" <<'EOF'
const os = require('os');
const orig = os.userInfo.bind(os);
os.userInfo = function (opts) {
  try { return orig(opts); } catch (e) {
    return { uid: 1000, gid: 1000, username: 'sky1982sk', homedir: process.env.HOME || '/workspace', shell: '/bin/sh' };
  }
};
EOF
fi
export NODE_OPTIONS="--require $STUB"

cd "$HERE"

echo "1/5 웹 자산 (원본 미니앱 → www/index.html)"
python3 scripts/sync-web.py

echo "2/5 의존성"
[ -d node_modules ] || npm install --no-audit --no-fund

echo "3/5 안드로이드 프로젝트"
if [ ! -d android ]; then
  npx cap add android
fi
printf 'sdk.dir=%s\n' "$ANDROID_HOME" > android/local.properties
chmod +x android/gradlew
npx cap sync android
python3 scripts/patch-android.py

echo "4/5 아이콘·스플래시"
npx @capacitor/assets generate --android

echo "5/5 빌드 (debug APK · release AAB)"
mkdir -p "$HOME/.android"
cp native-template/debug.keystore "$HOME/.android/debug.keystore"
cd android
./gradlew assembleDebug bundleRelease --no-daemon --offline
cd ..

mkdir -p dist
cp android/app/build/outputs/apk/debug/app-debug.apk dist/store-crm-debug.apk
cp android/app/build/outputs/bundle/release/app-release.aab dist/store-crm-release.aab
ls -lh dist

echo
echo "서명 확인:"
jarsigner -verify dist/store-crm-release.aab | head -2 || true
apksigner verify --print-certs dist/store-crm-debug.apk | grep -E "SHA-1|DN" || true
