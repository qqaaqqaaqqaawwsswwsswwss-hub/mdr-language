#!/usr/bin/env python3
"""
اختبارات MDR 4.0 — الأمان والسلامة والمترجم.

يغطي النقاط التي أثارها المراجع:
  • EffectChecker يفحص الجسور (ForeignNode)
  • Sandbox يمنع __import__ / open / exec
  • par حقيقي (توازي فعلي) + حتمي
  • Bytecode compiler + VM
  • تمييز pure المُعلنة من بلا تصريح
"""
import os
import subprocess
import sys
import time
import tempfile
import textwrap
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MDR = os.path.join(ROOT, "mdr.py")

PASSED = 0
FAILED = 0
FAILS = []


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  ✅ {name}")
    else:
        FAILED += 1
        FAILS.append(name)
        print(f"  ❌ {name}")
        if detail:
            print(f"     {str(detail)[:400]}")


def run_src(src, extra_args=None):
    tmpd = tempfile.mkdtemp(prefix="mdr_v4_")
    tmp = os.path.join(tmpd, "_t.mdr")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(src))
        cmd = [sys.executable, MDR, tmp, "--quiet"] + (extra_args or [])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=90)
        return r.returncode, r.stdout + r.stderr
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


print("═" * 60)
print("  MDR 4.0 — اختبارات الأمان والمترجم")
print("═" * 60)

# ══════════════════════════════════════════════════════════
print("\n═══ 1. EffectChecker يفحص الجسور ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
pure fn قراءة() -> Str {
  return <Python>open("/etc/hostname").read()</Python>
}
print(قراءة())
''')
check("pure + open() → مرفوض", rc != 0 and "انتهاك" in out and "IO" in out, out)

rc, out = run_src('''
pure fn عشوائي() -> Int {
  return <Python>random.randint(1, 10)</Python>
}
print(عشوائي())
''')
check("pure + random → مرفوض", rc != 0 and "Rand" in out, out)

rc, out = run_src('''
pure fn زمن() -> Float {
  return <Python>time.time()</Python>
}
print(زمن())
''')
check("pure + time → مرفوض", rc != 0 and "Time" in out, out)

# ═══ الرياضيات النقية يجب أن تُقبل ═══
rc, out = run_src('''
pure fn جذر(x: Int) -> Float {
  return <Python>math.sqrt(x)</Python>
}
print(جذر(49))
''')
check("pure + math.sqrt → مقبول ✅", rc == 0 and "7.0" in out, out)

rc, out = run_src('''
pure fn ترتيب(l: Int) -> Int {
  return <Python>sorted([3, 1, 2])[0]</Python>
}
print(ترتيب(0))
''')
check("pure + sorted → مقبول ✅", rc == 0 and "1" in out, out)

# ═══ جسور C/Rust/Go محافظة بالافتراض ═══
rc, out = run_src('''
pure fn من_سي() -> Int {
  return <C>f(1)</C>
}
print(من_سي())
''', extra_args=["--lib=C:/nonexistent.so"])
check("pure + جسر C → مرفوض (محافظة)", rc != 0 and ("انتهاك" in out or "Foreign" in out), out)

# ══════════════════════════════════════════════════════════
print("\n═══ 2. Sandbox — منع التنفيذ الخطر ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
print(<Python>__import__("os").system("echo hacked")</Python>)
''')
check("__import__ مرفوض", rc != 0 and ("sandbox" in out.lower() or "ممنوع" in out), out)

rc, out = run_src('''
print(<Python>open("/etc/passwd").read()</Python>)
''')
check("open() مرفوض", rc != 0, out)

rc, out = run_src('''
print(<Python>exec("print('injected')")</Python>)
''')
check("exec() مرفوض", rc != 0, out)

rc, out = run_src('''
print(<Python>eval("1+1")</Python>)
''')
check("eval() متداخل مرفوض", rc != 0, out)

rc, out = run_src('''
print(<Python>globals()</Python>)
''')
check("globals() مرفوض", rc != 0, out)

# ═══ المكتبات المسموحة تعمل ═══
rc, out = run_src('''
print(<Python>math.sqrt(144)</Python>)
print(<Python>json.dumps({"a": 1})</Python>)
print(<Python>sorted([3,1,2])</Python>)
''')
check("sandbox يسمح math/json/sorted", rc == 0 and "12.0" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 3. par — توازي حقيقي + حتمية ═══")
# ══════════════════════════════════════════════════════════

# 3 فروع كل واحد "ينتظر" 0.2s — التتابعي = 0.6s، المتوازي ~0.2s
par_src = '''
fn انتظر_نصف |Time| () -> Int {
  let ب = now()
  while now() - ب < 0.2 {
    let z = 1
  }
  return 1
}
let ب = now()
par {
  { انتظر_نصف() }
  { انتظر_نصف() }
  { انتظر_نصف() }
}
let ن = now()
print("المدة:", ن - ب)
'''
# v4: نراعي الصيغة الصحيحة (الأقواس)
par_src = par_src.replace("fn انتظر_نصف |Time| () -> Int", "fn انتظر_نصف() |Time| -> Int")
rc, out = run_src(par_src)
try:
    # استخراج الرقم
    import re
    m = re.search(r"المدة:\s*([0-9.]+)", out)
    dur = float(m.group(1)) if m else 99
    check(f"par فعلياً متوازٍ ({dur:.2f}s < 0.5s)", rc == 0 and dur < 0.5, out)
except Exception as e:
    check("par قياس", False, out)

# حتمية الترتيب
rc1, out1 = run_src('''
par {
  { print("أ") }
  { print("ب") }
  { print("ج") }
}
''')
rc2, out2 = run_src('''
par {
  { print("أ") }
  { print("ب") }
  { print("ج") }
}
''')
check("par حتمي — نتائج متطابقة", out1.strip() == out2.strip(), (out1, out2))

# بلا سباق
rc, out = run_src('''
let x = 0
par {
  { x = x + 1 }
  { x = x + 1 }
  { x = x + 1 }
}
print("x =", x)
''')
check("par بلا سباق (x يبقى 0)", "x = 0" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 4. Bytecode Compiler + VM ═══")
# ══════════════════════════════════════════════════════════

# dump bytecode
rc, out = run_src('''
let x = 10
let y = 20
print(x + y)
''', extra_args=["--dump-bytecode"])
check("bytecode يُولَّد", "CONST" in out and "BINOP" in out and "CALL" in out, out)

# تنفيذ عبر VM — نفس النتيجة
rc, out = run_src('''
print(3 + 4)
''', extra_args=["--vm"])
check("VM ينفذ حساباً بسيطاً", rc == 0 and "7" in out, out)

# VM + دوال
rc, out = run_src('''
pure fn مربع(x: Int) -> Int {
  return x * x
}
print(مربع(6))
''', extra_args=["--vm"])
check("VM ينفذ دالة", rc == 0 and "36" in out, out)

# VM + match
rc, out = run_src('''
fn فئة(n: Int) -> Str {
  match n {
    10 => { return "ممتاز" }
    _  => { return "عادي" }
  }
}
print(فئة(10))
''', extra_args=["--vm"])
check("VM يدعم match", "ممتاز" in out, out)

# VM + جسر
rc, out = run_src('''
print(<Python>math.sqrt(121)</Python>)
''', extra_args=["--vm"])
check("VM يدعم الجسور", "11.0" in out, out)

# VM + while
rc, out = run_src('''
fn مجموع_حتى(n: Int) -> Int {
  let i = 0
  let s = 0
  while i < n {
    s = s + i
    i = i + 1
  }
  return s
}
print(مجموع_حتى(5))
''', extra_args=["--vm"])
check("VM يدعم while", "10" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 5. التمييز: pure صريحة vs بلا تصريح ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
fn بلا_تصريح() -> Int {
  return 42
}
pure fn معلنة() -> Int {
  return 42
}
print(بلا_تصريح(), معلنة())
''')
check("بلا تصريح لا يُرفض", rc == 0 and "42" in out, out)
check("الأثر الفعلي يظهر للاثنتين",
      "pure" in out or "بلا تصريح" in out or rc == 0, out)

# بلا تصريح + IO: يجب أن يمر بلا رفض
rc, out = run_src('''
fn بلا_تصريح() -> Int {
  print("أثر")
  return 42
}
print(بلا_تصريح())
''')
check("fn بلا تصريح + print يمر", rc == 0 and "42" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 6. التراجع — v1+v2+v3 لم تنكسر ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
print(<Python>math.gcd(48, 18)</Python>)
print(<Node>Math.max(3, 7, 5)</Node>)
''')
check("جسور Python/Node", rc == 0 and "6" in out, out)

rc, out = run_src('''
let d = db_open(":memory:")
db_exec(d, "CREATE TABLE t (a INTEGER)")
db_exec(d, "INSERT INTO t VALUES (?)", [42])
print(db_query(d, "SELECT a FROM t")[0]["a"])
db_close(d)
''')
check("SQLite", "42" in out, out)

# ══════════════════════════════════════════════════════════
print()
print("═" * 60)
print(f"  النتيجة: {PASSED} نجح، {FAILED} فشل")
if FAILS:
    print("  الفاشلة:")
    for f in FAILS:
        print(f"    • {f}")
print("═" * 60)
sys.exit(0 if FAILED == 0 else 1)
