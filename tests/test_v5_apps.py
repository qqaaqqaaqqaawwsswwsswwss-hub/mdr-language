"""اختبارات اللعبة والتطبيق — MDR 5.0

تتحقق أن الأمثلة الواقعية تشتغل على المحرّكين معاً،
وأن مخرجاتهما متطابقة. هذا اختبار تكامل حقيقي لا توتولوجي.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS = 0
FAIL = 0
FAILED = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        FAILED.append(name)
        print(f"  ❌ {name} {detail}")


def run(args, timeout=120):
    return subprocess.run(
        [sys.executable, "mdr.py", *args, "--quiet"],
        capture_output=True, text=True, cwd=ROOT, timeout=timeout)


print("═══ 1: اللعبة على المفسّر ═══")
r = run(["examples/game_guess.mdr"])
check("تشتغل", r.returncode == 0, r.stderr[:200])
check("تطبع العنوان", "تخمين الرقم" in r.stdout)
check("تطبع النتيجة النهائية", "الرقم كان" in r.stdout)
check("تطبع الإحصائيات", "البحث الثنائي" in r.stdout)
check("تؤكد النظرية", "log2(100)" in r.stdout or "النظرية صحيحة" in r.stdout)

print("═══ 2: اللعبة على VM ═══")
rv = run(["examples/game_guess.mdr", "--vm"])
check("تشتغل على VM", rv.returncode == 0, rv.stderr[:200])
check("نفس العنوان", "تخمين الرقم" in rv.stdout)

print("═══ 3: التطبيق على المفسّر ═══")
r2 = run(["examples/app_tasks.mdr"])
check("تشتغل", r2.returncode == 0, r2.stderr[:200])
check("تفتح القاعدة", "فُتحت قاعدة البيانات" in r2.stdout)
check("تنشئ الجدول", "الجدول جاهز" in r2.stdout)
check("تضيف المهام", "أُضيفت 6 مهام" in r2.stdout)
check("تعرض المهام", "كتابة المحلل اللفظي" in r2.stdout)
check("تحسب النسبة", "83 %" in r2.stdout)
check("تحدّث مهمة", "أُنجزت: 1 مهمة" in r2.stdout)
check("تصل 100%", "100 %" in r2.stdout)
check("تحذف", "حُذفت" in r2.stdout)
check("تغلق القاعدة", "أُغلقت قاعدة البيانات" in r2.stdout)

print("═══ 4: التطبيق على VM ═══")
r3 = run(["examples/app_tasks.mdr", "--vm"])
check("تشتغل على VM", r3.returncode == 0, r3.stderr[:200])

print("═══ 5: تطابق المحرّكين ═══")
check("مخرجات التطبيق متطابقة", r2.stdout == r3.stdout,
      f"\nمفسّر: {len(r2.stdout)} حرف\nVM: {len(r3.stdout)} حرف")

print("═══ 6: random يعمل بالمسارين ═══")
probe = os.path.join(ROOT, "_tmp_rand.mdr")
with open(probe, "w", encoding="utf-8") as f:
    f.write("let س = random(1, 10)\n"
            "if س >= 1 && س <= 10 { print(\"داخل المدى\") } else { print(\"خارج\") }\n")
try:
    a = run([probe])
    b = run([probe, "--vm"])
    check("random بالمفسّر", "داخل المدى" in a.stdout, a.stderr[:150])
    check("random بالـVM", "داخل المدى" in b.stdout, b.stderr[:150])
finally:
    os.path.exists(probe) and os.remove(probe)

print("═══ 7: القوائم بالمسارين ═══")
probe2 = os.path.join(ROOT, "_tmp_list.mdr")
with open(probe2, "w", encoding="utf-8") as f:
    f.write('let ق = ["أ", "ب", "ج"]\n'
            'push(ق, "د")\n'
            'print(len(ق))\n'
            'print(ق[1])\n')
try:
    a = run([probe2])
    b = run([probe2, "--vm"])
    check("قوائم بالمفسّر", "4" in a.stdout and "ب" in a.stdout, a.stderr[:150])
    check("قوائم بالـVM", "4" in b.stdout and "ب" in b.stdout, b.stderr[:150])
    check("مخرجات القوائم متطابقة", a.stdout == b.stdout)
finally:
    os.path.exists(probe2) and os.remove(probe2)

print()
print(f"═══ النتيجة: {PASS} نجح، {FAIL} فشل ═══")
if FAILED:
    print("فشلت:", ", ".join(FAILED))
sys.exit(0 if FAIL == 0 else 1)
