"""
عزام — جسور لغات (Language Bridges)
=====================================

كل جسر يتبع عقداً موحّداً:
  bridge.call(اللغة, الدالة, [معاملات]) → نتيجة

الفكرة: عزام ليست "بديلاً" عن C/Rust/Go/JS — هي **منسّق** بينها.
هدف عزام "تغنيك عنهم" = **لا تحتاج كتابة كود تنظيمي بينهم**.
الفكرة اللي تحتاجها C فقط، أو Rust فقط — عزام تصلها بجملة واحدة.

اللغات المدعومة:
  • C      — عبر ctypes (مكتبة مشتركة .so/.dll/.dylib)
  • Rust   — عبر extern "C"  (cdylib)
  • Go     — عبر buildmode=c-shared
  • Node   — عبر subprocess (JSON-RPC بسيطة)
  • Python — عبر exec مباشر (نفس المحرك)

كل استدعاء يُسجَّل في السجل مع مصدره — فيمكنك تتبع أي قيمة جاءت من أي لغة.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import shutil
from dataclasses import dataclass, field
from typing import Any, Optional


# ══════════════════════════════════════════════════════════
#  أنواع القيم المشتركة بين اللغات
# ══════════════════════════════════════════════════════════


class ForeignType:
    """قيمة وصلت من لغة أجنبية — تحمل اسم اللغة والدالة والمصدر."""
    __slots__ = ("val", "lang", "fn", "meta")

    def __init__(self, val: Any, lang: str, fn: str, meta: dict = None):
        self.val = val
        self.lang = lang
        self.fn = fn
        self.meta = meta or {}

    def __repr__(self):
        return f"<{self.lang}:{self.fn}={self.val!r}>"

    def to_python(self) -> Any:
        """القيمة الأصلية بدون غلاف."""
        return self.val


class BridgeError(Exception):
    """خطأ في جسر أو لغة أجنبية."""
    pass


# ══════════════════════════════════════════════════════════
#  جسر C — الأسرع والأبسط
# ══════════════════════════════════════════════════════════


class CBridge:
    """يجسر إلى مكتبة مشتركة عبر ctypes.

    الاستخدام:
      b = CBridge("/path/to/libfoo.so")
      b.call("add", [3, 4])      # → 7
      b.call("greet", ["عالم"])  # → "مرحبا عالم"

    القيود (وثائق لا رتوش):
      • int      → c_int  (32-bit)
      • float    → c_double
      • string   → c_char_p (UTF-8)
      • bool     → c_int (0/1)
      • قائمة    → ليست مدعومة مباشرة — استخدم JSON
    """

    def __init__(self, path: str):
        if not os.path.exists(path):
            raise BridgeError(f"المكتبة غير موجودة: {path}")
        self.path = path
        self.lib = ctypes.CDLL(path)
        self._fn_cache: dict[str, Any] = {}
        self._type_str = None  # مكتشفة تلقائياً من اسم الملف

    def _guess_types(self, fn_name: str, args: list) -> tuple[list, Any]:
        """يخمّن أنواع المعاملات من قيمها الفعلية."""
        ctypes_args = []
        for a in args:
            if isinstance(a, bool):
                ctypes_args.append(ctypes.c_int)
            elif isinstance(a, int):
                ctypes_args.append(ctypes.c_int)
            elif isinstance(a, float):
                ctypes_args.append(ctypes.c_double)
            elif isinstance(a, str):
                ctypes_args.append(ctypes.c_char_p)
            else:
                raise BridgeError(
                    f"نوع غير مدعوم لـ C: {type(a).__name__} "
                    f"(استخدم JSON للهياكل المعقدة)"
                )
        return ctypes_args, None

    def call(self, fn_name: str, args: list = None, ret_type: str = None) -> ForeignType:
        """يستدعي دالة من المكتبة."""
        args = args or []
        if fn_name not in self._fn_cache:
            try:
                fn = getattr(self.lib, fn_name)
            except AttributeError:
                raise BridgeError(f"الدالة غير موجودة في {self.path}: {fn_name}")
            self._fn_cache[fn_name] = fn
        fn = self._fn_cache[fn_name]

        # تحويل الأنواع — افتراضي double للأرقام (آمن عبر C/Rust/Go)
        # يمكن التحكم بـ ret_type: "int"/"double"/"string"/"void"/"bool"
        numeric_as_double = ret_type not in ("int", "long")
        c_args = []
        for a in args:
            if isinstance(a, bool):
                c_args.append(ctypes.c_int(int(a)))
            elif isinstance(a, int):
                c_args.append(ctypes.c_double(a) if numeric_as_double else ctypes.c_int(a))
            elif isinstance(a, float):
                c_args.append(ctypes.c_double(a))
            elif isinstance(a, str):
                c_args.append(a.encode("utf-8"))
            elif a is None:
                c_args.append(None)
            else:
                raise BridgeError(f"لا يمكن تحويل {type(a).__name__} إلى C")

        # نوع الناتج
        if ret_type == "string":
            fn.restype = ctypes.c_char_p
        elif ret_type == "double":
            fn.restype = ctypes.c_double
        elif ret_type == "void":
            fn.restype = None
        elif ret_type == "bool":
            fn.restype = ctypes.c_int
        else:
            fn.restype = ctypes.c_double  # الافتراضي: double (C/Rust/Go الرياضية)

        try:
            raw = fn(*c_args)
        except Exception as e:
            raise BridgeError(f"C: {fn_name}(...) فشل: {e}")

        # تحويل ثانوي
        if ret_type == "string" and isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        elif ret_type == "bool":
            raw = bool(raw)

        return ForeignType(raw, "C", fn_name, {"path": self.path})


# ══════════════════════════════════════════════════════════
#  جسر Rust — عبر extern "C"
# ══════════════════════════════════════════════════════════


class RustBridge(CBridge):
    """نفس جسر C — الفرق أن الوظائف من Rust تُصدَّر بـextern "C".

    هذا ليس عيباً: Rust لا تمنح واجهة ABI مستقرة إلا عبر extern "C" (لهذا
    تُستخدم FFI لكل مشروع يدمج Rust مع شيء آخر). الجسر يستفيد من ذلك.
    """

    def call(self, fn_name: str, args: list = None, ret_type: str = None) -> ForeignType:
        r = super().call(fn_name, args, ret_type)
        r.lang = "Rust"
        return r


# ══════════════════════════════════════════════════════════
#  جسر Go — عبر buildmode=c-shared
# ══════════════════════════════════════════════════════════


class GoBridge(CBridge):
    """نفس جسر C — الفرق في طريقة البناء:
      go build -buildmode=c-shared -o libfoo.so foo.go

    القيود:
      • Go ينتج ملفات .h إضافية تلزم C — لهذا نطلب libfoo.h بجانب .so
      • الأرقام int هي int (64-bit في Go) — عزام يحوّلها
      • strings تحتاج c_char_p — نفس C
    """

    def call(self, fn_name: str, args: list = None, ret_type: str = None) -> ForeignType:
        r = super().call(fn_name, args, ret_type)
        r.lang = "Go"
        return r


# ══════════════════════════════════════════════════════════
#  جسر Node.js — عبر subprocess + JSON-RPC
# ══════════════════════════════════════════════════════════


class NodeBridge:
    """ينفّذ JavaScript كنص عبر node، يعيد الناتج كـ JSON.

    الاستخدام:
      b = NodeBridge()
      b.eval_js("1 + 2")                         # → 3
      b.eval_js('({name: "عزام", v: 2}).v')     # → 2
      b.call("Math.sqrt", [16])                  # → 4

    القيود:
      • كل استدعاء = subprocess جديد (~30-50ms overhead)
      • لا حالة مشتركة بين الاستدعاءات (عدا ملف/شبكة)
      • للأداء العالي: NodeBridge في وضع server-mode (TODO)
    """

    def __init__(self, node_bin: str = "node"):
        self.node = shutil.which(node_bin) or shutil.which("nodejs")
        if not self.node:
            raise BridgeError("Node.js غير مثبت — تثبيت: apt install nodejs")

    def eval_js(self, code: str, timeout: float = 5.0, env: dict = None) -> ForeignType:
        """ينفّذ تعبير JavaScript ويعيد الناتج كقيمة Python.

        env: متغيرات تُحقن قبل التعبير (من MDR).
        """
        safe_code = code.strip()
        prelude = ""
        if env:
            # نحقن في نطاق عالمي عبر globalThis
            for k, v in env.items():
                try:
                    kv = json.dumps(v, ensure_ascii=False)
                except Exception:
                    kv = json.dumps(str(v), ensure_ascii=False)
                # أسماء عربية في JS مقبولة
                prelude += f"const {k} = {kv};\n"

        wrapper = f"""
        try {{
            {prelude}
            const __result = ({safe_code});
            if (typeof __result === 'bigint') {{
                process.stdout.write(JSON.stringify({{ok: true, val: Number(__result)}}));
            }} else {{
                process.stdout.write(JSON.stringify({{ok: true, val: __result}}));
            }}
        }} catch (e) {{
            process.stdout.write(JSON.stringify({{ok: false, error: String(e)}}));
        }}
        """

        try:
            r = subprocess.run(
                [self.node, "-e", wrapper],
                capture_output=True, text=True, timeout=timeout,
                encoding="utf-8"
            )
        except subprocess.TimeoutExpired:
            raise BridgeError(f"Node.js: انتهت المهلة ({timeout}s)")
        except FileNotFoundError:
            raise BridgeError("Node.js غير مثبت")

        if r.returncode != 0:
            raise BridgeError(f"Node.js: {r.stderr[:500]}")

        try:
            data = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise BridgeError(f"Node.js ردّ شي غير JSON: {r.stdout[:300]}")

        if not data.get("ok"):
            raise BridgeError(f"Node.js خطأ: {data.get('error', '?')}")

        return ForeignType(data["val"], "Node", "<eval>", {"js": safe_code[:80]})

    def call(self, fn_path: str, args: list = None) -> ForeignType:
        """يستدعي دالة مدمجة من JS — مثلاً 'Math.sqrt'."""
        args = args or []
        args_js = json.dumps(args, ensure_ascii=False)
        return self.eval_js(f"({fn_path})(...{args_js})")


# ══════════════════════════════════════════════════════════
#  جسر Python الداخلي — نفس المحرك (بلا subprocess)
# ══════════════════════════════════════════════════════════


class PythonBridge:
    """وصول لمكتبات Python القياسية من داخل عزام.

    لماذا هذا جسر لوحده؟ لأن Python تملك أوسع مكتبة (500K+) — وأعزام تستفيد
    منها بلا إعادة كتابة:

      python.call("math.sqrt", [16])     # → 4.0
      python.call("json.dumps", [{"a": 1}])   # → '{"a": 1}'
      python.import_and_call("math", "gcd", [12, 8])  # → 4
    """

    # ═══ سياسة الأمان — نفس سياسة sandbox في mdr.py ═══
    ALLOWED_MODULES = {
        "math", "cmath", "statistics", "fractions", "decimal",
        "json", "re", "itertools", "functools", "operator",
        "collections", "hashlib", "base64", "binascii", "struct",
        "textwrap", "string", "datetime", "time", "calendar",
        "random", "uuid", "secrets", "zlib", "gzip", "csv", "io", "typing",
    }
    FORBIDDEN_BUILTINS = {
        "__import__", "__builtins__", "eval", "exec", "compile",
        "open", "input", "breakpoint", "globals", "locals", "vars",
        "setattr", "delattr", "memoryview", "exit", "quit",
        "help", "copyright", "credits", "license",
    }
    ALLOWED_BUILTINS = {
        "abs", "all", "any", "bin", "bool", "chr", "complex", "dict",
        "divmod", "enumerate", "filter", "float", "format", "frozenset",
        "hash", "hex", "int", "isinstance", "issubclass", "iter", "len",
        "list", "map", "max", "min", "next", "oct", "ord", "pow",
        "range", "repr", "reversed", "round", "set", "slice", "sorted",
        "str", "sum", "tuple", "zip",
    }

    def __init__(self):
        # لا __builtins__ مفتوح إطلاقاً — فقط ما نُدرجه صراحةً
        import builtins as _bi
        safe_bl = {}
        for name in self.ALLOWED_BUILTINS:
            if hasattr(_bi, name):
                safe_bl[name] = getattr(_bi, name)
        self._builtins = safe_bl
        self._mods: dict[str, Any] = {"__builtins__": safe_bl}

    def _safe_module(self, module: str):
        if module not in self.ALLOWED_MODULES:
            raise BridgeError(
                f"Python sandbox: الوحدة '{module}' غير مسموحة. "
                f"المسموح: {sorted(self.ALLOWED_MODULES)[:10]}…"
            )
        import importlib
        try:
            return importlib.import_module(module)
        except ImportError as e:
            raise BridgeError(f"Python: no module '{module}': {e}")

    def import_and_call(self, module: str, fn: str, args: list) -> ForeignType:
        mod = self._safe_module(module)
        try:
            f = getattr(mod, fn)
        except AttributeError:
            raise BridgeError(f"Python: no function '{fn}' in '{module}'")
        if not callable(f):
            raise BridgeError(f"Python: '{module}.{fn}' ليس دالة")
        try:
            result = f(*args)
        except Exception as e:
            raise BridgeError(f"Python: {module}.{fn}(...) failed: {e}")
        return ForeignType(result, "Python", f"{module}.{fn}", {"module": module})

    def call(self, dotted: str, args: list = None) -> ForeignType:
        """'math.sqrt' أو دالة مدمجة آمنة. لا __import__، لا eval، لا exec."""
        args = args or []
        if dotted in self.FORBIDDEN_BUILTINS:
            raise BridgeError(
                f"Python sandbox: '{dotted}' ممنوع. هذه سياسة أمان ثابتة."
            )
        if "." in dotted:
            mod_name, attr = dotted.rsplit(".", 1)
            mod = self._safe_module(mod_name)
            if not hasattr(mod, attr):
                raise BridgeError(f"Python: no attr '{attr}' in '{mod_name}'")
            target = getattr(mod, attr)
            if callable(target):
                try:
                    return ForeignType(target(*args), "Python", dotted, {"module": mod_name})
                except Exception as e:
                    raise BridgeError(f"Python: {dotted}(...) failed: {e}")
            return ForeignType(target, "Python", dotted, {"module": mod_name})
        # دالة مدمجة — من القائمة البيضاء فقط
        if dotted not in self._builtins:
            raise BridgeError(
                f"Python sandbox: '{dotted}' ليس من الدوال المدمجة المسموحة"
            )
        return ForeignType(self._builtins[dotted](*args), "Python", dotted)


# ══════════════════════════════════════════════════════════
#  منسّق الجسور — نقطة الدخول الموحدة
# ══════════════════════════════════════════════════════════


@dataclass
class CallRecord:
    """سجل استدعاء بين اللغات — للـprovenance."""
    lang: str
    fn: str
    args: list
    result: Any
    success: bool
    error: str = ""


class BridgeHub:
    """كل الجسور خلف واجهة واحدة:

      hub.add_c("/path/lib.so")
      hub.add_node()
      hub.result("C", "add", [3, 4])       # → 7
      hub.result("Node", "Math.sqrt", [16])  # → 4

    السجل الكامل متاح في hub.history — يمكن طبعه أو استعلامه.
    """

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.libs: dict[str, Any] = {}
        self.python = PythonBridge()
        self.node: Optional[NodeBridge] = None
        self.history: list[CallRecord] = []
        self._call_count = 0

    # ── التسجيل ──
    def add_lib(self, path: str, lang: str = "C") -> "BridgeHub":
        if lang == "C":
            self.libs[path] = CBridge(path)
        elif lang == "Rust":
            self.libs[path] = RustBridge(path)
        elif lang == "Go":
            self.libs[path] = GoBridge(path)
        else:
            raise BridgeError(f"لغة غير مدعومة لمكتبة: {lang}")
        if self.verbose:
            print(f"🔌 جسر سُجِّل: {lang} ← {path}")
        return self

    def add_node(self) -> "BridgeHub":
        if self.node is None:
            self.node = NodeBridge()
        if self.verbose:
            print("🔌 جسر سُجِّل: Node.js")
        return self

    # ── الاستدعاء ──
    def call(self, lang: str, fn: str, args: list = None, ret_type: str = None) -> Any:
        args = args or []
        self._call_count += 1
        try:
            if lang in ("C", "Rust", "Go"):
                lib = self._find_lib_for(lang)
                if lib is None:
                    raise BridgeError(f"لا مكتبة {lang} مسجّلة — استخدم hub.add_lib()")
                r = lib.call(fn, args, ret_type)
            elif lang == "Node":
                if self.node is None:
                    self.add_node()
                r = self.node.call(fn, args)
            elif lang == "Python":
                r = self.python.call(fn, args)
            else:
                raise BridgeError(f"لغة غير مدعومة: {lang}")

            self.history.append(CallRecord(lang, fn, args, r.val, True))
            if self.verbose:
                print(f"  → {lang}.{fn}({', '.join(map(repr, args))}) = {r.val!r}")
            return r.val if not isinstance(r.val, ForeignType) else r.val.val

        except BridgeError as e:
            self.history.append(CallRecord(lang, fn, args, None, False, str(e)))
            raise

    def _find_lib_for(self, lang: str) -> Optional[CBridge]:
        # مخصص أولًا — لكل لغة جسرها
        for b in self.libs.values():
            if lang == "C" and type(b) is CBridge:
                return b
            if lang == "Rust" and type(b) is RustBridge:
                return b
            if lang == "Go" and type(b) is GoBridge:
                return b
        return None

    # ── الاستعلامات ──
    def stats(self) -> dict:
        by_lang: dict[str, int] = {}
        for r in self.history:
            by_lang[r.lang] = by_lang.get(r.lang, 0) + 1
        return {
            "total_calls": self._call_count,
            "by_lang": by_lang,
            "errors": sum(1 for r in self.history if not r.success),
        }

    def print_history(self):
        """يطبع سلسلة الاستدعاءات — للتتبع."""
        print("\n═══ سجل جسور اللغات ═══")
        for i, r in enumerate(self.history, 1):
            status = "✅" if r.success else "❌"
            args_str = ", ".join(repr(a) for a in r.args)
            print(f"  {i:2d}. {status} {r.lang}.{r.fn}({args_str}) = {r.result!r}")
            if r.error:
                print(f"       ← {r.error}")
        print()


# ══════════════════════════════════════════════════════════
#  اختبار ذاتي (يعمل بلا ملفات خارجية)
# ══════════════════════════════════════════════════════════


def _self_test():
    """يتحقق من أن كل جسر يعمل — يستدعى عبر: python3 mdr.py --bridge-test"""
    print("═══ اختبار جسور اللغات ═══\n")
    hub = BridgeHub(verbose=True)
    tmp = tempfile.mkdtemp(prefix="mdr_bridge_")

    results = []

    # ── C ──
    c_src = os.path.join(tmp, "libc.c")
    c_so = os.path.join(tmp, "libc.so")
    with open(c_src, "w") as f:
        f.write('''
        #include <string.h>
        #include <stdio.h>
        double add(double a, double b) { return a + b; }
        double mul(double a, double b) { return a * b; }
        const char* greet(const char* name) {
            static char buf[256];
            snprintf(buf, sizeof(buf), "hello %s", name);
            return buf;
        }
        ''')
    try:
        subprocess.run(["gcc", "-shared", "-fPIC", "-o", c_so, c_src],
                       check=True, capture_output=True)
        hub.add_lib(c_so, "C")
        v = hub.call("C", "add", [3, 4])
        results.append(("C add(3,4) = 7", v == 7.0))
        v = hub.call("C", "greet", ["mdr"], ret_type="string")
        results.append(("C greet('mdr') = 'hello mdr'", v == "hello mdr"))
    except Exception as e:
        results.append((f"C — فشل: {e}", False))

    # ── Rust ──
    r_src = os.path.join(tmp, "libr.rs")
    r_so = os.path.join(tmp, "libr.so")
    with open(r_src, "w") as f:
        f.write('''
        #[no_mangle]
        pub extern "C" fn square(x: f64) -> f64 { x * x }
        #[no_mangle]
        pub extern "C" fn cube(x: f64) -> f64 { x * x * x }
        ''')
    try:
        subprocess.run(["rustc", "--crate-type", "cdylib", "-o", r_so, r_src],
                       check=True, capture_output=True)
        hub.add_lib(r_so, "Rust")
        v = hub.call("Rust", "square", [9])
        results.append(("Rust square(9) = 81", v == 81.0))
        v = hub.call("Rust", "cube", [3])
        results.append(("Rust cube(3) = 27", v == 27.0))
    except Exception as e:
        results.append((f"Rust — فشل: {e}", False))

    # ── Go ──
    g_src = os.path.join(tmp, "libg.go")
    g_so = os.path.join(tmp, "libg.so")
    with open(g_src, "w") as f:
        f.write('''
        package main
        import "C"
        //export sub
        func sub(a, b C.double) C.double { return a - b }
        func main() {}
        ''')
    try:
        subprocess.run(["go", "build", "-buildmode=c-shared", "-o", g_so, g_src],
                       check=True, capture_output=True, cwd=tmp)
        hub.add_lib(g_so, "Go")
        v = hub.call("Go", "sub", [10, 3])
        results.append(("Go sub(10,3) = 7", v == 7.0))
    except Exception as e:
        results.append((f"Go — فشل: {e}", False))

    # ── Node ──
    try:
        hub.add_node()
        v = hub.call("Node", "Math.sqrt", [16])
        results.append(("Node Math.sqrt(16) = 4", v == 4))
        v = hub.call("Node", "JSON.stringify", [{"a": 1}])
        results.append(("Node JSON.stringify({a:1})", v == '{"a":1}'))
    except Exception as e:
        results.append((f"Node — فشل: {e}", False))

    # ── Python ──
    try:
        v = hub.call("Python", "math.sqrt", [25])
        results.append(("Python math.sqrt(25) = 5", v == 5.0))
        v = hub.call("Python", "math.gcd", [48, 18])
        results.append(("Python math.gcd(48,18) = 6", v == 6))
    except Exception as e:
        results.append((f"Python — فشل: {e}", False))

    # ── التقاطع: كل لغة تستدعي التالية ──
    try:
        # C يحسب، Rust يربّع، Python يأخذ الجذر
        a = hub.call("C", "add", [3, 7])           # 10
        b = hub.call("Rust", "square", [a])        # 100
        c = hub.call("Python", "math.sqrt", [b])   # 10.0
        results.append(("سلسلة C→Rust→Python = 10.0", c == 10.0))
    except Exception as e:
        results.append((f"سلسلة — فشل: {e}", False))

    # ── التقرير ──
    print("\n" + "═" * 60)
    ok = sum(1 for _, v in results if v)
    fail = len(results) - ok
    for name, v in results:
        print(f"  {'✅' if v else '❌'} {name}")
    print("═" * 60)
    print(f"  النتيجة: {ok} نجح، {fail} فشل")

    print()
    hub.print_history()
    print(f"📊 الإحصاءات: {hub.stats()}")

    # تنظيف
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(_self_test())
