#!/usr/bin/env python3
"""
اختبارات MDR — تتحقق من أن كل قدرة تعمل وأن المترجم يرفض ما يجب رفضه.
"""
import subprocess
import sys
import os
import textwrap
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
MDR = os.path.join(os.path.dirname(HERE), "mdr.py")

PASSED = 0
FAILED = 0
FAILS = []


def run_src(src: str, args=None) -> tuple[int, str]:
    """يشغّل مصدر MDR ويعيد (كود الخروج، الخرج). ملف مؤقت معزول لكل تشغيل."""
    tmpd = tempfile.mkdtemp(prefix="mdr_t1_")
    tmp = os.path.join(tmpd, "_test.mdr")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(src))
        cmd = [sys.executable, MDR, tmp] + (args or [])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def check(name: str, cond: bool, detail: str = ""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  ✅ {name}")
    else:
        FAILED += 1
        FAILS.append(name)
        print(f"  ❌ {name}")
        if detail:
            print(f"     {detail[:400]}")


# ══════════════════════════════════════════════════════════
#  1. الأساسيات
# ══════════════════════════════════════════════════════════
print("\n═══ 1. الأساسيات ═══")

rc, out = run_src('print("مرحبا")')
check("طباعة بسيطة", rc == 0 and "مرحبا" in out, out)

rc, out = run_src("print(2 + 3 * 4)")
check("أولوية العمليات (2+3*4=14)", rc == 0 and "14" in out, out)

rc, out = run_src("print((2 + 3) * 4)")
check("أقواس ((2+3)*4=20)", rc == 0 and "20" in out, out)

rc, out = run_src("let x = 10\nlet y = x * 2\nprint(y)")
check("متغيرات (10*2=20)", rc == 0 and "20" in out, out)

rc, out = run_src('let s = "MDR"\nprint(s)')
check("نصوص", rc == 0 and "MDR" in out, out)

rc, out = run_src("if 5 > 3 { print(\"كبير\") } else { print(\"صغير\") }")
check("شرط if/else", rc == 0 and "كبير" in out, out)

rc, out = run_src("""
let i = 0
let مجموع = 0
while i < 5 {
  مجموع = مجموع + i
  i = i + 1
}
print(مجموع)
""")
check("حلقة while (0+1+2+3+4=10)", rc == 0 and "10" in out, out)

# ══════════════════════════════════════════════════════════
#  2. الدوال
# ══════════════════════════════════════════════════════════
print("\n═══ 2. الدوال ═══")

rc, out = run_src("""
pure fn مربع(x: Int) -> Int {
  return x * x
}
print(مربع(7))
""")
check("دالة نقية (7²=49)", rc == 0 and "49" in out, out)

rc, out = run_src("""
pure fn جمع(a: Int, b: Int) -> Int {
  return a + b
}
print(جمع(100, 23))
""")
check("دالة ببارامترين (100+23=123)", rc == 0 and "123" in out, out)

# ══════════════════════════════════════════════════════════
#  3. الآثار — يجب أن تُثبت وتُرفض
# ══════════════════════════════════════════════════════════
print("\n═══ 3. الآثار ═══")

rc, out = run_src("""
pure fn نظيفة(x: Int) -> Int {
  return x + 1
}
print(نظيفة(5))
""")
check("pure نظيفة تُقبل", rc == 0, out)

rc, out = run_src("""
pure fn مكسورة(x: Int) -> Int {
  print(x)
  return x
}
""")
check("pure مع IO تُرفض", rc != 0 and "pure" in out, out)

rc, out = run_src("""
fn أثرية(x: Int) |IO| {
  print(x)
}
أثرية(9)
""")
check("أثر صريح |IO| يُقبل", rc == 0, out)

rc, out = run_src("""
pure fn مستترة(x: Int) -> Int {
  return مساعدة(x)
}
fn مساعدة(x: Int) |IO| {
  print(x)
  return x
}
""")
check("pure تستدعي أثرية → مرفوض (تحليل متعدي)",
      rc != 0 and "pure" in out, out)

# ══════════════════════════════════════════════════════════
#  4. العهود
# ══════════════════════════════════════════════════════════
print("\n═══ 4. العهود ═══")

rc, out = run_src("""
pure fn قسمة(ا: Int, ب: Int) -> Int
requires ب != 0
ensures نت * ب == ا
{
  return ا / ب
}
print(قسمة(20, 4))
""")
check("عهد صحيح يُقبل (20/4=5)", rc == 0 and "5" in out, out)

rc, out = run_src("""
pure fn سيئة(س: Int) -> Int
ensures نت > س
{
  return س
}
print(سيئة(5))
""")
check("عهد مكسور يُرفض", rc != 0 and "عهد" in out, out)

rc, out = run_src("""
pure fn تطلب(س: Int) -> Int
requires س > 100
{
  return س
}
print(تطلب(5))
""")
check("requires مكسور يُرفض", rc != 0 and "عهد" in out, out)

# ══════════════════════════════════════════════════════════
#  5. التاريخ
# ══════════════════════════════════════════════════════════
print("\n═══ 5. التاريخ ═══")

rc, out = run_src("""
let س = 10.0
let ص = 3.0
let ن = س / ص
print(ن)
""", args=["--history"])
check("تاريخ القيمة يُطبع", rc == 0 and "H(" in out and "SLASH" in out, out)

# ══════════════════════════════════════════════════════════
#  6. التوازي
# ══════════════════════════════════════════════════════════
print("\n═══ 6. التوازي ═══")

rc, out = run_src("""
pure fn ضعف(x: Int) -> Int {
  return x * 2
}
par {
  { print(ضعف(1)) }
  { print(ضعف(2)) }
  { print(ضعف(3)) }
}
""")
check("par ثلاث فروع", rc == 0 and "2" in out and "4" in out and "6" in out, out)

# الحتمية: نفس الملف مرتين = نفس الخرج
# (نتجاهل وقت التنفيذ والسطر الزمني المتغير)
src = """
pure fn ضعف(x: Int) -> Int {
  return x * 2
}
par {
  { print(ضعف(1)) }
  { print(ضعف(2)) }
}
"""

import re
def normalize(out):
    # احتفظ بأسطر المخرجات فقط (قبل "اكتمل")
    lines = out.split("\n")
    result = []
    for ln in lines:
        if "اكتمل" in ln:
            break
        if "MS" in ln or "ms" in ln:
            continue
        result.append(ln)
    return "\n".join(result)

_, out1 = run_src(src)
_, out2 = run_src(src)
norm1, norm2 = normalize(out1), normalize(out2)
check("par حتمي (نتائج متطابقة مرتين)", norm1 == norm2,
      f"عادي: {norm1[-200:]} vs {norm2[-200:]}")

# ══════════════════════════════════════════════════════════
#  7. معالجة الأخطاء
# ══════════════════════════════════════════════════════════
print("\n═══ 7. معالجة الأخطاء ═══")

rc, out = run_src("let x = ")
check("نحو خاطئ → خطأ واضح", rc != 0 and "AzmError" in out or "متوقع" in out, out)

rc, out = run_src("print(غير_موجود)")
check("متغير غير معرّف → خطأ", rc != 0, out)

rc, out = run_src('let x = "نص"\nprint(x + 1)')
check("نوع خاطئ → خطأ", rc != 0, out)

# ══════════════════════════════════════════════════════════
#  الملاحظات
# ══════════════════════════════════════════════════════════
print("\n" + "═" * 50)
print(f"  النتيجة: {PASSED} نجح، {FAILED} فشل")
if FAILED:
    print("  الفاشلة:")
    for f in FAILS:
        print(f"    • {f}")
print("═" * 50)
sys.exit(0 if FAILED == 0 else 1)
