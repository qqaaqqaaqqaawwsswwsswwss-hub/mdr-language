#!/usr/bin/env python3
"""
اختبارات القدرات الجديدة في MDR v3:
  • include — تضمين ملفات
  • match — مطابقة أنماط
  • SQLite مدمج
"""
import os
import subprocess
import sys
import textwrap
import tempfile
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


def run_src(src, cwd=None):
    tmpd = tempfile.mkdtemp(prefix="mdr_v3_")
    tmp = os.path.join(tmpd, "_test.mdr")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(src))
    cmd = [sys.executable, MDR, tmp, "--quiet"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=cwd or tmpd)
    shutil.rmtree(tmpd, ignore_errors=True)
    return r.returncode, r.stdout + r.stderr


print("═" * 60)
print("  اختبارات MDR v3 — القدرات الجديدة")
print("═" * 60)

# ══════════════════════════════════════════════════════════
print("\n═══ 1. include — تضمين ملفات ═══")
# ══════════════════════════════════════════════════════════

tmpd = tempfile.mkdtemp(prefix="mdr_inc_")
lib = os.path.join(tmpd, "رياضيات.mdr")
with open(lib, "w", encoding="utf-8") as f:
    f.write('''pure fn مربع(x: Int) -> Int {
  return x * x
}''')
main = os.path.join(tmpd, "main.mdr")
with open(main, "w", encoding="utf-8") as f:
    f.write('''include "رياضيات.mdr"
print(مربع(7))''')
r = subprocess.run([sys.executable, MDR, main, "--quiet"], capture_output=True, text=True, encoding="utf-8", timeout=60)
check("include يحمّل دالة ويستدعيها", r.returncode == 0 and "49" in r.stdout, r.stdout + r.stderr)
shutil.rmtree(tmpd, ignore_errors=True)

# include مفقود
rc, out = run_src('''include "لا-يوجد.mdr"
print(1)''')
check("include مفقود يعطي خطأ واضح", rc != 0 and "غير موجود" in out, out)

# include متداخل
tmpd = tempfile.mkdtemp(prefix="mdr_inc2_")
with open(os.path.join(tmpd, "a.mdr"), "w", encoding="utf-8") as f:
    f.write('include "b.mdr"\nfn ا() -> Int { return ب() + 1 }\n')
with open(os.path.join(tmpd, "b.mdr"), "w", encoding="utf-8") as f:
    f.write('fn ب() -> Int { return 41 }\n')
with open(os.path.join(tmpd, "main.mdr"), "w", encoding="utf-8") as f:
    f.write('include "a.mdr"\nprint(ا())\n')
r = subprocess.run([sys.executable, MDR, os.path.join(tmpd, "main.mdr"), "--quiet"],
                   capture_output=True, text=True, encoding="utf-8", timeout=60)
check("include متداخل (a→b) يعمل", r.returncode == 0 and "42" in r.stdout, r.stdout + r.stderr)
shutil.rmtree(tmpd, ignore_errors=True)

# ══════════════════════════════════════════════════════════
print("\n═══ 2. match — مطابقة أنماط ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
fn تقييم(d: Int) -> Str {
  match d {
    10 => { return "ممتاز" }
    5  => { return "وسط" }
    _  => { return "آخر" }
  }
}
print(تقييم(10))
print(تقييم(5))
print(تقييم(7))
''')
check("match: 10 → ممتاز", "ممتاز" in out, out)
check("match: 5 → وسط", "وسط" in out, out)
check("match: 7 → آخر (wildcard)", "آخر" in out, out)

rc, out = run_src('''
fn اسم(x: Str) -> Str {
  match x {
    "علي"   => { return "A" }
    "فاطمة" => { return "B" }
    _       => { return "?" }
  }
}
print(اسم("فاطمة"))
''')
check("match على نص", "B" in out, out)

# match مع تعبيرات حسابية
rc, out = run_src('''
let x = 3 + 2
match x {
  5 => { print("خمسة") }
  _ => { print("غير") }
}
''')
check("match مع تعبير حسابي", "خمسة" in out, out)

# match داخل par — تحقق عدم كسر
rc, out = run_src('''
fn ن(x: Int) -> Str {
  match x {
    1 => { return "واحد" }
    _ => { return "آخر" }
  }
}
par {
  { print(ن(1)) }
  { print(ن(2)) }
}
''')
check("match داخل par", "واحد" in out and "آخر" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 3. SQLite مدمج ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
let d = db_open(":memory:")
db_exec(d, "CREATE TABLE t (a TEXT, b INTEGER)")
db_exec(d, "INSERT INTO t VALUES (?, ?)", ["س", 10])
db_exec(d, "INSERT INTO t VALUES (?, ?)", ["ص", 20])
let r = db_query(d, "SELECT * FROM t ORDER BY b")
print("عدد:", len(r))
print("أول b:", r[0]["b"])
print("ثاني a:", r[1]["a"])
db_close(d)
''')
check("SQLite: إنشاء + إدخال", "عدد: 2" in out, out)
check("SQLite: قراءة صف بالاسم", "أول b: 10" in out, out)
check("SQLite: قراءة صف آخر", "ثاني a: ص" in out, out)

rc, out = run_src('''
let d = db_open(":memory:")
db_exec(d, "CREATE TABLE t (n INTEGER)")
db_exec(d, "INSERT INTO t VALUES (1)")
db_exec(d, "INSERT INTO t VALUES (2)")
db_exec(d, "INSERT INTO t VALUES (3)")
let s = db_query(d, "SELECT SUM(n) as مجموع, COUNT(*) as عدد FROM t")
print(s[0]["مجموع"], s[0]["عدد"])
db_close(d)
''')
check("SQLite: تجميع SUM/COUNT", "6 3" in out, out)

# قاعدة بيانات على القرص
tmpd = tempfile.mkdtemp(prefix="mdr_db_")
dbf = os.path.join(tmpd, "test.db")
rc, out = run_src(f'''
let d = db_open("{dbf}")
db_exec(d, "CREATE TABLE IF NOT EXISTS t (v INTEGER)")
db_exec(d, "INSERT INTO t VALUES (42)")
let r = db_query(d, "SELECT v FROM t")
print(r[0]["v"])
db_close(d)
''')
check("SQLite: ملف على القرص", "42" in out, out)
check("SQLite: الملف أُنشئ فعلاً", os.path.exists(dbf))
shutil.rmtree(tmpd, ignore_errors=True)

# ══════════════════════════════════════════════════════════
print("\n═══ 4. تفاعل القدرات معاً ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
// match + جسر Python معاً
fn فئة(n: Int) -> Str {
  let جذر = <Python>math.floor(n ** 0.5)</Python>
  match جذر {
    7 => { return "كبير" }
    _ => { return "صغير" }
  }
}
print(فئة(49))
''')
check("match + جسر Python", "كبير" in out, out)

# DB + include + pure
tmpd = tempfile.mkdtemp(prefix="mdr_all_")
with open(os.path.join(tmpd, "lib.mdr"), "w", encoding="utf-8") as f:
    f.write('''pure fn ضعف(x: Int) -> Int {
  return x * 2
}''')
with open(os.path.join(tmpd, "main.mdr"), "w", encoding="utf-8") as f:
    f.write('''include "lib.mdr"
let d = db_open(":memory:")
db_exec(d, "CREATE TABLE t (x INTEGER)")
db_exec(d, "INSERT INTO t VALUES (?)", [ضعف(21)])
let r = db_query(d, "SELECT x FROM t")
print(r[0]["x"])
db_close(d)
''')
r = subprocess.run([sys.executable, MDR, os.path.join(tmpd, "main.mdr"), "--quiet"],
                   capture_output=True, text=True, encoding="utf-8", timeout=60)
check("include + DB + pure معاً", r.returncode == 0 and "42" in r.stdout, r.stdout + r.stderr)
shutil.rmtree(tmpd, ignore_errors=True)

# ══════════════════════════════════════════════════════════
print("\n═══ 5. التراجع — v1+v2 لم تنكسر ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
pure fn جمع(a: Int, b: Int) -> Int {
  return a + b
}
print(جمع(3, 4))
''')
check("pure fn لا يزال يعمل", "7" in out, out)

rc, out = run_src('''
print(<Python>math.sqrt(196)</Python>)
''')
check("جسر Python لا يزال يعمل", "14.0" in out, out)

rc, out = run_src('''
pure fn مكسورة(x: Int) -> Int {
  print(x)
  return x
}
print(مكسورة(1))
''')
check("كشف انتهاك pure لا يزال يعمل", rc != 0 and "انتهاك" in out, out)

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
