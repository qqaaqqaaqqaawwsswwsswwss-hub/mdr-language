"""
MDR 5.0 — نظام الأنواع الثابتة (Static Type System)
=====================================================

نظام استدلال أنواع هيندلي-ميلنر مبسّط (Hindley-Milner) يفحص البرنامج
دون تشغيله. يكتشف أخطاء الأنواع قبل التنفيذ.

الأنواع المدعومة:
  Int, Float, Str, Bool, Any, None
  [T]        — قائمة
  (T, U)     — صنف (tuple) — للدوال متعددة الناتج
  fn(T, U) -> R — نوع دالة
  Unknown    — متغير نوع لم يُحلّ بعد

النطاق الحقيقي (بصراحة):
  ✅ استدلال على متغيرات let والبارامترات
  ✅ فحص توافق عمليات + - * / مع الأنواع
  ✅ فحص استدعاءات الدوال (عدد ونوع الوسائط)
  ✅ فحص if/while (شرط منطقي)
  ✅ فحص match (أنواع الحالات)
  ✅ اكتشاف الكود الميت بعد return
  ✅ فحص أن كل مسار يعيد قيمة
  ❌ لا Generics (مؤجل لـ5.1)
  ❌ لا تعريف أنواع من المستخدم
  ❌ لا تدفق حساس للـaliasing
"""

from __future__ import annotations

import builtins
from dataclasses import dataclass, field
from typing import Any, Optional


# ══════════════════════════════════════════════════════════════════
#  1. أنواع
# ══════════════════════════════════════════════════════════════════


class Type:
    """الصنف الأساسي لكل الأنواع."""
    __slots__ = ()

    def __repr__(self) -> str:
        return self.name()

    def name(self) -> str:
        return type(self).__name__

    def __eq__(self, other) -> bool:
        return type(self) is type(other)

    def __hash__(self) -> int:
        return hash(type(self).__name__)


class TInt(Type):
    def name(self): return "Int"


class TFloat(Type):
    def name(self): return "Float"


class TStr(Type):
    def name(self): return "Str"


class TBool(Type):
    def name(self): return "Bool"


class TNone(Type):
    def name(self): return "None"


class TAny(Type):
    """أي نوع — يُستخدم عند الفشل في الاستدلال أو للكود الغامض.
    لا يسبب أخطاء حتى نتجنب الإيجابيات الكاذبة."""
    def name(self): return "Any"


class TUnknown(Type):
    """متغير نوع لم يُحلّ بعد — يُوحّد مع أي نوع."""
    _counter = 0

    def __init__(self):
        TUnknown._counter += 1
        self.id = TUnknown._counter
        self.bound: Optional[Type] = None

    def name(self):
        if self.bound:
            return f"?{self.id}={self.bound.name()}"
        return f"?{self.id}"

    def __eq__(self, other):
        return isinstance(other, TUnknown) and other.id == self.id

    def __hash__(self):
        return hash(("TUnknown", self.id))


class TList(Type):
    def __init__(self, elem: Type):
        self.elem = elem

    def name(self):
        return f"[{self.elem.name()}]"

    def __eq__(self, other):
        return isinstance(other, TList) and self.elem == other.elem

    def __hash__(self):
        return hash(("TList", self.elem))


class TFunc(Type):
    def __init__(self, params: list[Type], ret: Type):
        self.params = params
        self.ret = ret

    def name(self):
        ps = ", ".join(p.name() for p in self.params)
        return f"fn({ps}) -> {self.ret.name()}"

    def __eq__(self, other):
        return (isinstance(other, TFunc)
                and self.params == other.params
                and self.ret == other.ret)

    def __hash__(self):
        return hash(("TFunc", tuple(self.params), self.ret))


class TVar(Type):
    """متغير نوع مُعمّم (generic) — يمثّل أي نوع، ويُستنسخ عند كل استخدام.

    مثال: fn أول(l: Any) -> Any  ← الأفضل أن نكتبها هكذا عامّة:
        identity: ∀a. a -> a
    الـTVar هنا يعمل مع Scheme أدناه لتحقيق let-polymorphism.
    """
    __slots__ = ("uid", "src")

    def __init__(self, uid: int, src: str = "?"):
        self.uid = uid
        self.src = src

    def name(self):
        return f"'{self.src}{self.uid}"

    def __eq__(self, other):
        return isinstance(other, TVar) and other.uid == self.uid

    def __hash__(self):
        return hash(("TVar", self.uid))


class Scheme:
    """مخطط نوع مُعمّم: ∀[vars]. type

    يُستخدم لتخزين توقيعات الدوال المكتبية أو دوال let-polymorphic.
    عند كل استدعاء نعمل instantiate لإنشاء نسخة جديدة فيسيطة.
    """
    __slots__ = ("vars", "body")

    def __init__(self, vars: list[TVar], body: Type):
        self.vars = list(vars)
        self.body = body

    def instantiate(self, fresh_counter: list[int]) -> Type:
        """يرجّع نسخة جديدة من body مع استبدال كل TVar بـTUnknown طازج."""
        subst: dict[int, Type] = {}
        for v in self.vars:
            fresh_counter[0] += 1
            subst[v.uid] = TUnknown()
        return _substitute(self.body, subst)

    def __repr__(self):
        vs = ", ".join(v.name() for v in self.vars)
        return f"∀{vs}. {self.body}" if vs else str(self.body)


def _substitute(t: Type, subst: dict[int, Type]) -> Type:
    """يستبدل TVars داخل t حسب subst. يعمل على البنية بأكملها."""
    if isinstance(t, TVar):
        return subst.get(t.uid, t)
    if isinstance(t, TUnknown):
        inner = prune(t.instance)
        if inner is not t.instance:
            t.instance = _substitute(inner, subst)
        return t
    if isinstance(t, TList):
        return TList(_substitute(t.elem, subst))
    if isinstance(t, TFunc):
        return TFunc([_substitute(p, subst) for p in t.params],
                     _substitute(t.ret, subst))
    if isinstance(t, TTuple):
        return TTuple([_substitute(e, subst) for e in t.elems])
    return t


class TTuple(Type):
    def __init__(self, elems: list[Type]):
        self.elems = elems

    def name(self):
        return "(" + ", ".join(e.name() for e in self.elems) + ")"

    def __eq__(self, other):
        return isinstance(other, TTuple) and self.elems == other.elems

    def __hash__(self):
        return hash(("TTuple", tuple(self.elems)))


# الأنواع الجاهزة
INT = TInt()
FLOAT = TFloat()
STR = TStr()
BOOL = TBool()
NONE = TNone()
ANY = TAny()


def prune(t: Type) -> Type:
    """يتبع روابط TUnknown حتى يجد النوع الحقيقي."""
    while isinstance(t, TUnknown) and t.bound is not None:
        t = t.bound
    return t


def unify(a: Type, b: Type) -> Optional[Type]:
    """يوحّد نوعين. يرجّع النوع الموحّد أو None إذا فشل."""
    a, b = prune(a), prune(b)

    if a is b:
        return a
    if isinstance(a, TAny) or isinstance(b, TAny):
        return ANY

    # Unknown يُربط
    if isinstance(a, TUnknown):
        if occurs(a, b):
            return None  # نوع دائري لا نهائي
        a.bound = b
        return b
    if isinstance(b, TUnknown):
        if occurs(b, a):
            return None
        b.bound = a
        return a

    # Int و Float — تسامح عددي (Int يُرقّى لـFloat)
    if isinstance(a, TInt) and isinstance(b, TFloat):
        return FLOAT
    if isinstance(a, TFloat) and isinstance(b, TInt):
        return FLOAT

    if type(a) is type(b):
        if isinstance(a, TList):
            e = unify(a.elem, b.elem)
            return TList(e) if e else None
        if isinstance(a, TFunc):
            if len(a.params) != len(b.params):
                return None
            ps = []
            for p1, p2 in zip(a.params, b.params):
                u = unify(p1, p2)
                if u is None:
                    return None
                ps.append(u)
            r = unify(a.ret, b.ret)
            return TFunc(ps, r) if r else None
        if isinstance(a, TTuple):
            if len(a.elems) != len(b.elems):
                return None
            es = []
            for e1, e2 in zip(a.elems, b.elems):
                u = unify(e1, e2)
                if u is None:
                    return None
                es.append(u)
            return TTuple(es)
        return a

    return None


def occurs(var: TUnknown, t: Type) -> bool:
    """هل المتغير موجود داخل النوع؟ (فحص الدائرية)"""
    t = prune(t)
    if t is var:
        return True
    if isinstance(t, TList):
        return occurs(var, t.elem)
    if isinstance(t, TFunc):
        return any(occurs(var, p) for p in t.params) or occurs(var, t.ret)
    if isinstance(t, TTuple):
        return any(occurs(var, e) for e in t.elems)
    return False


def parse_type_name(name: str) -> Type:
    """يحوّل اسم نوع نصياً إلى Type."""
    n = name.strip()
    low = n.lower()
    if low in ("int", "integer", "عدد", "صحيح"):
        return INT
    if low in ("float", "double", "عشري", "كسري"):
        return FLOAT
    if low in ("str", "string", "نص"):
        return STR
    if low in ("bool", "boolean", "منطقي"):
        return BOOL
    if low in ("none", "null", "nil", "void", "فراغ"):
        return NONE
    if low in ("auto", "any", "أي"):
        return ANY
    return ANY  # نوع غير معروف — نتسامح


# ══════════════════════════════════════════════════════════════════
#  2. أخطاء الأنواع
# ══════════════════════════════════════════════════════════════════


@dataclass
class TypeError_:
    msg: str
    ln: int
    hint: str = ""

    def __str__(self):
        h = f"\n    💡 {self.hint}" if self.hint else ""
        return f"سطر {self.ln}: خطأ نوع — {self.msg}{h}"


class TypeCheckerError(Exception):
    def __init__(self, errors: list[TypeError_]):
        self.errors = errors
        super().__init__(f"{len(errors)} خطأ نوع")


# ══════════════════════════════════════════════════════════════════
#  3. بيئة الأنواع
# ══════════════════════════════════════════════════════════════════


class TypeEnv:
    """سلسلة نطاقات للأنواع."""

    def __init__(self, parent: Optional["TypeEnv"] = None):
        self.parent = parent
        self.vars: dict[str, Type] = {}

    def child(self) -> "TypeEnv":
        return TypeEnv(self)

    def lookup(self, name: str) -> Optional[Type]:
        e = self
        while e is not None:
            if name in e.vars:
                return e.vars[name]
            e = e.parent
        return None

    def bind(self, name: str, t: Type):
        self.vars[name] = t

    def __contains__(self, name):
        return self.lookup(name) is not None


# ══════════════════════════════════════════════════════════════════
#  4. الفاحص
# ══════════════════════════════════════════════════════════════════


class TypeChecker:
    """يفحص برنامج MDR ويكتشف أخطاء الأنواع قبل التشغيل."""

    def __init__(self, strict: bool = False):
        self.errors: list[TypeError_] = []
        self.strict = strict
        self.fn_sigs: dict[str, TFunc] = {}
        # دوال مدمجة متغيرة الوسائط — يُتسامح مع عدد وسائطها
        self.variadic: set[str] = {"print", "min", "max", "sum", "str", "abs"}

        # دوال مدمجة معروفة التوقيع
        # التوقيعات المُعمّمة (let-polymorphism) — دوال مكتوبة عامّة
        self.schemes: dict[str, Scheme] = {}
        self._fresh: list[int] = [0]

        self.builtins: dict[str, TFunc] = {
            "print": TFunc([ANY], NONE),
            "len": TFunc([ANY], INT),
            "str": TFunc([ANY], STR),
            "int": TFunc([ANY], INT),
            "float": TFunc([ANY], FLOAT),
            "abs": TFunc([ANY], ANY),
            "min": TFunc([ANY, ANY], ANY),
            "max": TFunc([ANY, ANY], ANY),
            "range": TFunc([INT], TList(INT)),
            "sum": TFunc([TList(INT)], INT),
        }

    # ── واجهة ──────────────────────────────────────────────────

    def check_program(self, prog) -> list[TypeError_]:
        """يفحص البرنامج كاملاً. يرجّع قائمة الأخطاء."""
        self.errors = []
        env = TypeEnv()

        # تمريرة 1: جمع توقيعات الدوال (يسمح بالاستدعاء المتبادل)
        for stmt in prog.stmts:
            if type(stmt).__name__ == "FnDef":
                self._declare_fn(stmt, env)

        # تمريرة 2: فحص الأجسام
        for stmt in prog.stmts:
            self._stmt(stmt, env)

        return self.errors

    # ── الدوال ─────────────────────────────────────────────────

    def _declare_fn(self, fn, env: TypeEnv):
        params = [parse_type_name(pt) for _, pt in fn.params]
        ret = parse_type_name(fn.rettype) if fn.rettype != "auto" else TUnknown()

        # ── كشف الدوال العامة (generics) ───────────────────────────
        # إذا كان البارامتر والنتيجة كلها Any، نولّد scheme عام:
        #   fn أول(l: Any) -> Any    ← طرح "أي" لـ∀a. a -> a
        # قاعدة عملية: نربط كل بارامتر من نوع Any بمتغير TVar مختلف،
        # ونربط ناتج Any بنفس TVar إن كان عدد البارامترات 1.
        # نميّز: إذا كان نفس نص نوع البارامتر الحرفي "Any" وناتج أيضاً "Any"
        # وكان هناك "Any" واحد فقط بينهم = نعتبرها عامّة.
        any_param_count = sum(1 for _, pt in fn.params if pt.strip().lower() in ("any", "أي"))
        any_ret = fn.rettype.strip().lower() in ("any", "أي")

        if any_param_count >= 1 and any_ret and len(fn.params) == 1:
            # توقيع عام: ∀a. a -> a
            self._fresh[0] += 1
            a = TVar(self._fresh[0], fn.name)
            self.schemes[fn.name] = Scheme([a], TFunc([a], a))
            sig = TFunc([ANY], ANY)  # نسخة مبسّطة للتحقق من العدد
        elif any_param_count >= 2 and any_ret and len(fn.params) == 2:
            # ∀a,b. a -> b -> a  (نمط curry-like)
            self._fresh[0] += 1
            a = TVar(self._fresh[0], fn.name)
            self._fresh[0] += 1
            b = TVar(self._fresh[0], fn.name)
            self.schemes[fn.name] = Scheme([a, b], TFunc([a, b], a))
            sig = TFunc([ANY, ANY], ANY)
        else:
            sig = TFunc(params, ret)

        self.fn_sigs[fn.name] = sig
        env.bind(fn.name, sig)

    def _check_fn(self, fn, env: TypeEnv):
        sig = self.fn_sigs.get(fn.name)
        if sig is None:
            return
        # النوع المستنتج للناتج
        # auto = نستنتجه من return؛ إذا ما كو return فالدالة ترجع None
        if fn.rettype == "auto":
            sig.ret = TUnknown()
            expected_ret = sig.ret
            inferred_none = True
        else:
            expected_ret = parse_type_name(fn.rettype)
            inferred_none = False

        lenv = env.child()
        # في الدوال العامة، البارامترات في الجسد تصبح TUnknown طازجة
        scheme = self.schemes.get(fn.name)
        if scheme is not None:
            body_t = scheme.instantiate(self._fresh)
            for i, (pname, ptype) in enumerate(fn.params):
                lenv.bind(pname, body_t.params[i] if i < len(body_t.params) else ANY)
        else:
            for i, (pname, ptype) in enumerate(fn.params):
                lenv.bind(pname, sig.params[i] if i < len(sig.params) else ANY)

        returns = self._block(fn.body, lenv, expected_ret)

        # هل كل مسار يعيد قيمة؟
        if fn.rettype == "auto":
            # ناتج مستنتج: إذا ما كو return فالنوع None
            if not returns:
                sig.ret = NONE
        elif expected_ret is not NONE and not returns and fn.body:
            self._err("الدالة قد تنتهي دون إرجاع قيمة",
                      fn.body[-1].ln if hasattr(fn.body[-1], "ln") else 0,
                      "أضف return في نهاية الدالة، أو كل مسار داخل if")

    # ── العبارات ───────────────────────────────────────────────

    def _block(self, stmts, env: TypeEnv, expected_ret: Type) -> bool:
        """يفحص كتلة. يرجّع True إذا كل المسارات تنتهي بـreturn."""
        terminated = False
        for i, s in enumerate(stmts):
            if terminated and self.strict:
                self._err("كود غير قابل للوصول بعد return",
                          getattr(s, "ln", 0),
                          "هذا السطر لن يُنفَّذ أبداً")
            term = self._stmt(s, env, expected_ret)
            if term:
                terminated = True
        return terminated

    def _stmt(self, s, env: TypeEnv, expected_ret: Type = ANY) -> bool:
        """يفحص عبارة. يرجّع True إذا كانت تنهي التدفق (return)."""
        cls = type(s).__name__

        if cls == "Let":
            t = self._expr(s.e, env)
            if s.contract and getattr(s.contract, "invariant", None):
                self._expr(s.contract.invariant, env)
            env.bind(s.name, t)
            return False

        if cls == "Assign":
            known = env.lookup(s.name)
            t = self._expr(s.e, env)
            if s.idx is not None:
                self._expr(s.idx, env)
            if known is not None:
                u = unify(known, t)
                if u is None:
                    self._err(
                        f"لا يمكن إسناد {t.name()} إلى '{s.name}' "
                        f"الذي نوعه {known.name()}",
                        getattr(s, "ln", 0),
                        "المتغير له نوع ثابت — استخدم متغيراً جديداً أو غيّر القيمة")
            return False

        if cls == "Ret":
            if s.e is not None:
                t = self._expr(s.e, env)
                u = unify(expected_ret, t)
                if u is None:
                    self._err(
                        f"الدالة تعيد {expected_ret.name()} لكن القيمة {t.name()}",
                        getattr(s, "ln", 0))
            return True

        if cls == "If":
            cond = self._expr(s.cond, env)
            self._require_bool(cond, getattr(s, "ln", 0), "شرط if")
            t1 = self._block(s.then, env.child(), expected_ret)
            t2 = self._block(s.els, env.child(), expected_ret) if s.els else False
            return t1 and t2

        if cls == "While":
            cond = self._expr(s.cond, env)
            self._require_bool(cond, getattr(s, "ln", 0), "شرط while")
            self._block(s.body, env.child(), expected_ret)
            return False

        if cls == "FnDef":
            self._check_fn(s, env)
            return False

        if cls == "ForeignNode":
            return False  # لا يمكن فحص كود أجنبي

        if cls == "Par":
            for br in s.branches:
                self._block(br, env.child(), expected_ret)
            return False

        if cls == "When":
            self._block(s.body, env, expected_ret)
            return False

        if cls == "Match":
            st = self._expr(s.subject, env)
            all_return = bool(s.cases)          # كل الحالات تعيد؟
            has_wildcard = False                # كو حالة _ ؟
            for case in s.cases:
                if case.kind == "literal":
                    self._expr(case.value, env)
                else:
                    has_wildcard = True
                if not self._block(case.body, env.child(), expected_ret):
                    all_return = False
            # مطابقة مكتملة: كل الحالات تعيد + كو wildcard يغطي الباقي
            return all_return and has_wildcard

        if cls == "Include":
            return False

        # تعبير كعبارة
        self._expr(s, env)
        return False

    def _require_bool(self, t: Type, ln: int, what: str):
        t = prune(t)
        if isinstance(t, (TBool, TAny, TUnknown)):
            return
        self._err(f"{what} يحتاج Bool لكن وجدت {t.name()}", ln,
                  "استخدم مقارنة مثل x > 0 أو دالة تعيد Bool")

    # ── التعبيرات ──────────────────────────────────────────────

    def _expr(self, e, env: TypeEnv) -> Type:
        cls = type(e).__name__

        if cls == "Num":
            return FLOAT if isinstance(e.v, float) else INT

        if cls == "Str":
            return STR

        if cls == "Bool":
            return BOOL

        if cls == "Ident":
            t = env.lookup(e.name)
            if t is None:
                t = self.builtins.get(e.name)
                if t is None:
                    return ANY  # اسم غير معروف — نتسامح (قد يكون من include)
            return t

        if cls == "BinOp":
            return self._binop(e, env)

        if cls == "UnOp":
            t = self._expr(e.e, env)
            if e.op == "NOT":
                self._require_bool(t, getattr(e, "ln", 0), "عامل !")
                return BOOL
            if e.op == "MINUS":
                p = prune(t)
                if isinstance(p, (TInt, TFloat, TAny, TUnknown)):
                    return p
                self._err(f"سالب أحادي على نوع غير رقمي: {p.name()}",
                          getattr(e, "ln", 0))
                return ANY
            return ANY

        if cls == "Call":
            return self._call(e, env)

        if cls == "Index":
            t = prune(self._expr(e.tgt, env))
            self._expr(e.idx, env)
            if isinstance(t, TList):
                return t.elem
            if isinstance(t, (TStr,)):
                return STR
            return ANY

        if cls == "Match":
            return ANY  # مبسّط

        return ANY

    def _binop(self, e, env: TypeEnv) -> Type:
        lt = self._expr(e.l, env)
        rt = self._expr(e.r, env)
        lp, rp = prune(lt), prune(rt)
        op = e.op
        ln = getattr(e, "ln", 0)

        # أي/مجهول يمر
        if isinstance(lp, (TAny, TUnknown)) or isinstance(rp, (TAny, TUnknown)):
            return ANY

        # حسابي
        if op in ("PLUS", "MINUS", "STAR", "SLASH", "PCT"):
            # جمع النصوص
            if op == "PLUS" and isinstance(lp, TStr) and isinstance(rp, TStr):
                return STR
            # جمع نص + رقم = خطأ (خطأ شائع)
            if op == "PLUS" and (isinstance(lp, TStr) != isinstance(rp, TStr)):
                self._err(
                    f"لا يمكن جمع {lp.name()} مع {rp.name()}",
                    ln,
                    "استخدم str() للتحويل الصريح")
                return ANY
            # باقي الحساب يحتاج أرقام
            if not isinstance(lp, (TInt, TFloat)):
                self._err(f"عملية {op} تحتاج رقماً، وجدت {lp.name()}", ln)
                return ANY
            if not isinstance(rp, (TInt, TFloat)):
                self._err(f"عملية {op} تحتاج رقماً، وجدت {rp.name()}", ln)
                return ANY
            if isinstance(lp, TFloat) or isinstance(rp, TFloat):
                return FLOAT
            if op == "SLASH":
                return INT
            return INT

        # مقارنة
        if op in ("LT", "GT", "LE", "GE"):
            if isinstance(lp, TStr) and isinstance(rp, TStr):
                return BOOL
            if isinstance(lp, (TInt, TFloat)) and isinstance(rp, (TInt, TFloat)):
                return BOOL
            self._err(f"مقارنة {op} بين {lp.name()} و{rp.name()} غير صحيحة", ln)
            return BOOL

        # مساواة — أي نوعين معقولين
        if op in ("EQEQ", "NEQ"):
            return BOOL

        # منطقي
        if op in ("AND", "OR"):
            self._require_bool(lp, ln, f"عامل {op}")
            self._require_bool(rp, ln, f"عامل {op}")
            return BOOL

        return ANY

    def _call(self, e, env: TypeEnv) -> Type:
        ln = getattr(e, "ln", 0)

        # ── إذا كانت الدالة مُعمّمة (generic): instantiate نسخة جديدة ──
        scheme = self.schemes.get(e.name)
        if scheme is not None:
            inst = scheme.instantiate(self._fresh)
            argtypes = [self._expr(a, env) for a in e.args]
            if len(argtypes) != len(inst.params):
                self._err(
                    f"'{e.name}' تتوقع {len(inst.params)} وسيطاً، أُعطي {len(argtypes)}",
                    ln)
                return inst.ret
            for i, (want, got) in enumerate(zip(inst.params, argtypes)):
                u = unify(want, got)
                if u is None:
                    self._err(
                        f"وسيط {i+1} في '{e.name}': توقعت {want.name()} وجدت {got.name()}",
                        ln)
            return inst.ret

        sig = self.fn_sigs.get(e.name) or self.builtins.get(e.name)

        argtypes = [self._expr(a, env) for a in e.args]

        if sig is None:
            # دالة غير معروفة — قد تكون من include أو مدمجة
            return ANY

        # فحص عدد الوسائط (نتخطاه للدوال المتغيرة)
        if e.name not in self.variadic and len(argtypes) != len(sig.params):
            self._err(
                f"'{e.name}' تتوقع {len(sig.params)} وسيطاً، أُعطي {len(argtypes)}",
                ln)
            return sig.ret

        # فحص توافق الأنواع
        for i, (want, got) in enumerate(zip(sig.params, argtypes)):
            u = unify(want, got)
            if u is None:
                self._err(
                    f"وسيط {i+1} في '{e.name}': توقعت {want.name()} وجدت {got.name()}",
                    ln)
        return sig.ret

    # ── مساعد ──────────────────────────────────────────────────

    def _err(self, msg: str, ln: int, hint: str = ""):
        self.errors.append(TypeError_(msg, ln, hint))

    # ── واجهة موحدة للتحقق السريع ──────────────────────────────

    def check_source(self, src: str) -> list[TypeError_]:
        """يفحص مصدراً نصياً مباشرة — الأسهل للاستخدام من خارج mdr.py."""
        # استيراد مؤجل لتجنب الدائرية
        import importlib
        mod = importlib.import_module("mdr")
        toks = mod.Lexer(src).tokenize()
        prog = mod.Parser(toks, src).parse_program()
        return self.check_program(prog)


# ══════════════════════════════════════════════════════════════════
#  5. عرض النتائج
# ══════════════════════════════════════════════════════════════════


def report(errors: list[TypeError_], src: str = "") -> str:
    """يبني تقريراً مقروءاً بالأخطاء."""
    if not errors:
        return "✅ لا أخطاء أنواع"

    lines = [f"❌ {len(errors)} خطأ نوع:"]
    src_lines = src.split("\n") if src else []
    for e in errors:
        lines.append("")
        lines.append(f"  ┌ سطر {e.ln}")
        if 0 < e.ln <= len(src_lines):
            lines.append(f"  │  {src_lines[e.ln-1].rstrip()}")
        lines.append(f"  │  ✗ {e.msg}")
        if e.hint:
            lines.append(f"  └ 💡 {e.hint}")
        else:
            lines.append("  └")
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════
#  6. استدلال نوع التعبير — للأدوات
# ══════════════════════════════════════════════════════════════════


def infer_expression_type(src_expr: str) -> str:
    """يعطي نوع تعبير نصي — للتجربة السريعة."""
    import importlib
    mod = importlib.import_module("mdr")
    # نغلّفه في let لتحليل
    src = f"let __probe = {src_expr}"
    try:
        toks = mod.Lexer(src).tokenize()
        prog = mod.Parser(toks, src).parse_program()
        tc = TypeChecker()
        env = TypeEnv()
        if prog.stmts:
            t = tc._expr(prog.stmts[0].e, env)
            return prune(t).name()
    except Exception as e:
        return f"خطأ تحليل: {e}"
    return "?"
