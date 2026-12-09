#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
#  MDR Studio — بناء APK من المصدر بدون Gradle
#  الاستخدام:  ./build.sh
#  الناتج:     MDR-Studio-v5.1.apk  (موقّع وجاهز للتثبيت)
# ═══════════════════════════════════════════════════════════════
set -euo pipefail

cd "$(dirname "$0")"

# ─── اكتشاف Android SDK ───
SDK="${ANDROID_SDK:-${ANDROID_HOME:-}}"
if [ -z "$SDK" ]; then
  for cand in "$HOME/android-sdk" "$HOME/Android/Sdk" "/usr/lib/android-sdk" "/opt/android-sdk"; do
    [ -d "$cand/build-tools" ] && SDK="$cand" && break
  done
fi
if [ -z "$SDK" ] || [ ! -d "$SDK/build-tools" ]; then
  echo "❌ لم أجد Android SDK. عيّن المتغير:  export ANDROID_SDK=/path/to/sdk"
  exit 1
fi

BT="$(ls -d "$SDK"/build-tools/*/ 2>/dev/null | sort -V | tail -1)"
PLATFORM="$SDK/platforms/android-34/android.jar"
[ -f "$PLATFORM" ] || PLATFORM="$(ls "$SDK"/platforms/*/android.jar 2>/dev/null | sort -V | tail -1)"
BT="${BT%/}"

AAPT2="$BT/aapt2"
D8="$BT/d8"
APKSIGNER="$BT/apksigner"
ZIPALIGN="$BT/zipalign"

for t in "$AAPT2" "$D8" "$APKSIGNER"; do
  [ -x "$t" ] || { echo "❌ أداة مفقودة: $t"; exit 1; }
done
[ -f "$PLATFORM" ] || { echo "❌ android.jar مفقود"; exit 1; }

echo "════════════════════════════════════════"
echo "  MDR Studio — بناء APK"
echo "════════════════════════════════════════"
echo "SDK:      $SDK"
echo "Build:    $BT"
echo "Jar:      $PLATFORM"
echo ""

# ─── مجلدات العمل ───
OUT="build"
rm -rf "$OUT"
mkdir -p "$OUT/compiled" "$OUT/classes" "$OUT/dex" "$OUT/assets"

# ─── 1) تجميع الموارد ───
echo "▸ [1/6] تجميع الموارد…"
"$AAPT2" compile --dir res -o "$OUT/compiled/res.zip"

# ─── 2) ربط الموارد + المانيفست + الأصول ───
echo "▸ [2/6] ربط الموارد والأصول…"
"$AAPT2" link \
  -o "$OUT/base.apk" \
  -I "$PLATFORM" \
  --manifest AndroidManifest.xml \
  -A assets \
  --java "$OUT/gen" \
  --min-sdk-version 21 \
  --target-sdk-version 34 \
  --auto-add-overlay \
  "$OUT/compiled/res.zip"

# ─── 3) توليد R.java + تجميع جافا ───
echo "▸ [3/6] تجميع كود جافا…"
mkdir -p "$OUT/gen"
javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$PLATFORM" \
  -d "$OUT/classes" \
  $(find app/src "$OUT/gen" -name '*.java')

# ─── 4) تحويل إلى DEX ───
echo "▸ [4/6] توليد DEX…"
"$D8" --lib "$PLATFORM" --min-api 21 \
  --output "$OUT/dex" \
  $(find "$OUT/classes" -name '*.class')

# ─── 5) حزم dex داخل APK ───
echo "▸ [5/6] حزم DEX…"
cd "$OUT"
cp base.apk unsigned.apk
zip -q -j unsigned.apk dex/classes.dex
cd ..

# ─── 6) محاذاة + توقيع ───
echo "▸ [6/6] محاذاة وتوقيع…"
if [ -x "$ZIPALIGN" ]; then
  "$ZIPALIGN" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
  SIGN_SRC="$OUT/aligned.apk"
else
  SIGN_SRC="$OUT/unsigned.apk"
fi

# ─── اختيار المفتاح ───
# 1) المفتاح المرفق داخل المشروع  2) متغيرات البيئة  3) توليد تلقائي
if [ -z "${KEYSTORE:-}" ] && [ -f mdr-release.keystore ]; then
  KEYSTORE="mdr-release.keystore"
fi
KS_PASS="${KS_PASS:-mdrstudio2026}"
KS_ALIAS="${KS_ALIAS:-mdrstudio}"

if [ ! -f "${KEYSTORE:-}" ]; then
  echo "▸ لا يوجد keystore — نولّد مفتاحاً جديداً…"
  KEYSTORE="$OUT/mdr-release.keystore"
  keytool -genkeypair -v \
    -keystore "$KEYSTORE" -storepass "$KS_PASS" -keypass "$KS_PASS" \
    -alias "$KS_ALIAS" -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=MDR Studio, OU=MDR, O=MDR Language, L=Baghdad, C=IQ" >/dev/null 2>&1
  echo "  ✓ وُلّد: $KEYSTORE  (احتفظ به للتحديثات)"
fi

FINAL="MDR-Studio-v5.1.apk"
"$APKSIGNER" sign \
  --ks "$KEYSTORE" --ks-pass "pass:$KS_PASS" \
  --ks-key-alias "$KS_ALIAS" --key-pass "pass:$KS_PASS" \
  --out "$FINAL" "$SIGN_SRC"

"$APKSIGNER" verify "$FINAL" && echo "✅ التوقيع سليم"

SIZE=$(stat -c%s "$FINAL" 2>/dev/null || stat -f%z "$FINAL")
echo ""
echo "════════════════════════════════════════"
echo "  ✅ اكتمل البناء"
echo "  📦 $FINAL  ($SIZE بايت)"
echo "════════════════════════════════════════"
echo "التثبيت:  adb install $FINAL"
echo "أو انسخ الملف للهاتف واضغط عليه."
