"""اختبارات MDR 5.2 — Generics + REPL + Debugger"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mdr_types as T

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


# ══════════════════════════════════════════════════════════════════
#  1. Generics — TVar + Scheme
# ══════════════════════════════════════════════════════════════════


def test_tvar_basics():
    """TVar — متغير نوع معرّف بمعرّف فريد"""
    a = T.TVar(1, "a")
    b = T.TVar(2, "b")
    check("TVar-معرّف", a.name() == "'a1")
    check("TVar-يساوي-نفسه", a == T.TVar(1, "x"))
    check("TVar-يختلف", a != b)
    check("TVar-hash", hash(a) == hash(T.TVar(1, "y")))


def test_scheme_basics():
    """Scheme — التعميم والاستنساخ"""
    a = T.TVar(1, "a")
    body = T.TFunc([a], a)  # ∀a. a -> a
    scheme = T.Scheme([a], body)
    check("Scheme-repr", "∀" in repr(scheme))
    check("Scheme-vars", len(scheme.vars) == 1)

    counter = [0]
    inst1 = scheme.instantiate(counter)
    inst2 = scheme.instantiate(counter)
    check("استنساخ-مختلف-كل-مرة", inst1 is not inst2)
    check("استنساخ-باراميتر-Unknown", isinstance(inst1.params[0], T.TUnknown))


def test_generic_identity():
    """fn هوية(س: Any) -> Any — يجب أن يقبل أي نوع"""
    src = """
fn هوية(س: Any) -> Any {
  return س
}
let أ = هوية(42)
let ب = هوية("نص")
let ج = هوية(1.5)
"""
    errs = T.TypeChecker().check_source(src)
    check("تعريف-هوية-بلا-أخطاء", len(errs) == 0)
    check("استخدام-متعدد-الأنواع", len(errs) == 0)


def test_generic_wrong_args():
    """دالة عامة بأكثر من وسيط → خطأ في العدد"""
    src = """
fn هوية(س: Any) -> Any { return س }
let ن = هوية(1, 2)
"""
    errs = T.TypeChecker().check_source(src)
    ok = any("تتوقع" in e.msg for e in errs)
    check("عدد-وسائط-خاطئ-مكتشف", ok)


def test_regular_fn_still_typed():
    """الدوال العادية (غير Any) لا تصير عامة تلقائياً"""
    src = """
pure fn جمع(ا: Int, ب: Int) -> Int { return ا + ب }
let ن = جمع(1, "نص")
"""
    errs = T.TypeChecker().check_source(src)
    ok = any("توقعت Int" in e.msg or "توقعت" in e.msg for e in errs)
    check("دالة-عادية-لا-تُعمّم", ok)


def test_substitute_deep():
    """_substitute يعمل بالعمق"""
    a = T.TVar(1, "a")
    b = T.TVar(2, "b")
    lst = T.TList(a)
    sub = T._substitute(lst, {1: b})
    check("substitute-داخل-قائمة", isinstance(sub, T.TList) and sub.elem is b)


def test_scheme_arity():
    """دالة عامة ثنائية"""
    src = """
fn قارن(ا: Any, ب: Any) -> Any {
  return ا
}
let ن = قارن(1, 2)
"""
    errs = T.TypeChecker().check_source(src)
    check("دالة-عامة-ثنائية", len(errs) == 0)


# ══════════════════════════════════════════════════════════════════
#  2. REPL
# ══════════════════════════════════════════════════════════════════


def test_repl_exists():
    """ملف mdr_repl.py موجود ويستورد"""
    import importlib.util
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(here, "mdr_repl.py")
    check("ملف-REPL-موجود", os.path.isfile(path))
    spec = importlib.util.spec_from_file_location("mdr_repl_test", path)
    check("استيراد-REPL", spec is not None and spec.loader is not None)


def test_repl_extracts_names():
    """REPL يستخرج الأسماء من التعريفات"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, here)
    import mdr_repl
    r = mdr_repl.Repl()
    check("استخراج-fn", r._extract_name("fn جمع(ا: Int) -> Int { ... }") == "جمع")
    check("استخراج-let", r._extract_name("let س = 5") == "س ✓")
    check("استخراج-pure-fn", r._extract_name("pure fn ضرب(x: Int) -> Int { ... }") == "ضرب")


# ══════════════════════════════════════════════════════════════════
#  3. Debugger
# ══════════════════════════════════════════════════════════════════


def test_debugger_exists():
    """ملف mdr_debug.py موجود"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(here, "mdr_debug.py")
    check("ملف-debugger-موجود", os.path.isfile(path))


def test_debugger_class():
    """Debugger يبني بنجاح"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, here)
    import mdr_debug
    src = "let س = 5\nprint(س)\n"
    dbg = mdr_debug.Debugger(src, "test.mdr", {2})
    check("بناء-Debugger", dbg.breakpoints == {2})
    check("حالة-البداية-bp", dbg.mode == "bp")
    check("سطور-محللة", len(dbg.lines) == 2)


def test_debugger_hooks_install():
    """install_hooks يربط بنجاح"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, here)
    import mdr_debug
    import mdr as m

    original = m.Interp.run_block
    try:
        dbg = mdr_debug.Debugger("let س = 5\n", "t.mdr", set())
        mdr_debug.install_hooks(dbg)
        check("hooks-مثبتة", m.Interp.run_block is not original)
    finally:
        m.Interp.run_block = original


def test_debugger_execution():
    """تنفيذ كامل مع debugger — نتوقف عند breakpoint ثم نكمل"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, here)
    import mdr_debug
    import mdr as m
    import io

    src = "let ا = 10\nlet ب = 20\nlet ج = ا + ب\nprint(ج)\n"
    dbg = mdr_debug.Debugger(src, "t.mdr", {3})

    stops = []
    def fake_interact(line, env):
        stops.append((line, dict(env)))
        dbg.mode = "bp"  # نكمل بعد التوقف

    dbg.interact = fake_interact

    original = m.Interp.run_block
    try:
        mdr_debug.install_hooks(dbg)
        c = m.Compiler(src, verbose=False)
        c.no_types = True
        c.compile_and_run()
    finally:
        m.Interp.run_block = original

    check("توقف-عند-S3", len(stops) >= 1 and stops[0][0] == 3)
    if stops:
        env = stops[0][1]
        check("متغير-ا-موجود", env.get("ا") == 10)
        check("متغير-ب-موجود", env.get("ب") == 20)


# ══════════════════════════════════════════════════════════════════
#  التشغيل
# ══════════════════════════════════════════════════════════════════


print("═══ 1: Generics ═══")
test_tvar_basics()
test_scheme_basics()
test_generic_identity()
test_generic_wrong_args()
test_regular_fn_still_typed()
test_substitute_deep()
test_scheme_arity()

print("═══ 2: REPL ═══")
test_repl_exists()
test_repl_extracts_names()

print("═══ 3: Debugger ═══")
test_debugger_exists()
test_debugger_class()
test_debugger_hooks_install()
test_debugger_execution()

print(f"\n═══ النتيجة: {PASS} نجح، {FAIL} فشل ═══")
if FAIL:
    print("فشل:", FAILED)
    sys.exit(1)
