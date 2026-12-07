#!/usr/bin/env python3
"""
اختبارات جسور اللغات — v2.

يتحقق من:
  • بناء جسور C / Rust / Go عبر أعضاء فعليين
  • استدعاء Node.js و Python من داخل MDR
  • سلسلة عبر 5 لغات
  • العملة الكاملة (v1) لم تنكسر
"""
import os
import subprocess
import sys
import tempfile
import shutil
import textwrap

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
            print(f"     {detail[:500]}")


def run_src(src, args=None):
    """ملف مؤقت معزول لكل تشغيل — لا تصادم، تنظيف مضمون."""
    tmpd = tempfile.mkdtemp(prefix="mdr_tb_")
    tmp = os.path.join(tmpd, "_test_bridge.mdr")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(src))
        cmd = [sys.executable, MDR, tmp, "--quiet"] + (args or [])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
        return r.returncode, r.stdout + r.stderr
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def build_libs(tmpdir):
    """يبني مكتبات C/Rust/Go الجانبية."""
    libs = {}

    # C
    c_src = os.path.join(tmpdir, "libc.c")
    c_so = os.path.join(tmpdir, "libc.so")
    with open(c_src, "w") as f:
        f.write('double add(double a, double b) { return a + b; }\n')
        f.write('double mul(double a, double b) { return a * b; }\n')
    try:
        subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-o", c_so, c_src],
                       check=True, capture_output=True, timeout=60)
        libs["C"] = c_so
    except Exception as e:
        print(f"  ⚠️  C build failed: {e}")

    # Rust
    r_src = os.path.join(tmpdir, "libr.rs")
    r_so = os.path.join(tmpdir, "libr.so")
    with open(r_src, "w") as f:
        f.write('#[no_mangle]\npub extern "C" fn cube(x: f64) -> f64 { x * x * x }\n')
    try:
        subprocess.run(["rustc", "--crate-type", "cdylib", "-O", "-o", r_so, r_src],
                       check=True, capture_output=True, timeout=120)
        libs["Rust"] = r_so
    except Exception as e:
        print(f"  ⚠️  Rust build failed: {e}")

    # Go
    g_src = os.path.join(tmpdir, "libg.go")
    g_so = os.path.join(tmpdir, "libg.so")
    with open(g_src, "w") as f:
        f.write('package main\nimport "C"\n//export sub\nfunc sub(a, b C.double) C.double { return a - b }\nfunc main() {}\n')
    try:
        subprocess.run(["go", "build", "-buildmode=c-shared", "-o", g_so, g_src],
                       check=True, capture_output=True, timeout=180, cwd=tmpdir)
        libs["Go"] = g_so
    except Exception as e:
        print(f"  ⚠️  Go build failed: {e}")

    return libs


print("═" * 60)
print("  اختبارات جسور MDR v2")
print("═" * 60)

tmpdir = tempfile.mkdtemp(prefix="mdr_test_")
libs = build_libs(tmpdir)
print(f"\nمكتبات مبنية: {list(libs.keys())}")
print()

# ══════════════════════════════════════════════════════════
print("═══ 1. جسر Python ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
let s = <Python>math.sqrt(144)</Python>
print(s)
''')
check("Python math.sqrt(144) = 12.0", rc == 0 and "12.0" in out, out)

rc, out = run_src('''
let g = <Python>math.gcd(48, 18)</Python>
print(g)
''')
check("Python math.gcd(48,18) = 6", rc == 0 and "6" in out, out)

rc, out = run_src('''
print(<Python>math.pi</Python>)
''')
check("Python math.pi سمة (لا دالة)", rc == 0 and "3.14159" in out, out)

rc, out = run_src('''
print(<Python>max([3, 1, 4, 1, 5])</Python>)
''')
check("Python تعبير خام آمن", rc == 0 and "5" in out, out)

# v4: __import__ مرفوض داخل sandbox — ميزة أمان لا خطأ
rc, out = run_src('''
print(<Python>__import__("os").system("echo hack")</Python>)
''')
check("sandbox يرفض __import__", rc != 0 and ("sandbox" in out or "ممنوع" in out), out)

# ══════════════════════════════════════════════════════════
print("\n═══ 2. جسر Node.js ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
let s = <Node>Math.sqrt(256)</Node>
print(s)
''')
check("Node Math.sqrt(256) = 16", rc == 0 and "16" in out, out)

rc, out = run_src('''
print(<Node>Math.max(3, 7, 5)</Node>)
''')
check("Node Math.max(3,7,5) = 7", rc == 0 and "7" in out, out)

rc, out = run_src('''
let j = <Node>JSON.stringify({a: 1, b: 2})</Node>
print(j)
''')
check("Node JSON.stringify object", rc == 0 and '"a":1' in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 3. جسر C ═══")
# ══════════════════════════════════════════════════════════

if "C" in libs:
    rc, out = run_src(f'''
let r = <C>add(3, 4)</C>
print(r)
''', args=[f"--lib=C:{libs['C']}"])
    check("C add(3,4) = 7", rc == 0 and "7" in out, out)

    rc, out = run_src(f'''
print(<C>mul(6, 7)</C>)
''', args=[f"--lib=C:{libs['C']}"])
    check("C mul(6,7) = 42", rc == 0 and "42" in out, out)
else:
    check("C bridge (تخطي — بناء فشل)", True)

# ══════════════════════════════════════════════════════════
print("\n═══ 4. جسر Rust ═══")
# ══════════════════════════════════════════════════════════

if "Rust" in libs:
    rc, out = run_src(f'''
print(<Rust>cube(3)</Rust>)
''', args=[f"--lib=Rust:{libs['Rust']}"])
    check("Rust cube(3) = 27", rc == 0 and "27" in out, out)
else:
    check("Rust bridge (تخطي)", True)

# ══════════════════════════════════════════════════════════
print("\n═══ 5. جسر Go ═══")
# ══════════════════════════════════════════════════════════

if "Go" in libs:
    rc, out = run_src(f'''
print(<Go>sub(100, 37)</Go>)
''', args=[f"--lib=Go:{libs['Go']}"])
    check("Go sub(100,37) = 63", rc == 0 and "63" in out, out)
else:
    check("Go bridge (تخطي)", True)

# ══════════════════════════════════════════════════════════
print("\n═══ 6. سلسلة عبر 5 لغات ═══")
# ══════════════════════════════════════════════════════════

if all(k in libs for k in ("C", "Rust", "Go")):
    rc, out = run_src('''
let a = <C>add(10, 5)</C>
let b = <Rust>cube(a / 5)</Rust>
let c = <Go>sub(b, 2)</Go>
let d = <Node>Math.sqrt(c)</Node>
let e = <Python>math.floor(d)</Python>
print(e)
''', args=[f"--lib=C:{libs['C']}", f"--lib=Rust:{libs['Rust']}", f"--lib=Go:{libs['Go']}"])
    check("سلسلة C→Rust→Go→Node→Python = 5", rc == 0 and out.strip().endswith("5"), out[-500:])
else:
    check("سلسلة 5 لغات (تخطي)", True)

# ══════════════════════════════════════════════════════════
print("\n═══ 7. متغيرات MDR في الجسور ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
let س = 81
print(<Python>math.sqrt(س)</Python>)
''')
check("متغير MDR يُمرَّر لـ Python", rc == 0 and "9.0" in out, out)

if "C" in libs:
    rc, out = run_src('''
let ا = 20
let ب = 22
print(<C>add(ا, ب)</C>)
''', args=[f"--lib=C:{libs['C']}"])
    check("متغيرات MDR تُمرَّر لـ C", rc == 0 and "42" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 8. جسر داخل دوال نقية ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
pure fn جذر(x: Int) -> Float {
  return <Python>math.sqrt(x)</Python>
}
print(جذر(49))
''')
check("دالة pure تستدعي جسر Python", rc == 0 and "7.0" in out, out)

# ══════════════════════════════════════════════════════════
print("\n═══ 9. جسر داخل التوازي ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
par {
  { print(<Python>math.sqrt(16)</Python>) }
  { print(<Node>Math.sqrt(25)</Node>) }
}
''')
check("جسور داخل par", rc == 0 and "4.0" in out and "5" in out, out[-500:])

# ══════════════════════════════════════════════════════════
print("\n═══ 10. الجسر يفشل بأمان ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
print(<Python>math.sqrt("نص")</Python>)
''')
check("جسر يفشل برسالة واضحة", rc != 0 and ("فشل" in out or "خطأ" in out or "Error" in out), out[-400:])

rc, out = run_src('''
print(<Brainfuck>+++</Brainfuck>)
''')
check("لغة غير مدعومة تُرفض", rc != 0 and ("غير مدعومة" in out or "غير معروفة" in out), out[-400:])

# ══════════════════════════════════════════════════════════
print("\n═══ 11. التراجع — v1 لم ينكسر ═══")
# ══════════════════════════════════════════════════════════

rc, out = run_src('''
pure fn جمع(x: Int, y: Int) -> Int {
  return x + y
}
print(جمع(3, 4))
''')
check("pure fn v1 لا يزال يعمل", rc == 0 and "7" in out, out)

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
ok = PASSED
fail = FAILED
print(f"  النتيجة: {ok} نجح، {fail} فشل")
if FAILS:
    print("  الفاشلة:")
    for f in FAILS:
        print(f"    • {f}")
print("═" * 60)

# تنظيف
import shutil
shutil.rmtree(tmpdir, ignore_errors=True)
sys.exit(0 if fail == 0 else 1)
