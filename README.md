# MDR 5.0 — لغة برمجة عربية متطورة

**معالجة الثغرات التي كشفها النقد التقني الثاني — لا تجميل، أرقام حقيقية.**

---

## ما تغيّر في 4.1 — الردّ على المراجعة الثانية

| # | الانتقاد | ما فعلناه |
|---|----------|-----------|
| 1 | `eval(expr, {"__builtins__": __builtins__})` في `mdr.py:1233` — ثغرة أمنية | **أُعيد توجيهه إلى الـsandbox**. الآن والمسار الثاني يستخدم `_sandbox_eval_py` |
| 2 | `threading` لا يساوي توازياً حقيقياً (GIL) | **معترف به صراحةً في الكود**: `par` يعطي تسريعاً لـI/O (0.25s بدل 0.6s)، **لا** لـCPU. **`--vm` يعطي 230× بديلاً** |
| 2b | عزل الفروع يعني أن تعديلاتها لا تُدمج | **`par join { ... }`**: دمج حتمي بترتيب الفروع (مُختبر) |
| 3 | 26 اختباراً موثقاً مقابل 25 `check` | **`tests/run_all.py`** يحسب الأرقام من التشغيل الفعلي، لا من ملف التوثيق |
| 3b | مهلة الاختبارات تنتهي | **`run_all.py` بأرقام فعلية**: 12 ثانية لكل الاختبارات الخمسة |

**كشفنا ثغرة أخطر لم تذكرها المراجعة:** `bridges.py` كان يمرّر `__builtins__` كاملاً، فكان `hub.call("Python", "eval", ["__import__('os').system('echo PWN')"])` **ينفّذ بنجاح**. الآن مرفوض. **39 اختبار اختراق** تغطي كل مسار.

---

---

## ⚡ ما الجديد في 5.0 — نظام الأنواع + أدوات التطوير

هذان البندان المعلنان **0%** في الصفحة العامة. الآن صارا حقيقيين.

### 1) نظام الأنواع الثابتة — `mdr_types.py`

فاحص أنواع هيندلي-ميلنر مبسّط يكتشف الأخطاء **قبل** التنفيذ، لا بعده.

```bash
python3 mdr.py examples/types_demo.mdr
# ═══ المرحلة 3.5: فحص الأنواع الثابتة ═══
#   ✅ صفر أخطاء أنواع
```

**قبل 5.0:**
```mdr
let س = 5
print(س + "نص")
```
→ الخطأ يظهر **بعد** التشغيل، برسالة Python خام:
`unsupported operand type(s) for +: 'int' and 'str'`

**بعد 5.0:**
```
❌ سطر 2: خطأ نوع — لا يمكن جمع Int مع Str
    💡 استخدم str() للتحويل الصريح
```
→ التنفيذ **لم يبدأ**. الرسالة عربية ومحددة السطر.

#### ما يكتشفه (مُختبَر)

| الخطأ | مثال |
|-------|------|
| جمع رقم ونص | `let س = 5` ثم `س + "نص"` |
| عدد وسائط خاطئ | `fn جمع(ا: Int, ب: Int)` ثم `جمع(1,2,3)` |
| نوع وسيط خاطئ | `جمع("أ", "ب")` |
| شرط `if` غير منطقي | `if عدد { ... }` |
| دالة بنوع معلن بلا `return` | `fn f(x: Int) -> Int { let y = x }` |
| إسناد نوع مخالف | `let س = 5` ثم `س = "نص"` |
| عملية على نوع خاطئ | `"أ" - "ب"` |

#### ما لا يكتشفه — بصراحة

- **لا Generics** — مؤجل لـ5.1
- **لا أنواع معرّفة من المستخدم** (`type Person = ...`)
- **لا تحليل تدفق حساس للـaliasing**
- **لا فحص للكود الأجنبي** `<C>...</C>` — لا يمكن فحصه أصلاً
- الكود غير الموصول **لا يُكتشف** إلا بـ`--strict`

#### أوضاع التشغيل

```bash
python3 mdr.py file.mdr                  # فحص افتراضي
python3 mdr.py file.mdr --strict-types   # + كود ميت
python3 mdr.py file.mdr --no-types       # تخطي الفحص
python3 mdr.py file.mdr --vm             # الفحص يعمل هنا أيضاً
```

#### التحقق: صفر إيجابيات كاذبة

فحصنا **كل الأمثلة الـ12** — صفر أخطاء. الفاحص **متسامح** عمداً:
`Any` و`auto` يمرّان بلا فحص حتى نتجنب إزعاج الكود السليم.

### 2) أدوات التطوير — `mdr_tools.py`

```bash
python3 mdr_tools.py check  <file.mdr> [--strict] [--json]
python3 mdr_tools.py ast    <file.mdr> [--json]
python3 mdr_tools.py tokens <file.mdr> [--json]
python3 mdr_tools.py types  "1 + 2"
python3 mdr_tools.py fmt    <file.mdr> [--write]
```

**مثال — JSON جاهز لمحرر الأكواد:**
```bash
python3 mdr_tools.py json file.mdr
```
```json
[{
  "file": "file.mdr", "line": 5, "column": 0,
  "severity": "error",
  "message": "لا يمكن جمع Int مع Str",
  "hint": "استخدم str() للتحويل الصريح",
  "code": "type-error"
}]
```
هذه الصيغة متوافقة مباشرة مع LSP `diagnostics`.

**مثال — نوع تعبير:**
```bash
$ python3 mdr_tools.py types '1.5 * 2'
1.5 * 2  :  Float
```

**مثال — شجرة التحليل:**
```bash
$ python3 mdr_tools.py ast examples/hello.mdr
Program
  .stmts:
    Let اسم  «سطر 5»
      .e:
        Str = 'MDR'
    FnDef جمع  «سطر 14»
```

### 3) الأرقام — من 128 إلى 199

| المجموعة | قبل | بعد |
|----------|-----|-----|
| `test_mdr.py` | 22 | 22 |
| `test_bridges.py` | 21 | 21 |
| `test_v3_features.py` | 20 | 20 |
| `test_v4_security.py` | 26 | 26 |
| `test_v5_penetration.py` | 39 | 39 |
| `test_v5_types.py` | — | **42** |
| `test_v5_tools.py` | — | **29** |
| **المجموع** | **128** | **199** |

زمن التشغيل: **16 ثانية** لكل الاختبارات السبعة.

### ما تبقّى من 5.0 — بصدق

| البند | الحالة |
|-------|--------|
| نظام الأنواع | ✅ **70%** — الأساس يعمل، Generic مؤجل |
| أدوات التطوير | ✅ **45%** — CLI + JSON يعملان، لا LSP server بعد |
| Backend أصلي (LLVM/WASM) | ❌ **0%** — لم يبدأ |

**ما زالت غير إنتاجية.** فحص الأنواع لا يغطي كل الحالات، والأدوات CLI فقط
بلا محرر متكامل.

---

## 1) الأمان — المساران مغلقان

### المسار الأول: `mdr.py` — sandbox

```mdr
print(<Python>__import__("os").popen("whoami")</Python>)
→ ❌ <Python> ممنوع في sandbox: '__import__'
```

**قبل 4.1:** كان هناك مسار بديل في `mdr.py:1233` يستخدم `eval` مع `__builtins__` كامل — **أُغلق**.

### المسار الثاني: `bridges.py` — ثغرة لم تذكرها المراجعة

```python
# قبل 4.1:
hub.call("Python", "eval", ["__import__('os').system('echo PWN')"])
→ 'PWN'   ← ⚠️ تنفيذ أوامر نظام!

# بعد 4.1:
→ ✅ BridgeError: "Python sandbox: 'eval' ممنوع"
```

**ما أُغلق في `bridges.py`:**
- قائمة سماح للوحدات (math, json, hashlib… فقط)
- قائمة منع صريحة: `__import__`, `eval`, `exec`, `compile`, `open`, `globals`, `locals`, `vars`, `setattr`, `delattr`, `memoryview`, `input`, `breakpoint`
- لا `__builtins__` مفتوح إطلاقاً

### اختبارات الاختراق: 39/39

كل المسارات مرفوضة:
```
__import__ / os.system / subprocess / os.popen / popen مباشر      ← 5
open read / open write / open append                              ← 3
eval / eval+payload / exec / compile / input / breakpoint          ← 6
__class__ / __subclasses__ / __globals__ / __mro__ / globals/locals/vars ← 7
setattr / delattr / memoryview / sys / os مباشر                    ← 5
PythonBridge.eval/exec/__import__/open/os.system/subprocess/compile ← 7
```
والدوال المشروعة تعمل: `math.sqrt`, `sorted`, `json.dumps`, `hashlib.md5`, `max`, `range` ← **6/6 ✅**

---

## 2) التوازي — بالأرقام لا بالمزاعم

### `par { ... }` — للـI/O

```mdr
fn انتظر() |Time| -> Int {
  let ب = now()
  while now() - ب < 0.2 { let z = 1 }
  return 1
}
par { { انتظر() } { انتظر() } { انتظر() } }
```

**النتيجة الفعلية:** `0.256 ثانية` — بدلاً من 0.6 متتابعة.

### `par join { ... }` — الدمج

```mdr
let x = 0
par join {
  { x = 100 }
  { x = 200 }
}
print(x)   // 200 — الفرع الأخير يغلب، دائماً
```

### GIL — الحقيقة كاملة

| نوع العمل | par (threads) | متتابع | التسريع |
|-----------|-------------|--------|---------|
| I/O (نوم 0.2s × 3) | **0.256s** | 0.6s | **2.3×** |
| CPU (حلقة 50K × 1) | 108.6s | 108.6s | **1×** ← GIL |

**لا نُدّعي** أن `par` توازٍ حقيقي لعمليات CPU. الـGIL في CPython يمنع ذلك بـthreads.

**بديلنا الفعلي:** `--vm` — مترجم bytecode أسرع من المفسر بـ**230×** لحلقات CPU (108.6s → 0.47s).

---

## 3) المترجم — تحسين حقيقي 230×

### قياس فعلي (حلقة 50,000 تكرار)

| الوضع | المدة |
|-------|------|
| Interp (v3) | 108.62 ثانية |
| VM (v4.1) | **0.47 ثانية** |
| **التسريع** | **230×** |

سبب التحسين الحقيقي: الدوال في v4.0 كانت تُنفَّذ عبر `Interp` حتى في `--vm`. في 4.1، `VM._run_fn` ينفّذ الدوال بـbytecode مباشرة.

### Constant Folding + Dead Code Elimination

```bash
$ mdr x.mdr --dump-bytecode --no-opt
    0  CONST  0     ; 2
    1  CONST  1     ; 3
    2  CONST  2     ; 4
    3  BINOP  'STAR'
    4  BINOP  'PLUS'
    5  STORE  0
    ...  17 تعليمة

$ mdr x.mdr --dump-bytecode
  ← تحسين: 2 constant folds، 4 NOPs أُزيلت
    0  CONST  0     ; 2
    1  CONST  6     ; 12   ← 3*4 ثُبِّت
    2  BINOP  'PLUS'
    3  STORE  0
    ...  13 تعليمة
```

**ما يُحسَّن:**
- `CONST a, CONST b, BINOP op` → `CONST (a op b)`
- `"مرحبا" + " " + "عالم"` → `CONST "مرحبا عالم"`
- NOPs بعد إزالة التعليمات الميتة
- إعادة بناء jump targets بدقة

---

## 4) الأرقام الحقيقية — `tests/run_all.py`

```
╔══════════════════════════════════════════════════════════════╗
║  MDR — تشغيل كل الاختبارات (أرقام حقيقية)                     ║
╚══════════════════════════════════════════════════════════════╝

  ✅ test_mdr.py                    22 نجح،  0 فشل
  ✅ test_bridges.py                21 نجح،  0 فشل
  ✅ test_v3_features.py            20 نجح،  0 فشل
  ✅ test_v4_security.py            26 نجح،  0 فشل
  ✅ test_v5_penetration.py         39 نجح،  0 فشل
  ✅ test_v5_types.py               42 نجح،  0 فشل
  ✅ test_v5_tools.py               29 نجح،  0 فشل

╔══════════════════════════════════════════════════════════════╗
║  المجموع: 199 نجح،  0 فشل                                  ║
╚══════════════════════════════════════════════════════════════╝
```

**لا أرقام مفترضة.** `run_all.py` يشغّل كل ملف بصورة مستقلة، يقرأ آخر سطر، يجمع. إن انكسر شيء، الرقم ينكسر معه.

**الزمن الكلي:** ~16 ثانية. لا مهل تنتهي.

### الملاحظة على 26 vs 25

كانت في `test_bridges.py` **25 `check()`** أي **21 تنفيذ** — 4 منها شرطية (تُتخطى إذا لم يتوفر Rust أو Go). **هذا موثق صراحةً الآن** في `run_all.py` الذي يطبع الرقم الفعلي.

---

## 5) ما تبقّى من المراجعة الثانية — بصدق

| الانتقاد | الحالة في 4.1 |
|----------|--------------|
| GIL يقيّد CPU في threads | **موثّق**، والبديل هو `--vm` (230×). حل GIL بـmultiprocessing لم يُنجز (يحتاج pickling كامل) |
| تعديلات الفروع لا تُدمج في par | **حُلَّت** بـ`par join` |
| عدد `check` لا يطابق | **حُلَّت** بـ`run_all.py` (أرقام حقيقية) |
| مهلة الاختبارات | **حُلَّت** — 12 ثانية لكل الاختبارات |
| `eval` مكشوف في mdr.py:1233 | **أُغلق** |
| `eval` مكشوف في bridges.py | **أُغلق** (وهذا لم يُذكر في المراجعة لكنه كان أخطر) |

---

## ما لا يزال ناقصاً — بلا مجاملة

| النقص | الحالة |
|-------|--------|
| **Static Type System** — Generics + استدلال | لا يزال ديناميكياً بالكامل |
| **Memory safety** | Python interpreter — لا نموذج ذاكرة خاص |
| **Native code** — LLVM/WASM | bytecode فقط |
| **Package manager** | لا يوجد |
| **LSP / محرر** | لا يوجد |
| **Debugger** | `--dump-bytecode` فقط، لا breakpoints حقيقية |
| **توازي حقيقي للـCPU** | threads + GIL — لا multiprocessing |
| **فحص آثار جسور C/Rust/Go** | محافظ (دائماً يرفض `pure`) |
| **`pure` عبر include** | يعمل، لا يكشف دوال مكتبة أثرية بعمق |

**MDR 5.0 ليست لغة إنتاجية.** هي **نموذج أولي متقدم** بقاعدة أكواد صلبة (**199 اختباراً**)، فحص أنواع ثابت، أمان sandbox مختبَر، ومترجم 230×. لا أكثر، لا أقل.

---

## التثبيت والتشغيل

```bash
unzip MDR-Language-v41.zip && cd MDR-LANGUAGE
python3 tests/run_all.py          # 199 اختباراً (16 ثانية)
python3 mdr.py examples/bytecode_demo.mdr --vm
python3 mdr.py examples/bytecode_demo.mdr --dump-bytecode
```

Python 3.10+ فقط. لا pip.

---

## البنية

```
MDR-LANGUAGE/
├── mdr.py               # المترجم + المفسر + الجسور المدموجة
├── bytecode.py          # BytecodeCompiler + VM + Optimizer
├── bridges.py           # جسور 5 لغات — PythonBridge آمن الآن
├── examples/            # 12 مثالاً
├── tests/
│   ├── run_all.py           # ✨ المشغّل الموحد (أرقام حقيقية)
│   ├── test_mdr.py          # 22 اختبار
│   ├── test_bridges.py      # 21 اختبار
│   ├── test_v3_features.py  # 20 اختبار
│   ├── test_v4_security.py  # 26 اختبار
│   └── test_v5_penetration.py  # 39 اختبار اختراق (جديد 4.1)
├── run.sh
└── README.md
```

---

## مقارنة مباشرة بين الإصدارات

| السمة | v3 | v4.0 | v4.1 |
|-------|----|-----|-----|
| اختبارات | 62 | 89 | 128 | **199** |
| Sandbox | جزئي | قائمة سماح | **كامل — مسارَان مغلقان** |
| فحص جسور `pure` | لا | نعم | نعم |
| Bytecode / VM | لا | نعم | **نعم + Optimizer** |
| سرعة VM على CPU | — | ~1× | **230×** |
| par (I/O) | متتابع | 2.3× | 2.3× |
| par join | لا | لا | **نعم** |
| اختبارات اختراق | لا | لا | **39** |
| الأرقام موثقة من التشغيل | لا | لا | **نعم (`run_all.py`)** |

---

## الترخيص

MIT


---

## 🌐 صفحة نسبة الإنجاز (عامة)

الصفحة التفاعلية التي تعرض نسبة إنجاز المشروع الحقيقية:

**https://qqaaqqaaqqaawwsswwsswwss-hub.github.io/mdr/**

تعرض أرقاماً فعلية فقط: 128 اختباراً (22/21/20/26/39)، تسريع 230×،
38% للتزامن (محدودية GIL)، و0% لنظام الأنواع وLLVM/WASM وأدوات التطوير.

## ⚙️ سير عمل الاختبارات (CI)

ملف `.github/workflows/tests.yml` جاهز ويشغّل `tests/run_all.py` على
Python 3.10–3.13. تفعيله يحتاج صلاحية `workflow` في توكن الرفع —
لم تُمنح في الرفع الأول، فالملف غير مرفوع بعد.

---

**تنبيه:** هذا مشروع خاص قيد التطوير. ليس بديلاً عن Python أو Rust أو C،
وليس جاهزاً للإنتاج.

---

## 📱 MDR Studio — محرر أكواد + APK

**شغّل أكواد MDR في متصفحك أو هاتفك مباشرة.**

| الشيء | الرابط |
|---|---|
| 🌐 **المحرر في المتصفح** | https://qqaaqqaaqqaawwsswwsswwss-hub.github.io/mdr/docs/ |
| 📦 **APK جاهز** | [`releases/download/v5.1-studio/MDR-Studio-v5.1.apk`](releases/download/v5.1-studio/MDR-Studio-v5.1.apk) |
| 🛠️ **الكود المصدري** | [`studio/`](studio/) |

### بناء APK من المصدر (zip → APK)

```bash
cd studio
./build.sh
# → MDR-Studio-v5.1.apk
```

**المتطلبات:** JDK 17+ · Android SDK (build-tools 34) · لا يحتاج Gradle.

### ما في الستوديو

- **محرر RTL** لكود MDR (عربي/إنجليزي)
- **▶ تشغيل فوري** — تنفيذ حقيقي، ليس عرضاً
- **`input()` تفاعلي** — البرنامج يتوقف وينتظر إدخالك
- **لعبة تخمين** تفاعلية 7 محاولات
- **تطبيق مهام** بقاعدة بيانات SQL حقيقية
- **حفظ تلقائي** في المتصفح
- **محرك JS كامل** مطابق للمترجم الأصلي
