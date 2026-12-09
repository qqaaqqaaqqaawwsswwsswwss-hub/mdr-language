"""اختبارات نظام الأنواع الثابتة — MDR 5.0"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mdr_types as T

PASS = 0
FAIL = 0
FAILED_NAMES = []


def check(name: str, cond: bool):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        FAILED_NAMES.append(name)
        print(f"  ❌ {name}")


def errs(src: str, strict=False):
    return T.TypeChecker(strict=strict).check_source(src)


def no_err(src: str) -> bool:
    return len(errs(src)) == 0


def has_err(src: str, needle: str = "") -> bool:
    e = errs(src)
    if not e:
        return False
    if not needle:
        return True
    return any(needle in x.msg for x in e)


print("═══ 1: أنواع أساسية ═══")
check("Int يُفهم", T.parse_type_name("Int") == T.INT)
check("int بحروف صغيرة", T.parse_type_name("int") == T.INT)
check("نص بالعربي", T.parse_type_name("نص") == T.STR)
check("Bool", T.parse_type_name("Bool") == T.BOOL)
check("auto = Any", T.parse_type_name("auto") == T.ANY)

print("═══ 2: التوحيد (unify) ═══")
check("Int+Float → Float", T.unify(T.INT, T.FLOAT) == T.FLOAT)
check("Int+Int → Int", T.unify(T.INT, T.INT) == T.INT)
check("Int+Str → فشل", T.unify(T.INT, T.STR) is None)
check("Str+Str → Str", T.unify(T.STR, T.STR) == T.STR)
check("Any+Int → Any", T.unify(T.ANY, T.INT) == T.ANY)
check("Bool+Int → فشل", T.unify(T.BOOL, T.INT) is None)

print("═══ 3: أنواع مركبة ═══")
check("[Int] == [Int]", T.unify(T.TList(T.INT), T.TList(T.INT)) == T.TList(T.INT))
check("[Int] != [Str]", T.unify(T.TList(T.INT), T.TList(T.STR)) is None)
check("fn(Int)->Str", T.unify(T.TFunc([T.INT], T.STR), T.TFunc([T.INT], T.STR)) is not None)
check("fn بعدد مختلف → فشل", T.unify(T.TFunc([T.INT], T.STR), T.TFunc([T.INT, T.INT], T.STR)) is None)
check("اسم [Int] صحيح", T.TList(T.INT).name() == "[Int]")

print("═══ 4: اكتشاف أخطاء فعلية ═══")
check("جمع رقم + نص", has_err('let x = 5\nprint(x + "a")', "جمع"))
check("طرح نص", has_err('let s = "a"\nlet n = 3\nlet z = s - n', "MINUS"))
check("عدد وسائط خاطئ",
      has_err("fn f(a: Int, b: Int) -> Int { return a + b }\nprint(f(1,2,3))", "تتوقع"))
check("نوع وسيط خاطئ",
      has_err('fn sq(x: Int) -> Int { return x * x }\nlet y = sq("hi")', "وسيط"))
check("شرط if غير منطقي", has_err("let x = 5\nif x { print(1) }", "Bool"))
check("دون return مع نوع معلن",
      has_err("fn f(x: Int) -> Int { let y = x * 2 }", "إرجاع"))
check("إسناد نوع خاطئ", has_err('let x = 5\nx = "نص"', "إسناد"))

print("═══ 5: صفر إيجابيات كاذبة ═══")
check("int + float سليم", no_err("let a = 1\nlet b = 2.5\nprint(a + b)"))
check("جمع نصوص", no_err('let a = "x"\nlet b = "y"\nprint(a + b)'))
check("print متعدد الوسائط", no_err('print(1, 2, 3)'))
check("دالة auto بلا return", no_err("fn f(x: Int) { print(x) }"))
check("match مع wildcard يعيد", no_err(
    'fn f(x: Int) -> Str {\n  match x {\n    1 => { return "a" }\n'
    '    _ => { return "b" }\n  }\n}'))
check("دالة نقية سليمة", no_err("fn add(a: Int, b: Int) -> Int { return a + b }"))
check("متغير غير معروف يتسامح", no_err("print(unknown_var)"))
check("مقارنة أرقام", no_err("let x = 5\nlet b = x > 3\nprint(b)"))
check("سلسلة مقارنات نصية", no_err('let a = "x"\nlet b = a == "y"\nprint(b)'))

print("═══ 6: استدلال النوع ═══")
tc = T.TypeChecker()
check("استدلال Int", T.infer_expression_type("5") == "Int")
check("استدلال Float", T.infer_expression_type("1.5") == "Float")
check("استدلال Str", T.infer_expression_type('"hi"') == "Str")
check("استدلال Bool", T.infer_expression_type("true") == "Bool")

print("═══ 7: الكود الميت (strict) ═══")
dead = "fn f() -> Int {\n  return 1\n  print(2)\n}"
check("strict يكتشف الميت", len(errs(dead, strict=True)) > 0)
check("غير strict يتسامح", len(errs(dead, strict=False)) == 0)

print("═══ 8: تكامل مع المترجم ═══")
import subprocess
r = subprocess.run(
    [sys.executable, "mdr.py", "examples/hello.mdr", "--quiet"],
    capture_output=True, text=True,
    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
check("hello.mdr يشتغل مع فحص الأنواع", r.returncode == 0)

# ملف فيه خطأ نوع يجب أن يُرفض
bad_path = "/tmp/_mdr_bad_type.mdr"
with open(bad_path, "w", encoding="utf-8") as f:
    f.write('let x = 5\nprint(x + "text")\n')
r2 = subprocess.run(
    [sys.executable, "mdr.py", bad_path, "--quiet"],
    capture_output=True, text=True,
    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
check("المترجم يرفض خطأ النوع", r2.returncode != 0)
check("رسالة الخطأ مفيدة", "نوع" in (r2.stdout + r2.stderr))

# --no-types يتجاوز
r3 = subprocess.run(
    [sys.executable, "mdr.py", "examples/hello.mdr", "--quiet", "--no-types"],
    capture_output=True, text=True,
    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
check("--no-types يتجاوز الفحص", r3.returncode == 0)

os.path.exists(bad_path) and os.remove(bad_path)

print()
print(f"═══ النتيجة: {PASS} نجح، {FAIL} فشل ═══")
if FAILED_NAMES:
    print("فشلت:", ", ".join(FAILED_NAMES))
sys.exit(0 if FAIL == 0 else 1)
