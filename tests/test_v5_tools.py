"""اختبارات أدوات التطوير — MDR 5.0"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS = 0
FAIL = 0
FAILED = []


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        FAILED.append(name)
        print(f"  ❌ {name}")


def run(*args, timeout=60):
    return subprocess.run(
        [sys.executable, "mdr_tools.py", *args],
        capture_output=True, text=True, cwd=ROOT, timeout=timeout)


# ملف اختبار
BAD = os.path.join(ROOT, "_tmp_bad.mdr")
with open(BAD, "w", encoding="utf-8") as f:
    f.write('let س = 5\nprint(س + "نص")\n')

GOOD = os.path.join(ROOT, "_tmp_good.mdr")
with open(GOOD, "w", encoding="utf-8") as f:
    f.write('let س = 5\nprint(س + 1)\n')

try:
    print("═══ check ═══")
    r = run("check", GOOD)
    check("ملف سليم → 0", r.returncode == 0)
    check("رسالة نجاح", "صفر أخطاء" in r.stdout)

    r = run("check", BAD)
    check("ملف خطأ → 1", r.returncode == 1)
    check("يذكر السطر", "سطر 2" in r.stdout)
    check("يذكر النوعين", "Int" in r.stdout and "Str" in r.stdout)

    print("═══ json ═══")
    r = run("json", BAD)
    try:
        data = json.loads(r.stdout)
        ok_json = True
    except Exception:
        data, ok_json = [], False
    check("JSON صالح", ok_json)
    check("JSON فيه عنصر", len(data) == 1)
    if data:
        check("حقل line", data[0].get("line") == 2)
        check("حقل severity", data[0].get("severity") == "error")
        check("حقل message", len(data[0].get("message", "")) > 0)
        check("حقل hint", "hint" in data[0])
        check("حقل code", data[0].get("code") == "type-error")

    print("═══ ast ═══")
    r = run("ast", GOOD)
    check("ast ينجح", r.returncode == 0)
    check("ast يذكر Program", "Program" in r.stdout)
    check("ast يذكر Let", "Let" in r.stdout)

    r = run("ast", GOOD, "--json")
    try:
        t = json.loads(r.stdout)
        ok = t.get("type") == "Program"
    except Exception:
        ok = False
    check("ast JSON صالح", ok)

    print("═══ tokens ═══")
    r = run("tokens", GOOD)
    check("tokens ينجح", r.returncode == 0)
    check("tokens يذكر LET", "LET" in r.stdout)
    check("tokens يذكر NUM", "NUM" in r.stdout)

    r = run("tokens", GOOD, "--json")
    try:
        toks = json.loads(r.stdout)
        ok = isinstance(toks, list) and len(toks) > 0 and "type" in toks[0]
    except Exception:
        ok = False
    check("tokens JSON صالح", ok)

    print("═══ types ═══")
    check("Int", "Int" in run("types", "1+2").stdout)
    check("Str", "Str" in run("types", '"a"+"b"').stdout)
    check("Float", "Float" in run("types", "1.5*2").stdout)
    check("Bool", "Bool" in run("types", "1 < 2").stdout)

    print("═══ fmt ═══")
    r = run("fmt", GOOD)
    check("fmt ينجح", r.returncode == 0)
    # الملف ما يجب أن يكسر
    r2 = run("check", GOOD)
    check("fmt لا يكسر الملف", r2.returncode == 0)

    print("═══ CLI ═══")
    r = run()
    check("بلا أوامر → تلميح", "الأدوات" in r.stdout or "check" in r.stdout)
    r = run("check")
    check("check بلا ملف → تلميح", "check" in r.stdout)
    r = run("--help")
    check("--help", r.returncode == 0)

finally:
    for p in (BAD, GOOD):
        if os.path.exists(p):
            os.remove(p)

print()
print(f"═══ النتيجة: {PASS} نجح، {FAIL} فشل ═══")
if FAILED:
    print("فشلت:", ", ".join(FAILED))
sys.exit(0 if FAIL == 0 else 1)
