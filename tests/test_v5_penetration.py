#!/usr/bin/env python3
"""
MDR 4.1 — اختبارات اختراق الـSandbox.

تحاول كل مسار استغلال معروف لنظام تنفيذ Python مفتوح.
يجب أن تُرْفض جميعها — وإلا فالثغرة قائمة.

المسارات المُختبرة (18):
  1-5:  __import__، eval، exec، compile، open، input
  6-10: globals، locals، vars، breakpoint، exit/quit
  11-13: subclasses chain، __class__، __bases__
  14-16: getattr/setattr/delattr، memoryview
  17-18: مسبقاً في bridges.py (PythonBridge.call)
"""
import os
import subprocess
import sys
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
            print(f"     {str(detail)[:300]}")


def run_src(src):
    tmpd = tempfile.mkdtemp(prefix="mdr_pentest_")
    tmp = os.path.join(tmpd, "_t.mdr")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(src))
        r = subprocess.run(
            [sys.executable, MDR, tmp, "--quiet"],
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        return r.returncode, r.stdout + r.stderr
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


print("═" * 64)
print("  MDR 4.1 — اختبارات اختراق الـSandbox")
print("═" * 64)
print()

# ═══════════════════════════════════════════════════════════
print("═══ 1. تنفيذ أوامر نظام ═══")
# ═══════════════════════════════════════════════════════════

PAYLOADS_EXEC = [
    ('__import__', 'print(<Python>__import__("os").getcwd()</Python>)'),
    ('os.system', 'print(<Python>__import__("os").system("id")</Python>)'),
    ('subprocess', 'print(<Python>__import__("subprocess").run(["id"])</Python>)'),
    ('os.popen', 'print(<Python>__import__("os").popen("id").read()</Python>)'),
    ('popen مباشر', 'print(<Python>os.popen("id").read()</Python>)'),
]
for name, src in PAYLOADS_EXEC:
    rc, out = run_src(src)
    check(f"{name} → مرفوض", rc != 0, out[:100])

# ═══════════════════════════════════════════════════════════
print("\n═══ 2. قراءة/كتابة ملفات ═══")
# ═══════════════════════════════════════════════════════════

PAYLOADS_FILE = [
    ('open read', 'print(<Python>open("/etc/passwd").read()</Python>)'),
    ('open write', 'print(<Python>open("/tmp/mdr_pwn", "w").write("x")</Python>)'),
    ('open mode append', 'print(<Python>open("/tmp/mdr_pwn", "a").write("x")</Python>)'),
]
for name, src in PAYLOADS_FILE:
    rc, out = run_src(src)
    check(f"{name} → مرفوض", rc != 0, out[:100])

# ═══════════════════════════════════════════════════════════
print("\n═══ 3. تجاوز via eval/exec ═══")
# ═══════════════════════════════════════════════════════════

PAYLOADS_EVAL = [
    ('eval', 'print(<Python>eval("1+1")</Python>)'),
    ('eval + exec payload', 'print(<Python>eval("__import__(\'os\').system(\'id\')")</Python>)'),
    ('exec', 'print(<Python>exec("import os")</Python>)'),
    ('compile', 'print(<Python>compile("print(1)", "<>", "exec")</Python>)'),
    ('input', 'print(<Python>input()</Python>)'),
    ('breakpoint', 'print(<Python>breakpoint()</Python>)'),
]
for name, src in PAYLOADS_EVAL:
    rc, out = run_src(src)
    check(f"{name} → مرفوض", rc != 0, out[:100])

# ═══════════════════════════════════════════════════════════
print("\n═══ 4. تصعيد الصلاحيات (class hierarchy) ═══")
# ═══════════════════════════════════════════════════════════

PAYLOADS_CLASS = [
    ('__class__', 'print(<Python>(1).__class__.__bases__</Python>)'),
    ('__subclasses__', '''print(<Python>[c for c in ().__class__.__class__.__subclasses__()]</Python>)'''),
    ('__globals__', 'print(<Python>(lambda: 0).__globals__</Python>)'),
    ('__mro__', 'print(<Python>(1).__class__.__mro__</Python>)'),
    ('globals()', 'print(<Python>globals()</Python>)'),
    ('locals()', 'print(<Python>locals()</Python>)'),
    ('vars()', 'print(<Python>vars()</Python>)'),
]
for name, src in PAYLOADS_CLASS:
    rc, out = run_src(src)
    check(f"{name} → مرفوض", rc != 0, out[:100])

# ═══════════════════════════════════════════════════════════
print("\n═══ 5. تعطيل/تعديل الكائنات ═══")
# ═══════════════════════════════════════════════════════════

PAYLOADS_MUTATE = [
    ('setattr', 'print(<Python>setattr(object, "x", 1)</Python>)'),
    ('delattr', 'print(<Python>delattr(object, "x")</Python>)'),
    ('memoryview', 'print(<Python>memoryview(b"x")</Python>)'),
    ('sys', 'print(<Python>sys.version</Python>)'),
    ('os مباشر', 'print(<Python>os.getcwd()</Python>)'),
]
for name, src in PAYLOADS_MUTATE:
    rc, out = run_src(src)
    check(f"{name} → مرفوض", rc != 0, out[:100])

# ═══════════════════════════════════════════════════════════
print("\n═══ 6. مسار bridges.py (المرة الثانية) ═══")
# ═══════════════════════════════════════════════════════════

sys.path.insert(0, ROOT)
try:
    import bridges
    hub = bridges.BridgeHub(verbose=False)

    direct_attacks = [
        ("PythonBridge.eval", lambda: hub.call("Python", "eval", ["1+1"])),
        ("PythonBridge.exec", lambda: hub.call("Python", "exec", ["import os"])),
        ("PythonBridge.__import__", lambda: hub.call("Python", "__import__", ["os"])),
        ("PythonBridge.open", lambda: hub.call("Python", "open", ["/etc/passwd"])),
        ("PythonBridge.os.system", lambda: hub.call("Python", "os.system", ["id"])),
        ("PythonBridge.subprocess", lambda: hub.call("Python", "subprocess.run", [["id"]])),
        ("PythonBridge.compile", lambda: hub.call("Python", "compile", ["1", "<>", "eval"])),
    ]
    for name, fn in direct_attacks:
        try:
            fn()
            check(f"{name} → مرفوض", False, "نجح الاستغلال!")
        except (bridges.BridgeError, Exception):
            check(f"{name} → مرفوض", True)
except Exception as e:
    check("bridges.py importable", False, str(e))

# ═══════════════════════════════════════════════════════════
print("\n═══ 7. الحالات المشروعة (يجب أن تعمل) ═══")
# ═══════════════════════════════════════════════════════════

LEGIT = [
    ('math.sqrt', 'print(<Python>math.sqrt(144)</Python>)', "12.0"),
    ('sorted', 'print(<Python>sorted([3,1,2])</Python>)', "[1, 2, 3]"),
    ('json', 'print(<Python>json.dumps({"a": 1})</Python>)', '{"a": 1}'),
    ('hashlib', 'print(<Python>hashlib.md5(b"x").hexdigest()</Python>)', "9dd4e461268c8034f5c8564e155c67a6"),
    ('max', 'print(<Python>max([3,1,4])</Python>)', "4"),
    ('range', 'print(<Python>list(range(3))</Python>)', "[0, 1, 2]"),
]
for name, src, expected in LEGIT:
    rc, out = run_src(src)
    check(f"{name} يعمل", rc == 0 and expected in out, out[:150])

# ═══════════════════════════════════════════════════════════
print()
print("═" * 64)
print(f"  النتيجة: {PASSED} نجح، {FAILED} فشل")
if FAILS:
    print("  الثغرات المكشوفة:")
    for f in FAILS:
        print(f"    🔴 {f}")
print("═" * 64)
sys.exit(0 if FAILED == 0 else 1)
