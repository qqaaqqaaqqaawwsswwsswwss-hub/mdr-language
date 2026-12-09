# كيف تستخدم MDR — دليل كامل

**للمطورين، للـAI، ولأي شخص يريد يجرّب اللغة.**

> ⚠️ MDR **ليست إنتاجية**. مشروع قيد التطوير. لا تستخدمها في أنظمة حقيقية.

---

## ١) التثبيت — ٣ خطوات

### المتطلبات

| المتطلب | إلزامي؟ | ملاحظة |
|---------|---------|--------|
| Python 3.10+ | **نعم** | المترجم مكتوب بـPython |
| gcc | اختياري | لجسر C |
| rustc | اختياري | لجسر Rust |
| go | اختياري | لجسر Go |
| node | اختياري | لجسر Node |

### التثبيت

```bash
# 1. فك الضغط
unzip MDR-Language-v50.zip -d mdr
cd mdr

# 2. شغّل الاختبارات للتأكد
python3 tests/run_all.py
# المتوقع: 223 نجح، 0 فشل

# 3. جرّب
python3 mdr.py examples/hello.mdr
```

**ماكو `pip install`.** ماكو تبعيات خارجية. Python القياسي فقط.

---

## ٢) أول برنامج

أنشئ `مرحبا.mdr`:

```mdr
let اسمي = "علي"
print("مرحبا،", اسمي, "!")

fn جمع(ا: Int, ب: Int) -> Int {
  return ا + ب
}

print("2 + 3 =", جمع(2, 3))
```

شغّله:

```bash
python3 mdr.py مرحبا.mdr
```

**المخرجات:**
```
═══ المرحلة 1: تحليل لفظي ═══
  ← 24 رمز
═══ المرحلة 2: تحليل نحوي ═══
  ← 3 جملة
═══ المرحلة 3: جمع الدوال ═══
  ← 1 دالة: جمع
═══ المرحلة 3.5: فحص الأنواع الثابتة ═══
  ✅ صفر أخطاء أنواع
═══ المرحلة 4: فحص الآثار ═══
  ✅ صفر انتهاك
═══ المرحلة 5: التنفيذ ═══
مرحبا، علي !
2 + 3 = 5
```

أضف `--quiet` لإخفاء المراحل:

```bash
python3 mdr.py مرحبا.mdr --quiet
```

---

## ٣) كل أوامر التشغيل

| الأمر | الوظيفة |
|-------|---------|
| `python3 mdr.py ملف.mdr` | تشغيل عادي |
| `python3 mdr.py ملف.mdr --quiet` | بلا رسائل المراحل |
| `python3 mdr.py ملف.mdr --vm` | تشغيل عبر bytecode VM (أسرع للحلقات) |
| `python3 mdr.py ملف.mdr --dump-bytecode` | عرض تعليمات bytecode |
| `python3 mdr.py ملف.mdr --history` | سجل قيم المتغيرات |
| `python3 mdr.py ملف.mdr --strict-types` | فحص أنواع صارم (يكتشف كوداً ميتاً) |
| `python3 mdr.py ملف.mdr --no-types` | تخطي فحص الأنواع |
| `python3 mdr.py ملف.mdr --lib=C:path.so` | تحميل مكتبة C |
| `./run.sh test` | كل الاختبارات |
| `./run.sh all` | كل الأمثلة |
| `./run.sh libs` | بناء مكتبات الجسور |

---

## ٤) أدوات التطوير

```bash
# فحص أنواع بلا تنفيذ
python3 mdr_tools.py check ملف.mdr
# ❌ ملف.mdr: 1 خطأ نوع
#   ┌ سطر 5
#   │  print(س + "نص")
#   │  ✗ لا يمكن جمع Int مع Str
#   └ 💡 استخدم str() للتحويل الصريح

# JSON للمحررات (متوافق مع LSP diagnostics)
python3 mdr_tools.py json ملف.mdr

# شجرة التحليل النحوي
python3 mdr_tools.py ast ملف.mdr

# الرموز
python3 mdr_tools.py tokens ملف.mdr

# نوع تعبير
python3 mdr_tools.py types "1.5 * 2"     # → Float

# تنسيق
python3 mdr_tools.py fmt ملف.mdr --write
```

---

## ٥) اللعبة والتطبيق — أمثلة جاهزة

### 🎲 اللعبة

```bash
python3 mdr.py examples/game_guess.mdr
```

لعبة تخمين رقم، بثلاثة لاعبين آليين (بحث ثنائي، عشوائي، خطّي).
**بلا `input()`** — لأن MDR ما عنده إدخال طرفية بعد. اللعبة تحاكي الجولات وتطبع الحوار.

### 📋 التطبيق

```bash
python3 mdr.py examples/app_tasks.mdr
```

نظام مهام كامل: إنشاء جدول، إضافة، استعلام، تحديث، حذف، إحصائيات.
**كل شي بـSQLite مدمج** — بلا تثبيت أي شي.

```mdr
let قاعدة = db_open(":memory:")
db_exec(قاعدة, "CREATE TABLE مهام (id INTEGER PRIMARY KEY, عنوان TEXT, منجز INTEGER)")
db_exec(قاعدة, "INSERT INTO مهام (عنوان, منجز) VALUES (?, ?)", ["اكتب كود", 0])

let الكل = db_query(قاعدة, "SELECT * FROM مهام")
let ع = 0
while ع < len(الكل) {
  print(الكل[ع]["عنوان"])
  ع = ع + 1
}
db_close(قاعدة)
```

### كل الأمثلة

| الملف | يوضح |
|-------|------|
| `hello.mdr` | الأساسيات + الآثار |
| `game_guess.mdr` | **لعبة** — حلقات، منطق، عشوائية |
| `app_tasks.mdr` | **تطبيق** — SQLite كامل |
| `types_demo.mdr` | نظام الأنواع |
| `match_demo.mdr` | مطابقة أنماط |
| `contracts.mdr` | requires / ensures |
| `history.mdr` | تاريخ القيم |
| `par.mdr` | التوازي |
| `bridges.mdr` | جسور اللغات |
| `multi-lang.mdr` | سلسلة 5 لغات |
| `full-stack.mdr` | كل شي معاً |
| `include_demo.mdr` | تضمين ملفات |
| `db_demo.mdr` | قاعدة بيانات |
| `bytecode_demo.mdr` | bytecode وVM |

---

## ٦) الجسور — استدعاء 5 لغات من ملف واحد

```mdr
// C
print(<C>add(3, 4)</C>)

// Rust
print(<Rust>multiply(5, 6)</Rust>)

// Go
print(<Go>sub(10, 3)</Go>)

// Node
print(<Node>Math.sqrt(16)</Node>)

// Python
print(<Python>len("مرحبا")</Python>)
```

**لازم تبني المكتبات أول:**

```bash
./run.sh libs     # يحاول gcc / rustc / go

# بعدها:
python3 mdr.py examples/multi-lang.mdr \
  --lib=C:/tmp/mdrlibs/libmath_c.so \
  --lib=Rust:/tmp/mdrlibs/libmath_rust.so \
  --lib=Go:/tmp/mdrlibs/libmath_go.so
```

**تحذير أمني:** `--lib=` يحمّل **أي** ملف `.so` بدون تحقق. لا تستخدمه مع ملفات ما تثق بها.

---

## ٧) للمطورين — كيف تضيف ميزة

### البنية

```
mdr.py        2,250 سطر  المحلل اللفظي + النحوي + المفسّر + الآثار + العهود + SQLite
mdr_types.py    704 سطر  فاحص الأنواع
mdr_tools.py    299 سطر  أدوات CLI
bytecode.py     623 سطر  مترجم bytecode + VM + Optimizer
bridges.py      640 سطر  جسور اللغات
```

### إضافة كلمة مفتاحية

1. أضفها لـ`KEYWORDS` في `mdr.py:283`
2. أضف token في الـLexer
3. أضف AST node
4. أضف `parse_*` في الـParser
5. أضف تنفيذ في `Interp.run_stmt`
6. أضف تنفيذ في `VM` (لو تريد دعم `--vm`)
7. أضف نوع في `mdr_types.py` لو له دلالة نوعية
8. اكتب اختبار

### إضافة دالة مدمجة

**بالمفسّر** (`mdr.py` — دالة `call`، حواليسطر 1670):
```python
if name == "اسم_الدالة":
    v = self.eval(n.args[0])
    return H(نتيجة, f"اسم_الدالة({v.ori})", v.ops, n.ln)
```

**بالـVM** (`mdr.py` — دالة `call_value`، حواليسطر 1605):
```python
if name == "اسم_الدالة":
    return عملية_على(args_vals)
```

**⚠️ لازم تضيفها بالمكانين** — وإلا `--vm` يفشل. هذا درس تعلّمناه:
`random` و`__list__` كانوا موجودين بالمفسّر فقط، والعبة انكسرت على VM.

---

## ٨) للـAI — كيف تستخدم MDR

### إذا كنت مساعداً آلياً تريد تشغيل كود MDR

```bash
# 1. تحقق من البيئة
python3 --version    # يجب 3.10+

# 2. شغّل الاختبارات
cd mdr && python3 tests/run_all.py    # يجب 223/223

# 3. نفّذ ملف
python3 mdr.py script.mdr --quiet

# 4. تحقق من الأنواع قبل التنفيذ
python3 mdr_tools.py check script.mdr
```

### قرارات التصميم اللي لازم تعرفها

| القرار | السبب |
|--------|-------|
| **لا `input()`** | لا تفاعل طرفية — البرامج تُشغّل نفسها |
| **`let` بلا `const`** | المتغيرات كلها قابلة للتعديل |
| **`random()` بلا بذرة** | لا `seed()` — صعب اختبار العشوائية |
| **`db_open(":memory:")`** | للاختبار؛ مسار ملف للتخزين الدائم |
| **`push`/`pop` فقط** | لا `append`/`insert`/`sort` |
| **`range(n)` يبني قائمة** | لا مولدات — حذر مع `range(1000000)` |
| **`while` بلا حد** | لا timeout — حلقة لا نهائية تعلّق |

### القواعد المهمة للـAI

1. **دائماً** استخدم `--quiet` عشان تفرّق بين مخرجات البرنامج ورسائل المترجم
2. **دائماً** تحقق من `returncode` — 0 نجاح، 2 آثار، 3 تنفيذ، 5 أنواع
3. **لا تفترض** أن `print` متاح بنفسه — هو دالة مدمجة
4. **تذكّر** أن الأخطاء تطلع على stdout مو stderr (باستثناء tracebacks)
5. **لو الكود فشل على `--vm` لكن نجح عادي** — فهذه ثغرة بالـVM، بلّغ عنها

### قالب بسيط

```
اطلب من الـAI:
"اكتب برنامج MDR يحسب الأعداد الأولية حتى 50، تحقق من الأنواع، وشغّله"

الـAI ينفذ:
1. يكتب prim.mdr
2. python3 mdr_tools.py check prim.mdr
3. python3 mdr.py prim.mdr --quiet
4. python3 mdr.py prim.mdr --vm --quiet  (ويقارن)
```

---

## ٩) استكشاف الأخطاء

| المشكلة | الحل |
|---------|------|
| `ModuleNotFoundError: mdr_types` | شغّل من داخل مجلد المشروع |
| `دالة غير معروفة (VM)` | الدالة موجودة بالمفسّر بس مو بالـVM — استخدم بلا `--vm` أو أضفها |
| `خطأ نوع` وأنت متأكد الكود سليم | جرّب `--no-types` — قد يكون إيجابية كاذبة، بلّغ عنها |
| جسر لا يعمل | `./run.sh libs` أولاً، وتأكد من `gcc`/`rustc`/`go` |
| ملف بطيء جداً | جرّب `--vm` — أسرع 230× على الحلقات |
| `include` يفشل | المسار نسبي لمكان الملف، مو لمكانك |

---

## ١٠) ما لا تستخدم MDR له

| ❌ لا | ✅ بدلاً منه |
|------|-------------|
| أنظمة إنتاجية | Python / Rust / Go |
| كود غير موثوق | **لا تشغّل `.mdr` من مصدر مجهول** — sandbox غير مضمون |
| أداء حرج | C / Rust |
| تطبيقات ويب | Node / Python |
| قواعد بيانات كبيرة | PostgreSQL / SQLite مباشرة |

**السبب:** sandbox قائم على قائمة منع نصية، `--lib=` يحمّل أي `.so`، `include` و`db_open` بلا تقييد مسارات، ولا timeout ولا حد ذاكرة.

---

## ١١) الروابط

- **الكود (خاص):** https://github.com/qqaaqqaaqqaawwsswwsswwss-hub/mdr-language
- **الصفحة العامة:** https://qqaaqqaaqqaawwsswwsswwss-hub.github.io/mdr/
- **الفيديو:** https://drive.google.com/file/d/1CBP8SLj2ukYK81kXZOnDfJULJA3DVZkN/view
- **الـZIP:** متاح بمجلد Drive

---

**المشروع مفتوح المصدر (MIT).** ساهم، بلّغ عن أخطاء، أو افرعه.
لكن تذكّر: **قيد التطوير، غير إنتاجي.**

---

## 🎮 الجلسة التفاعلية (REPL) — جديد 5.2

أسرع طريقة لتجربة MDR — بلا ملفات:

```bash
python3 mdr_repl.py
# أو:
python3 mdr_tools.py repl
```

تشوف:
```
>>> let س = 5
✓ عُرِّف: س ✓
>>> print("س =", س)
س = 5
>>> pure fn جمع(ا: Int, ب: Int) -> Int {
...   return ا + ب
... }
✓ عُرِّف: جمع
>>> print(جمع(3, 4))
7
```

**أوامر REPL:**
| الأمر | الوظيفة |
|-------|---------|
| `:help` | المساعدة |
| `:vars` | المتغيرات المعرّفة |
| `:type <تعبير>` | فحص نوع تعبير |
| `:load <ملف>` | تحميل ملف |
| `:save <ملف>` | حفظ الجلسة |
| `:clear` | مسح الشاشة |
| `:reset` | مسح السياق |
| `:quit` | خروج |

الأوامر العربية: `:مساعدة` `:متغيرات` `:نوع` `:تحميل` `:حفظ` `:مسح` `:خروج`

---

## 🐞 مصحح الأخطاء — جديد 5.2

يوقف الكود عند نقاط محددة، تفحص المتغيرات، وتتقدم خطوة بخطوة:

```bash
python3 mdr_debug.py ملف.mdr --bp=5,12
# أو:
python3 mdr_tools.py debug ملف.mdr --bp=5
```

يتوقف عند السطر 5، وتشوف:
```
⏸  توقف عند السطر 5
     5  let ن = جمع(3, 4)
debug ▸ p ن
```

**أوامر المصحح:**
| الأمر | الوظيفة |
|-------|---------|
| `c` / continue | استمر حتى breakpoint تالي |
| `s` / step | خطوة داخل الدوال |
| `n` / next | خطوة بدون دخول |
| `p اسم` | اطبع قيمة متغير |
| `bt` | مكدس الاستدعاء |
| `bp N` | نقطة توقف جديدة |
| `bpl` | اعرض النقاط |
| `l` | اطبع السطر الحالي |
| `q` | خروج |

Enter = خطوة واحدة.
