# MDR Studio v5.1

**محرر أكواد عربي + لعبة + تطبيق + APK جاهز.**

كل شيء يعمل أوفلاين. لا إنترنت. لا حساب. لا تثبيت.

---

## ⚡ الأسرع: حوّل الـzip إلى APK بأمر واحد

```bash
unzip MDR-Studio-v5.1-source.zip
cd mdr-apk
./build.sh
# → MDR-Studio-v5.1.apk  ✅ موقّع وجاهز للتثبيت
```

`build.sh` يكتشف Android SDK تلقائياً. إذا لم يجده:

```bash
export ANDROID_SDK=/path/to/android-sdk
./build.sh
```

**المتطلبات:** JDK 17+ · Android SDK (build-tools 34 · platform android-34) · `zip` · `keytool`
لا يحتاج Gradle إطلاقاً.

---

## 📦 ما في الحزمة

```
mdr-apk/
├── build.sh                  ← حوّل المصدر إلى APK
├── MDR-Studio-v5.1.apk       ← APK جاهز (موقّع، 33KB)
├── mdr-release.keystore      ← مفتاح التوقيع (كلمة السر: mdrstudio2026)
├── AndroidManifest.xml
├── app/src/com/mdr/studio/
│   └── MainActivity.java     ← WebView wrapper
├── res/                      ← أيقونات + نصوص
├── assets/
│   ├── index.html            ← واجهة المحرر (RTL عربي)
│   └── engine.js             ← محرك MDR الكامل بـJavaScript
└── examples/
    ├── hello.mdr
    ├── game_guess.mdr
    └── app_tasks.mdr
```

---

## 🎮 اللعبة والتطبيق

### اللعبة (تفاعلية حقيقية)
من تبويب **لعبة** → اضغط **تشغيل** → سيسألك رقمك → اكتب وأرسل.
لديك 7 محاولات. التلميحات: ⬆️ أكبر / ⬇️ أصغر.

### التطبيق (قاعدة بيانات)
من تبويب **تطبيق** → **تشغيل** → يعرض قائمة مهام، يحسب النسبة، يُنجز ويحذف.
كل شيء SQL حقيقي (مبني في المحرك).

### المحرر
- اكتب كود MDR (عربي أو إنجليزي)
- **▶ تشغيل** فوراً
- `input()` يعمل: يتوقف البرنامج وينتظر إدخالك
- **حفظ تلقائي** في المتصفح (localStorage)
- **📚 أمثلة** جاهزة

---

## 🔧 المحرك

`assets/engine.js` — تنفيذ MDR كامل في JavaScript:
- محلل لفظي + محلل نحوي + مفسّر شجري
- أرقام عربية-هندية (٠-٩)
- معرّفات عربية
- `print` `len` `str` `int` `abs` `min` `max` `range` `random` `push` `pop` `input`
- SQL مصغّر: `CREATE / INSERT / SELECT / COUNT / WHERE / ORDER BY / UPDATE / DELETE`
- `db_open` `db_exec` `db_query` `db_close`
- PRNG حتمي (بذرة) — نفس البذرة = نفس النتيجة
- حماية من الحلقات اللانهائية (8M خطوة)
- **مطابق للمترجم الأصلي**: `app_tasks.mdr` يطابق Python سطراً بسطر (46/46)

---

## 🧪 التحقق

```bash
# اختبر المحرك في Node
node examples/test_engine.js
# → 10 نجح، 0 فشل
```

---

## 🔗 الروابط

- **المستودع:** https://github.com/qqaaqqaaqqaawwsswwsswwss-hub/mdr-language
- **الصفحة الحية:** https://qqaaqqaaqqaawwsswwsswwss-hub.github.io/mdr/

---

## ⚠️ ملاحظات

- **التوقيع:** المفتاح `mdr-release.keystore` مرفق. كلمة السر `mdrstudio2026`.
  لتوزيع Google Play، استخدم مفتاحك الخاص.
- **الأمان:** المحرك مصغّر للعرض والتعليم، وليس بديلاً عن المترجم الكامل
  (لا sandbox شبكي، لا حدود ذاكرة صارمة).
- **minSdk 21** (أندرويد 5.0+) · **targetSdk 34** (أندرويد 14)
- **لا أذونات إنترنت** — التطبيق أوفلاين بالكامل.

---

MDR Language v5.1 · 223/223 اختبار ناجح · ديسمبر 2025
