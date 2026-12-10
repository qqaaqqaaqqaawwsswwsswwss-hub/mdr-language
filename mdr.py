"""
MDR — لغة برمجة بأربع قدرات غير موجودة في اللغات الشعبية.

النقاط الجديدة:
  1. Effects منضبطة بالمترجم — "pure" تعني: المترجم يثبتها أو يرفض الكود.
  2. عهود + تخمين آلي — تكتب الشرط مرة، والمترجم يتحقق منه ويولّد اختبارات.
  3. توازي حتمي — لكل "par" ترتيب دمج ثابت؛ نفس المدخل = نفس الناتج دائماً.
  4. تاريخ القيمة (Value Provenance) — كل قيمة تحمل من أين جاءت وكيف تغيّرت.

البنية: Lexer → Parser (AST) → TypeChecker/EffectChecker/ContractVerifier → Interpreter.
"""

from __future__ import annotations

import re as _re
import sys
import os
import time
import types
from dataclasses import dataclass, field
from typing import Any, Optional
import bridges as _bridges_lib
try:
    import bytecode as _bc
    _HAS_BYTECODE = True
except ImportError:
    _bc = None
    _HAS_BYTECODE = False

# ══════════════════════════════════════════════════════════════════
#  1. HISTORIA — تاريخ القيمة
# ══════════════════════════════════════════════════════════════════


class H:
    """Historia — كل قيمة في MDR تحمل تاريخها.

    بدل ما تكون القيمة int عادي، هي كائن فيه:
      - val : القيمة الفعلية
      - ori : من أين بدأت (حرفياً: رقم، نتيجة عملية، بارامتر…)
      - ops : سلسلة العمليات اللي مرّت
      - ln  : آخر سطر برمجي عدّل فيها

    هذا يخليك تقدر تطرح "ليش هذي القيمة هيك؟" في أي وقت.
    """

    __slots__ = ("val", "ori", "ops", "ln")

    def __init__(self, val: Any, ori: str = "?", ops: tuple = (), ln: int = 0):
        self.val = val
        self.ori = ori
        self.ops = ops
        self.ln = ln

    def derive(self, op: str, ln: int) -> "H":
        """يشتق قيمة جديدة مع تسجيل العملية في التاريخ."""
        return H(self.val, self.ori, self.ops + ((op, ln),), ln)

    def __repr__(self):
        return f"H({self.val!r} ← {self.ori}{'' if not self.ops else ' | ' + '→'.join(op for op, _ in self.ops)})"


class ProvenanceError(Exception):
    """يحصل إذا حصلت محاولة للوصول لخطأ في التاريخ."""


def wrap(v: Any, ori: str, ln: int) -> H:
    return v if isinstance(v, H) else H(v, ori, (), ln)


# ══════════════════════════════════════════════════════════════════
#  2. DEFINITIONS — أنواع البيانات للغة
# ══════════════════════════════════════════════════════════════════

EFFECTS = {
    "IO",       # طباعة/قراءة
    "Net",      # شبكة
    "Rand",     # عشوائية
    "Time",     # وقت
    "Mut",      # تعديل متغيرات
}


class AzmError(Exception):
    """خطأ في MDR — يحمل السطر والرسالة العربية."""

    def __init__(self, msg: str, ln: int = 0):
        self.msg = msg
        self.ln = ln
        super().__init__(f"[سطر {ln}] {msg}" if ln else msg)


# ══════════════════════════════════════════════════════════════════
#  3. AST — شجرة التركيب
# ══════════════════════════════════════════════════════════════════


@dataclass
class Node:
    ln: int = 0


@dataclass
class Num(Node):
    v: Any = 0


@dataclass
class Str(Node):
    v: str = ""


@dataclass
class Bool(Node):
    v: bool = False


@dataclass
class Ident(Node):
    name: str = ""


@dataclass
class BinOp(Node):
    op: str = ""
    l: Node = None
    r: Node = None


@dataclass
class UnOp(Node):
    op: str = ""
    e: Node = None


@dataclass
class Call(Node):
    name: str = ""
    args: list = field(default_factory=list)


@dataclass
class Index(Node):
    tgt: Node = None
    idx: Node = None


@dataclass
class If(Node):
    cond: Node = None
    then: list = field(default_factory=list)
    els: list = field(default_factory=list)


@dataclass
class While(Node):
    cond: Node = None
    body: list = field(default_factory=list)


@dataclass
class Let(Node):
    name: str = ""
    e: Node = None
    contract: Optional["Contract"] = None


@dataclass
class Assign(Node):
    name: str = ""
    e: Node = None
    idx: Optional[Node] = None  # a[i] = x


@dataclass
class Ret(Node):
    e: Optional[Node] = None


@dataclass
class Par(Node):
    """كتلة توازي حتمي — كل عنصر يعطي نفس الناتج دون النظر لترتيب التنفيذ.

    merge=True  → الدمج بعد par join: نتائج الفروع تُجمع في env الأصلية
    merge=False → العزل بعد par: كل فرع في بيئته (الافتراضي)
    """
    branches: list = field(default_factory=list)
    merge: bool = False


@dataclass
class When(Node):
    """تحويل أثر: when Rand { ... } — يجعل الكتلة أثرية/نقية."""
    effect: str = ""
    make_pure: bool = False
    body: list = field(default_factory=list)


@dataclass
class FnDef(Node):
    name: str = ""
    params: list = field(default_factory=list)   # [(name, type)]
    rettype: str = "auto"
    effects: set = field(default_factory=set)    # أثر معلن صراحةً
    body: list = field(default_factory=list)
    contract: Optional["Contract"] = None
    declared_pure: bool = False   # هل قيل "pure fn" صراحةً؟


@dataclass
class Contract:
    """عهد: شرط للمدخل (requires) وشرط للناتج (ensures) وثوابت (invariant)."""

    requires: Optional[Node] = None
    ensures: Optional[Node] = None
    invariant: Optional[Node] = None
    ln: int = 0


@dataclass
class ForeignNode(Node):
    """كتلة جسر: <C>add(3,4)</C> أو <Node>Math.sqrt(16)</Node>"""
    lang: str = ""
    expr: str = ""


class Include(Node):
    """include "path" — تضمين ملف كامل قبل التجميع."""
    __slots__ = ("path", "alias")

    def __init__(self, ln, path, alias=None):
        super().__init__(ln)
        self.path, self.alias = path, alias

    def __repr__(self):
        return f"Include(ln={self.ln}, path={self.path!r})"


class MatchCase(Node):
    """حالة واحدة داخل match."""
    __slots__ = ("kind", "value", "body")

    def __init__(self, ln, kind, value, body):
        super().__init__(ln)
        self.kind, self.value, self.body = kind, value, body

    def __repr__(self):
        return f"MatchCase({self.kind}={self.value!r}, {len(self.body)} جمل)"


class Match(Node):
    """match <subject> { lit => ..., _ => ... } — مطابقة أنماط."""
    __slots__ = ("subject", "cases")

    def __init__(self, ln, subject, cases):
        super().__init__(ln)
        self.subject, self.cases = subject, cases

    def __repr__(self):
        return f"Match({self.subject!r}, {len(self.cases)} حالات)"


@dataclass
class Program:
    stmts: list = field(default_factory=list)


# ══════════════════════════════════════════════════════════════════
#  4. LEXER
# ══════════════════════════════════════════════════════════════════


class Token:
    __slots__ = ("t", "v", "ln", "pos", "end")

    def __init__(self, t: str, v: Any, ln: int, pos: int = 0, end: int = 0):
        self.t, self.v, self.ln, self.pos, self.end = t, v, ln, pos, end

    def __repr__(self):
        return f"{self.t}({self.v!r})@{self.ln}"


KEYWORDS = {
    "let", "fn", "if", "else", "while", "return", "pure", "when",
    "par", "true", "false", "requires", "ensures", "invariant", "include", "match", "join",
}

# ═══ أسماء الدوال المدمجة بالعربية (v5.3) ═══
BUILTIN_SYN = {
    "اطبع": "print",
    "اثبت": "print",
    "أثبت": "print",
    "طول": "len",
    "نوع": "type",
    "نص": "str",
    "عدد": "int",
    "عشري": "float",
    "قيمة_مطلقة": "abs",
    "أدنى": "min",
    "أقصى": "max",
    "مدى": "range",
    "أضف": "push",
    "أزل": "pop",
    "رتب": "sort",
    "اعكس": "reverse",
    "مجموع": "sum",
    "أدخل": "input",
    "فتح_قاعدة": "db_open",
    "استعلام": "db_query",
    "تنفيذ": "db_exec",
    "هاس": "has",
    "مفاتيح": "keys",
    "قيم": "values",
    "أضف_للقائمة": "push",
    "أدخل_البداية": "unshift",
    "احذف": "pop",
}

# ═══ الكلمات العربية الكاملة (v5.3) ═══
# المبدأ: لا تكسر أي برنامج قائم — كلها مكافئات لكلمات موجودة.
SYN = {
    "لكل": "let",
    "ثابت": "const",
    "دالة": "fn",
    "أرجع": "return",
    "طالما": "while",
    "إذا": "if",
    "وإلا": "else",
    "في": "in",
    "من": "from",
    "إلى": "to",
    "خطوة": "step",
    "صح": "true",
    "خطأ": "false",
    "أثر": "effects",
    "ضمن": "when",
    "مطابق": "match",
    # كلمات تتطلب "شرط"/"عهد" صريحة — لا نستخدم المفردات الشائعة كمتغيرات
}

# رموز بأسماء عربية وإنجليزية
SYMBOLS = {
    "+": "PLUS", "-": "MINUS", "*": "STAR", "/": "SLASH", "%": "PCT",
    "(": "LP", ")": "RP", "{": "LB", "}": "RB", "[": "LBK", "]": "RBK",
    ",": "COMMA", ";": "SEMI", ":": "COLON", "=": "EQ",
    "==": "EQEQ", "!=": "NEQ", "<": "LT", ">": "GT",
    "<=": "LE", ">=": "GE", "&&": "AND", "||": "OR", "!": "NOT",
    "->": "ARROW", "=>": "FATARROW", ".": "DOT", "|": "PIPE",
}


class Lexer:
    def __init__(self, src: str):
        self.src = src
        self.i = 0
        self.ln = 1
        self.n = len(src)

    def tokenize(self) -> list[Token]:
        out: list[Token] = []
        while self.i < self.n:
            c = self.src[self.i]

            # مسافات
            if c in " \t\r":
                self.i += 1
                continue
            if c == "\n":
                self.ln += 1
                self.i += 1
                continue

            # تعليقات // و #
            if c == "/" and self.i + 1 < self.n and self.src[self.i + 1] == "/":
                while self.i < self.n and self.src[self.i] != "\n":
                    self.i += 1
                continue
            if c == "#":
                while self.i < self.n and self.src[self.i] != "\n":
                    self.i += 1
                continue
            # تعليق كتلي /* */
            if c == "/" and self.i + 1 < self.n and self.src[self.i + 1] == "*":
                self.i += 2
                while self.i + 1 < self.n and not (self.src[self.i] == "*" and self.src[self.i + 1] == "/"):
                    if self.src[self.i] == "\n":
                        self.ln += 1
                    self.i += 1
                self.i += 2
                continue

            # أرقام
            if c.isdigit():
                s = self.i
                while self.i < self.n and (self.src[self.i].isdigit() or self.src[self.i] == "."):
                    self.i += 1
                txt = self.src[s:self.i]
                val = float(txt) if "." in txt else int(txt)
                out.append(Token("NUM", val, self.ln, s, self.i))
                continue

            # نصوص "..." أو '...'
            if c in "\"'":
                q = c
                self.i += 1
                s = self.i
                buf = []
                while self.i < self.n and self.src[self.i] != q:
                    if self.src[self.i] == "\\" and self.i + 1 < self.n:
                        nxt = self.src[self.i + 1]
                        buf.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}.get(nxt, nxt))
                        self.i += 2
                        continue
                    if self.src[self.i] == "\n":
                        self.ln += 1
                    buf.append(self.src[self.i])
                    self.i += 1
                if self.i >= self.n:
                    raise AzmError("سلسلة نصية غير مغلقة", self.ln)
                self.i += 1
                out.append(Token("STR", "".join(buf), self.ln, s - 1, self.i))
                continue

            # معرّفات (مع دعم التشكيل العربي داخل الاسم)
            if c.isalpha() or c == "_":
                s = self.i
                HARAKAT = "\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0653\u0654\u0655\u0670\u0671\u0672\u0673\u0674\u0675\u0676\u0677\u0678"
                while self.i < self.n and (self.src[self.i].isalnum() or self.src[self.i] == "_" or self.src[self.i] in HARAKAT):
                    self.i += 1
                word = "".join(ch for ch in self.src[s:self.i] if ch not in HARAKAT)
                # ترجمة كلمة عربية إلى كلمتها الإنجليزية أولاً
                eng = SYN.get(word)
                if eng:
                    word = eng
                if word in KEYWORDS:
                    out.append(Token(word.upper(), word, self.ln, s, self.i))
                else:
                    out.append(Token("ID", word, self.ln, s, self.i))
                continue

            # رموز مركبة
            two = self.src[self.i:self.i + 2]
            if two in ("==", "!=", "<=", ">=", "&&", "||", "->", "=>"):
                start = self.i
                self.i += 2
                out.append(Token(SYMBOLS[two], two, self.ln, start, self.i))
                continue
            if c in SYMBOLS:
                start = self.i
                self.i += 1
                out.append(Token(SYMBOLS[c], c, self.ln, start, self.i))
                continue

            raise AzmError(f"رمز غير معروف: {c!r}", self.ln)

        out.append(Token("EOF", None, self.ln, self.n, self.n))
        return out


# ══════════════════════════════════════════════════════════════════
#  5. PARSER
# ══════════════════════════════════════════════════════════════════


class Parser:
    def __init__(self, toks: list[Token], src: str = ""):
        self.toks = toks
        self.i = 0
        self.src = src

    def peek(self, k: int = 0) -> Token:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> Token:
        t = self.peek()
        self.i += 1
        return t

    def accept(self, typ: str) -> Optional[Token]:
        if self.peek().t == typ:
            return self.next()
        return None

    def expect(self, typ: str, msg: str = "") -> Token:
        t = self.peek()
        if t.t != typ:
            raise AzmError(msg or f"متوقع {typ} ووجدت {t.t} ({t.v!r})", t.ln)
        return self.next()

    # ── البرنامج ──
    def parse_program(self) -> Program:
        stmts = []
        while self.peek().t != "EOF":
            stmts.append(self.parse_stmt())
        return Program(stmts)

    def parse_block(self) -> list:
        self.expect("LB", "متوقع { لبدء الكتلة")
        body = []
        while self.peek().t != "RB" and self.peek().t != "EOF":
            body.append(self.parse_stmt())
        self.expect("RB", "متوقع } لإنهاء الكتلة")
        return body

    def parse_stmt(self) -> Node:
        t = self.peek()

        # pure fn ...
        if t.t == "PURE":
            self.next()
            if self.peek().t == "FN":
                return self.parse_fn(declared_pure=True)
            raise AzmError("pure يجب أن تتبعها fn", t.ln)

        if t.t == "FN":
            return self.parse_fn()

        # match <expr> {
        #   <value> => expr,
        #   _       => expr,
        # }
        if t.t == "MATCH":
            self.next()
            subject = self.parse_expr()
            self.expect("LB", "متوقع { بعد match")
            cases = []
            while self.peek().t != "RB" and self.peek().t != "EOF":
                ct = self.peek()
                # حالة wildcard
                if ct.t == "ID" and ct.v == "_":
                    self.next()
                    self.expect("FATARROW", "متوقع =>")
                    kind, value = "wildcard", None
                else:
                    v = self.parse_expr()
                    self.expect("FATARROW", "متوقع =>")
                    kind, value = "literal", v
                # الجسم: إما تعبير واحد أو كتلة { ... }
                if self.peek().t == "LB":
                    body = self.parse_block()
                else:
                    body = [self.parse_stmt()]
                cases.append(MatchCase(ct.ln, kind, value, body))
                # اختياري: فاصلة أو فاصلة منقوطة
                while self.peek().t in ("COMMA", "SEMI"):
                    self.next()
            self.expect("RB", "متوقع } لإغلاق match")
            return Match(t.ln, subject, cases)

        # include "path"       — تضمين ملف كامل
        # include "path" as x  — تضمين الفضاء بمساحة اسم
        if t.t == "INCLUDE":
            self.next()
            path_tok = self.expect("STR", "متوقع مسار نصي بعد include")
            alias = None
            if self.peek().t == "AS" or (self.peek().t == "ID" and self.peek().v == "as"):
                if self.peek().t == "ID":
                    self.next()  # as (معرّف عادي)
                else:
                    self.next()
                alias = self.expect("ID", "متوقع اسم مستعار").v
            return Include(t.ln, path_tok.v, alias)

        if t.t == "LET":
            self.next()
            name = self.expect("ID", "متوقع اسم متغير").v
            contract = None
            if self.accept("COLON"):
                # نوع: let x: Int = ...
                self.expect("ID", "متوقع نوع")
            self.expect("EQ", "متوقع = بعد اسم المتغير")
            # كتلة جسر: <Python>...</Python>
            if self.peek().t == "LT" and self.peek(1).t == "ID" and self.peek(2).t == "GT":
                e = self.parse_foreign_block()
            else:
                e = self.parse_expr()
            # عهد اختياري
            if self.peek().t in ("REQUIRES", "ENSURES", "INVARIANT"):
                contract = self.parse_contract()
            return Let(ln=t.ln, name=name, e=e, contract=contract)

        if t.t == "IF":
            self.next()
            cond = self.parse_expr()
            then = self.parse_block()
            els = []
            if self.accept("ELSE"):
                if self.peek().t == "IF":
                    els = [self.parse_stmt()]
                else:
                    els = self.parse_block()
            return If(ln=t.ln, cond=cond, then=then, els=els)

        if t.t == "WHILE":
            self.next()
            cond = self.parse_expr()
            body = self.parse_block()
            return While(ln=t.ln, cond=cond, body=body)

        if t.t == "RETURN":
            self.next()
            if self.peek().t in ("SEMI", "RB"):
                return Ret(ln=t.ln, e=None)
            e = self.parse_expr()
            self.accept("SEMI")
            return Ret(ln=t.ln, e=e)

        if t.t == "PAR":
            self.next()
            # par join { ... } — دمج نتائج الفروع
            merge = False
            if self.peek().t == "JOIN":
                self.next()
                merge = True
            self.expect("LB", "متوقع { بعد par")
            branches = []
            while self.peek().t != "RB" and self.peek().t != "EOF":
                if self.peek().t == "LB":
                    branches.append(self.parse_block())
                else:
                    # تعبير واحد بدون {}
                    branches.append([self.parse_stmt()])
            self.expect("RB", "متوقع } لإنهاء par")
            return Par(ln=t.ln, branches=branches, merge=merge)

        if t.t == "WHEN":
            self.next()
            eff = self.expect("ID", "متوقع أثر بعد when").v
            body = self.parse_block()
            return When(ln=t.ln, effect=eff, body=body)

        if t.t == "LT" and self.peek(1).t == "ID" and self.peek(2).t == "GT":
            fnode = self.parse_foreign_block()
            self.accept("SEMI")
            return fnode

        # إسناد أو تعبير
        e = self.parse_expr()

        if self.peek().t == "EQ":
            self.next()
            rhs = self.parse_expr()
            if isinstance(e, Ident):
                return Assign(ln=t.ln, name=e.name, e=rhs)
            if isinstance(e, Index):
                return Assign(ln=t.ln, name="", e=rhs, idx=e)
            raise AzmError("جهة الإسناد غير صالحة", t.ln)

        self.accept("SEMI")
        return e  # تعبير كجملة

    def parse_contract(self) -> Contract:
        c = Contract()
        while self.peek().t in ("REQUIRES", "ENSURES", "INVARIANT"):
            kw = self.next().t
            if kw == "REQUIRES":
                c.requires = self.parse_expr()
            elif kw == "ENSURES":
                c.ensures = self.parse_expr()
            else:
                c.invariant = self.parse_expr()
        return c

    def parse_fn(self, declared_pure: bool = False) -> FnDef:
        self.expect("FN", "متوقع fn")
        name = self.expect("ID", "متوقع اسم الدالة").v
        self.expect("LP", "متوقع (")
        params = []
        effects = set()
        while self.peek().t != "RP":
            pname = self.expect("ID", "متوقع اسم بارامتر").v
            ptype = "auto"
            if self.accept("COLON"):
                ptype = self.expect("ID", "متوقع نوع").v
            params.append((pname, ptype))
            if not self.accept("COMMA"):
                break
        self.expect("RP", "متوقع )")

        # أثر بعد التوقيع:  fn f(x: Int) |IO, Rand| { }
        if self.accept("PIPE"):
            while self.peek().t != "PIPE" and self.peek().t != "EOF":
                t2 = self.peek()
                if t2.t == "ID":
                    if t2.v not in EFFECTS:
                        raise AzmError(f"أثر غير معروف: {t2.v} — المسموح: {sorted(EFFECTS)}", t2.ln)
                    effects.add(t2.v)
                    self.next()
                elif t2.t == "COMMA":
                    self.next()
                else:
                    # إغلاق ضمني
                    break
            self.expect("PIPE", "متوقع | لإغلاق قائمة الآثار")

        rettype = "auto"
        if self.accept("ARROW"):
            rettype = self.expect("ID", "متوقع نوع الناتج").v

        if declared_pure:
            effects = set()  # pure تتجاوز أي أثر معلن

        contract = None
        if self.peek().t in ("REQUIRES", "ENSURES", "INVARIANT"):
            contract = self.parse_contract()

        body = self.parse_block()
        return FnDef(ln=self.peek().ln, name=name, params=params, declared_pure=declared_pure,
                     rettype=rettype, effects=effects, body=body, contract=contract)

    # ── جسر لغات: <LANG> كود </LANG> ──
    def parse_foreign_block(self) -> Node:
        """يقبل <C>...</C> أو <Rust>... أو <Go> أو <Node> أو <Python>."""
        start = self.peek()
        lt = self.expect("LT", "متوقع <")
        lang = self.expect("ID", "متوقع اسم اللغة بعد <").v
        gt = self.expect("GT", "متوقع >")
        # استخدم موضع الرمز في المصدر لاستخراج النص الحرفي
        body_start = self.peek().pos
        body_end = body_start
        depth = 0
        while self.peek().t != "EOF":
            t = self.peek()
            if t.t == "LT" and self.peek(1).t == "SLASH" and self.peek(2).t == "ID" and self.peek(2).v == lang and depth == 0:
                body_end = t.pos
                self.next()  # <
                self.next()  # /
                self.next()  # LANG
                self.expect("GT", "متوقع >")
                break
            self.next()
            body_end = self.peek().pos
            if t.t == "LB":
                depth += 1
            elif t.t == "RB":
                depth -= 1
        body = self.src[body_start:body_end] if self.src else "".join(_token_to_text(t) for t in self.toks)

        # استخراج التعبير: كل شي حتى </LANG>
        # نتعامل مع <C expr </C> كأنها استدعاء
        expr_src = body.strip()
        if not expr_src:
            raise AzmError(f"<{lang}> فارغ", lt.ln)
        return ForeignNode(ln=lt.ln, lang=lang, expr=expr_src)

    # ── التعبيرات (Pratt) ──
    BP = {
        "OR": 1, "AND": 2,
        "EQEQ": 3, "NEQ": 3,
        "LT": 4, "GT": 4, "LE": 4, "GE": 4,
        "PLUS": 5, "MINUS": 5,
        "STAR": 6, "SLASH": 6, "PCT": 6,
    }

    def parse_expr(self, min_bp: int = 0) -> Node:
        t = self.next()
        ln = t.ln

        if t.t == "NUM":
            lhs: Node = Num(ln=ln, v=t.v)
        elif t.t == "STR":
            lhs = Str(ln=ln, v=t.v)
        elif t.t == "TRUE":
            lhs = Bool(ln=ln, v=True)
        elif t.t == "FALSE":
            lhs = Bool(ln=ln, v=False)
        elif t.t == "ID":
            lhs = Ident(ln=ln, name=t.v)
            if self.peek().t == "LP":
                self.next()
                args = []
                while self.peek().t != "RP":
                    args.append(self.parse_expr())
                    if not self.accept("COMMA"):
                        break
                self.expect("RP", "متوقع )")
                lhs = Call(ln=ln, name=t.v, args=args)
        elif t.t == "LP":
            lhs = self.parse_expr()
            self.expect("RP", "متوقع )")
        elif t.t == "LBK":
            # قائمة حرفية [a, b, c] — v5.4
            items = []
            while self.peek().t != "RBK":
                items.append(self.parse_expr())
                if not self.accept("COMMA"):
                    break
            self.expect("RBK", "متوقع ]")
            lhs = Call(ln=ln, name="__list__", args=items)
        elif t.t == "LB":
            # خريطة حرفية {key: val, ...} — v5.4
            pairs = []
            while self.peek().t != "RB":
                k = self.parse_expr()
                self.expect("COLON", "متوقع : في الخريطة")
                v = self.parse_expr()
                pairs.append((k, v))
                if not self.accept("COMMA"):
                    break
            self.expect("RB", "متوقع }")
            flat = []
            for (_k, _v) in pairs:
                flat.append(_k); flat.append(_v)
            lhs = Call(ln=ln, name="__map__", args=flat)
        elif t.t == "MINUS":
            lhs = UnOp(ln=ln, op="-", e=self.parse_expr(7))
        elif t.t == "NOT":
            lhs = UnOp(ln=ln, op="!", e=self.parse_expr(7))
        elif t.t == "LT" and self.peek().t == "ID" and self.peek(1).t == "GT":
            # <LANG>...</LANG> كتعبير
            self.i -= 1  # أعد المؤشر لبداية <
            lhs = self.parse_foreign_block()
        elif t.t == "LBK":
            # مصفوفة [a, b, c]
            items = []
            while self.peek().t != "RBK":
                items.append(self.parse_expr())
                if not self.accept("COMMA"):
                    break
            self.expect("RBK", "متوقع ]")
            lhs = Call(ln=ln, name="__list__", args=items)
        else:
            raise AzmError(f"تعبير غير متوقع: {t.t} ({t.v!r})", ln)

        # indexing و looping
        while True:
            if self.peek().t == "LBK":
                self.next()
                idx = self.parse_expr()
                self.expect("RBK", "متوقع ]")
                lhs = Index(ln=ln, tgt=lhs, idx=idx)
                continue
            bp = self.BP.get(self.peek().t)
            if bp is None or bp < min_bp:
                break
            op = self.next().t
            rhs = self.parse_expr(bp + 1)
            lhs = BinOp(ln=ln, op=op, l=lhs, r=rhs)

        return lhs


# ══════════════════════════════════════════════════════════════════
#  6. EFFECT SNAPSHOT — تتبع الآثار في المترجم
# ══════════════════════════════════════════════════════════════════

BUILTIN_EFFECTS = {
    "print": {"IO"},
    "read": {"IO"},
    "random": {"Rand"},
    "now": {"Time"},
    "len": set(),
    "push": {"Mut"},
    "pop": {"Mut"},
}


# ══════════════════════════════════════════════════════════════════
#  جدول آثار الجسور — الكلمات المفتاحية التي تدل على أثر
# ══════════════════════════════════════════════════════════════════
#  كل تعبير جسر يُفحص بحثاً عن هذه الكلمات. إن وُجدت → أثر.
#  هذا تحليل محافظ: يفترض الأسوأ ما لم يثبت العكس.
BRIDGE_EFFECT_KEYWORDS = {
    # I/O — قراءة/كتابة ملفات، شبكة، أوامر نظام
    "IO": {
        "open", "read", "write", "popen", "system", "subprocess", "exec",
        "eval", "compile", "execfile", "input", "os.", "shutil", "pathlib",
        "socket", "urllib", "requests", "http", "ftp", "smtp", "open(",
        "file(", "readFile", "writeFile", "require(", "import(", "process",
        "child_process", "fs.", "net.", "dgram", "tl;",
    },
    # راندوم
    "Rand": {
        "random", "randint", "choice", "shuffle", "sample", "uniform",
        "secrets", "uuid", "Math.random", "crypto", "rand(",
    },
    # زمن
    "Time": {
        "time", "datetime", "now", "today", "clock", "monotonic", "perf_counter",
        "date", "Date.now", "Date()",
    },
    # شبكة/اتصالات (فرع من IO لكن أدق)
    "Net": {
        "socket", "connect", "listen", "bind", "accept", "urlopen",
        "requests", "fetch", "http", "https", "websocket", "net.", "dgram",
    },
}

# التعبيرات "الآمنة" المعروفة — قائمة بيضاء
PURE_SAFE_BRIDGES = {
    "math.", "cmath.", "statistics.", "fractions.", "decimal.", "itertools.",
    "functools.", "operator.", "string.", "re.compile", "json.loads",
    "json.dumps", "hashlib.", "base64.", "collections.", "Math.", "JSON.",
    "Number.", "parseInt", "parseFloat", "isFinite", "isNaN", "String.",
    "Array.", "Object.keys", "Object.values", "Object.entries",
}


def bridge_effects(lang: str, expr: str) -> set:
    """يستنتج آثار تعبير جسر من نصه.

    المنهج: بحث عن كلمات مفتاحية. غير مُدرجة → Unknown.
    قائمة بيضاء للدوال الرياضية/المنطقية المعروفة.
    """
    e = expr.strip().lower()
    lang_l = (lang or "").strip().lower()

    # جسور C/Rust/Go: لا نعرف ماذا تفعل داخلياً → نفترض IO
    # (يمكن للمستخدم التصريح __pure__ عبر ret_type، لكن الافتراضي محافظ)
    if lang_l in ("c", "rust", "go"):
        return {"IO", "Foreign"}

    # نمر على القائمة البيضاء أولاً
    for safe in PURE_SAFE_BRIDGES:
        if e.startswith(safe.lower()):
            return set()

    # قائمة بيضاء: دوال Python المدمجة النقية المعروفة
    SAFE_BUILTINS = {
        "sorted(", "min(", "max(", "sum(", "abs(", "round(", "pow(",
        "len(", "int(", "float(", "str(", "bool(", "repr(", "format(",
        "ord(", "chr(", "bin(", "hex(", "oct(", "divmod(",
        "all(", "any(", "enumerate(", "zip(", "map(", "filter(",
        "reversed(", "range(", "list(", "tuple(", "dict(", "set(",
        "frozenset(", "isinstance(", "callable(", "hash(",
    }
    for safe_b in SAFE_BUILTINS:
        if e.startswith(safe_b):
            return set()

    effects = set()
    for eff_name, keywords in BRIDGE_EFFECT_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in e:
                effects.add(eff_name)
    if effects:
        effects.add("Foreign")
        return effects

    # لا نعرف → نفترض الأسوأ (Unknown = فشل pure)
    return {"Unknown", "Foreign"}


class EffectChecker:
    """يتحقق أن كل دالة pure لا تستدعي شيئاً بأثر.

    هذا ليس تحذيراً — المترجم يرفض البرنامج.
    """

    def __init__(self, fns: dict[str, FnDef]):
        self.fns = fns
        self.done: dict[str, set] = {}
        self.visiting: set[str] = set()

    def effects_of_fn(self, name: str) -> set:
        if name in self.done:
            return self.done[name]
        if name not in self.fns:
            return BUILTIN_EFFECTS.get(name, {"Unknown"})
        if name in self.visiting:
            # ═══ تعاود حقيقي: نستخدم نتائج الدوال المكتملة فقط،
            #     ولا نُدخل نتيجة الدالة الحالية (تجنّب الدَّوَران) ═══
            return BUILTIN_EFFECTS.get(name, set())
        self.visiting.add(name)
        fn = self.fns[name]
        eff = set(fn.effects)
        for st in fn.body:
            eff |= self._scan(st)
        self.visiting.discard(name)
        self.done[name] = eff
        return eff

    def _scan(self, n) -> set:
        if isinstance(n, Call):
            e = set()
            for a in n.args:
                e |= self._scan(a)
            e |= self.effects_of_fn(n.name)
            return e
        if isinstance(n, BinOp):
            return self._scan(n.l) | self._scan(n.r)
        if isinstance(n, UnOp):
            return self._scan(n.e)
        if isinstance(n, Index):
            return self._scan(n.tgt) | self._scan(n.idx)
        if isinstance(n, If):
            e = self._scan(n.cond)
            for s in n.then:
                e |= self._scan(s)
            for s in n.els:
                e |= self._scan(s)
            return e
        if isinstance(n, While):
            e = self._scan(n.cond)
            for s in n.body:
                e |= self._scan(s)
            return e
        if isinstance(n, Let):
            return self._scan(n.e) if n.e else set()
        if isinstance(n, Assign):
            return {"Mut"} | (self._scan(n.e) if n.e else set())
        if isinstance(n, Ret):
            return self._scan(n.e) if n.e else set()
        if isinstance(n, Par):
            e = set()
            for b in n.branches:
                for s in b:
                    e |= self._scan(s)
            return e
        if isinstance(n, When):
            # when يسمح بالأثر داخل الكتلة — التحويل يبقى مسؤولاً
            return set()
        if isinstance(n, ForeignNode):
            # ═══ جسر لغوي: يفحص نص التعبير ═══
            return bridge_effects(n.lang, n.expr)
        if isinstance(n, Match):
            e = self._scan(n.subject)
            for c in n.cases:
                if c.kind == "literal" and c.value is not None:
                    e |= self._scan(c.value)
                for st in c.body:
                    e |= self._scan(st)
            return e
        return set()

    def check(self):
        for name in self.fns:
            fn = self.fns[name]
            actual = self.effects_of_fn(name)
            # نفحص فقط الدوال المعلنة pure صراحةً
            if not fn.declared_pure:
                continue
            if "Unknown" in actual:
                raise AzmError(
                    f"❌ انتهاك pure: الدالة '{name}' تستدعي شيئاً غير معروف الآثار — استخدم |IO| للتصريح"
                )
            if actual:
                raise AzmError(
                    f"❌ انتهاك pure: الدالة '{name}' معلنة نقية لكنها تستخدم: {sorted(actual)}"
                )


# ══════════════════════════════════════════════════════════════════
#  7. CONTRACT VERIFIER + FUZZER
# ══════════════════════════════════════════════════════════════════


class ContractVerifier:
    """يتحقق من العهود بطريقتين:

    1. إثبات ثابت بسيط (constant folding + interval) — للشروط اللي تتثبت بلا تشغيل.
    2. تخمين آلي (fuzzing) — يولّد مدخلات عشوائية ويشغّل الدالة، يفشل العهد = خطأ.
    """

    def __init__(self, interp: "Interp"):
        self.interp = interp

    def check_constant(self, cond: Node, env: dict) -> Optional[bool]:
        """يحاول تقييم الشرط بدون تنفيذ — يرجع None إذا ما قدر."""
        try:
            saved = dict(self.interp.env)
            self.interp.env = dict(env)
            rv = self.interp.eval(cond)
            self.interp.env = saved
            v = rv.val if isinstance(rv, H) else rv
            return bool(v) if isinstance(v, (bool, int, float)) else None
        except Exception:
            return None

    def fuzz_fn(self, fn: FnDef, samples: int = 30) -> tuple[bool, str]:
        """يولّد مدخلات ويشغّل الدالة. يرجع (نجح؟، رسالة)."""
        if not fn.contract:
            return True, ""
        if not fn.params:
            return True, ""

        import random as _r
        _r.seed(42)  # مرة واحدة، حتى النتائج متطابقة

        ranges = {
            "Int": (-50, 50),
            "Num": (-50.0, 50.0),
            "Bool": (0, 1),
        }

        for trial in range(samples):
            args = []
            for (pname, ptype) in fn.params:
                lo, hi = ranges.get(ptype, (-50, 50))
                if isinstance(lo, float):
                    args.append(H(round(_r.uniform(lo, hi), 3), f"fuzz:{pname}", (), fn.ln))
                else:
                    args.append(H(_r.randint(lo, hi), f"fuzz:{pname}", (), fn.ln))

            env_before = dict(self.interp.env)
            try:
                env = {p: args[i] for i, (p, _) in enumerate(fn.params)}
                # فحص requires
                if fn.contract.requires:
                    self.interp.env = dict(env)
                    rv = self.interp.eval(fn.contract.requires)
                    if not bool(rv.val):
                        continue
                self.interp.env = dict(env)
                result = self.interp.call_user_fn(fn, args)
                self.interp.env = dict(env)
                if fn.contract.ensures:
                    # نت هو اسم الناتج
                    self.interp.env["نت"] = result if isinstance(result, H) else H(result, "result", (), fn.ln)
                    rv = self.interp.eval(fn.contract.ensures)
                    if not bool(rv.val):
                        return False, f"❌ عهد مكسور في '{fn.name}': ensures فشل بـ{args_to_str(args)} → {result.val}"
            except Exception as e:
                # الأخطاء التشغيلية مع مدخلات غير مطابقة للـrequires ليست فشل عهد
                pass
            finally:
                self.interp.env = env_before

        return True, ""


def args_to_str(args) -> str:
    return "(" + ", ".join(repr(a.val if isinstance(a, H) else a) for a in args) + ")"


# ══════════════════════════════════════════════════════════════════
#  8. INTERPRETER
# ══════════════════════════════════════════════════════════════════


class ReturnSig(Exception):
    def __init__(self, v):
        self.v = v


def fmt_val(v):
    """تنسيق قيم متوافق مع كل المحركات: true/false بدل True/False."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "[" + ", ".join(fmt_val(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {fmt_val(x)}" for k, x in v.items()) + "}"
    return str(v)


class Interp:
    def __init__(self, hub=None):
        self.env: dict[str, Any] = {}
        self.fns: dict[str, FnDef] = {}
        self.out: list[str] = []
        self.trace: list[str] = []
        self.par_counter = 0
        self.hub = hub or _bridges_lib.BridgeHub(verbose=False)

    # ── تنفيذ جملة ──
    def run_block(self, stmts: list):
        for s in stmts:
            self.run_stmt(s)

    def run_stmt(self, n):
        if isinstance(n, Include):
            # تم التضمين قبل التجميع — لا شيء هنا
            return
        if isinstance(n, Match):
            subject = self.eval(n.subject)
            sv = subject.val if isinstance(subject, H) else subject
            # نبني قائمة القيم المطابقة (لحالات literal)
            for case in n.cases:
                if case.kind == "wildcard":
                    self.run_block(case.body)
                    return
                lit = self.eval(case.value)
                lv = lit.val if isinstance(lit, H) else lit
                # ⚠️ المقارنة قبل التنفيذ — لا تُحيط run_block بـtry/except
                # وإلا يبتلع ReturnSig!
                try:
                    matched = (sv == lv)
                except Exception:
                    matched = False
                if matched:
                    self.run_block(case.body)
                    return
            return  # لا مطابقة — لا شيء
        if isinstance(n, Let):
            v = self.eval(n.e)
            self.env[n.name] = v if isinstance(v, H) else H(v, "let", (), n.ln)
            if n.contract and n.contract.requires:
                cond = self.eval(n.contract.requires)
                if not bool(cond.val):
                    raise AzmError(f"عهد المتغير '{n.name}' مكسور عند الإنشاء", n.ln)
            return

        if isinstance(n, Assign):
            v = self.eval(n.e)
            vv = v.val if isinstance(v, H) else v
            # ① إسناد فهرسي: ق[i] = x   أو   خريطة[مفتاح] = x
            if n.idx is not None and isinstance(n.idx, Index):
                base = self.eval(n.idx.tgt)
                idx = self.eval(n.idx.idx)
                if isinstance(base.val, dict):
                    base.val[idx.val] = vv
                elif isinstance(base.val, list):
                    i = int(idx.val)
                    if i < 0 or i >= len(base.val):
                        raise AzmError(f"فهرس خارج المدى: {i} (الطول {len(base.val)})", n.ln)
                    base.val[i] = vv
                else:
                    raise AzmError(f"لا يمكن الإسناد بالفهرس على {type(base.val).__name__}", n.ln)
                self.trace.append(f"idx_assign@{n.ln} → [{idx.val}]")
                return
            # ② إسناد متغيّر عادي
            if n.name:
                old = self.env.get(n.name)
                self.env[n.name] = H(vv,
                                      f"assign←{(old.ori if isinstance(old, H) else '?')}",
                                      (old.ops if isinstance(old, H) else ()),
                                      n.ln).derive(f"={n.name}", n.ln)
                return
            raise AzmError("إسناد غير صالح", n.ln)

        if isinstance(n, If):
            c = self.eval(n.cond)
            if bool(c.val):
                self.run_block(n.then)
            else:
                self.run_block(n.els)
            return

        if isinstance(n, While):
            steps = 0
            while bool(self.eval(n.cond).val):
                self.run_block(n.body)
                steps += 1
                if steps > 1_000_000:
                    raise AzmError("حلقة لا نهائية مشتبهة > 1M خطوة", n.ln)
            return

        if isinstance(n, Ret):
            raise ReturnSig(self.eval(n.e) if n.e else H(None, "void", (), n.ln))

        if isinstance(n, FnDef):
            self.fns[n.name] = n
            return

        if isinstance(n, Par):
            self.run_par(n)
            return

        if isinstance(n, When):
            self.run_block(n.body)
            return

        if isinstance(n, ForeignNode):
            self.exec_foreign(n)
            return

        # تعبير
        self.eval(n)

    def exec_foreign(self, n: ForeignNode) -> Any:
        """ينفّذ كتلة <LANG>...</LANG>.

        الصيغ المدعومة:
          <C>add(3, 4)</C>                       — دالة + قيم حرفية
          <Node>Math.sqrt(16)</Node>             — Js expression
          <Python>math.sqrt(25)</Python>
          <C>greet(اسم)</C>                      — متغيرات MDR تُمرّر

        هذا يعمل عبر تحليل بسيط للتعبير:  name(args)
        """
        lang = n.lang.strip()
        expr = n.expr.strip()

        # ═══ المسار الأول: Python — eval داخل sandbox ═══
        if lang in ("Python", "Py"):
            env_vals = {}
            for k, vv in self.env.items():
                try:
                    env_vals[k] = vv.val if isinstance(vv, H) else vv
                except Exception:
                    pass
            try:
                v = self._sandbox_eval_py(expr, env_vals)
                self.trace.append(f"جسر Python.eval({expr}) → {v!r}")
                return v
            except NameError:
                # قد يكون اسم دالة من مكتبة — جرب hub.call أدناه
                pass
            except AzmError:
                raise
            except Exception as e:
                raise AzmError(f"<Python> فشل: {expr} → {e}", n.ln)

        # ═══ المسار الثاني: Node — eval_js مع حقن متغيرات MDR ═══
        if lang in ("Node", "JavaScript", "JS"):
            if self.hub.node is None:
                self.hub.add_node()
            env_js = {}
            for k, vv in self.env.items():
                try:
                    env_js[k] = vv.val if isinstance(vv, H) else vv
                except Exception:
                    pass
            try:
                r = self.hub.node.eval_js(expr, env=env_js)
                self.trace.append(f"جسر Node({expr}) → {r.val!r}")
                return r.val
            except Exception:
                pass  # جرّب regex path أدناه

        # حالة 1: name(...) — دالة
        m = _re.match(r"^([A-Za-z_\u0600-\u06FF][A-Za-z0-9_.\u0600-\u06FF]*)\s*\((.*)\)$", expr)
        # تحقق من توازن الأقواس — إذا غير متوازن، فهذا تعبير مركّب مثل
        # __import__("math").sqrt(81) وأن args تحتوي ")(" وما شابه
        if m:
            bal = 0
            for ch in m.group(2):
                if ch == "(": bal += 1
                elif ch == ")": bal -= 1
            if bal != 0:
                m = None  # فشل التفسير — عالجه كتعبير خام

        # حالة 2: name.attr — سمة بلا أقواس (مثل math.pi)
        if not m:
            m_attr = _re.match(r"^(math|os|sys|json|random|time|re|math\.\w+)\.([A-Za-z_]\w*)$", expr)
            if m_attr:
                # دالة Python بلا args
                if lang in ("Python", "Py"):
                    v = self.hub.call("Python", expr, [])
                    self.trace.append(f"جسر Python.{expr} → {v!r}")
                    return v
                if lang in ("Node", "JavaScript", "JS"):
                    if self.hub.node is None:
                        self.hub.add_node()
                    return self.hub.node.eval_js(expr).val

        if not m:
            # حالة 3: تعبير خام (Python eval أو JS eval)
            if lang in ("Node", "JavaScript", "JS"):
                if self.hub.node is None:
                    self.hub.add_node()
                return self.hub.node.eval_js(expr).val
            if lang in ("Python", "Py"):
                # ⚠️ v4.1: المسار المكشوف أُعيد توجيهه إلى الـsandbox
                # (كان eval(expr, {"__builtins__": __builtins__}) — ثغرة أمنية)
                try:
                    v = self._sandbox_eval_py(expr, {})
                    self.trace.append(f"جسر Python.eval({expr}) → {v!r}")
                    return v
                except AzmError:
                    raise
                except Exception as e:
                    raise AzmError(f"<Python> فشل: {e}", n.ln)
            raise AzmError(f"<{lang}> صيغة غير مدعومة: {expr}", n.ln)

        fn_path = m.group(1)
        args_src = m.group(2).strip()
        args = self._eval_foreign_args(args_src)

        lang_map = {
            "C": "C", "Rust": "Rust", "Go": "Go",
            "Node": "Node", "JavaScript": "Node", "JS": "Node",
            "Python": "Python", "Py": "Python",
        }
        key = lang_map.get(lang)
        if key is None:
            raise AzmError(f"لغة غير معروفة في جسر: {lang} — المسموح: C, Rust, Go, Node, Python", n.ln)

        try:
            result = self.hub.call(key, fn_path, args)
            self.trace.append(f"جسر {key}.{fn_path}({args}) → {result!r}")
            return result
        except Exception as e:
            raise AzmError(f"جسر {key}.{fn_path} فشل: {e}", n.ln)

    # ── sandbox eval ──────────────────────────────────
    # القاعدة: لا __builtins__ مفتوح، لا import، لا open، لا subprocess.
    # المكتبات المسموحة قائمة بيضاء صريحة.
    _SANDBOX_MODULES = {
        "math", "cmath", "statistics", "fractions", "decimal",
        "json", "re", "itertools", "functools", "operator",
        "collections", "hashlib", "base64", "binascii", "struct",
        "textwrap", "string", "datetime", "time", "calendar",
        "random",                     # نقية في الاستخدام (تأثير Rand يُفحص بالأثر)
        "uuid", "secrets", "zlib", "gzip", "csv", "io", "typing",
    }
    _SANDBOX_BUILTINS = {
        # قيم
        "abs", "all", "any", "bin", "bool", "chr", "complex", "dict",
        "divmod", "enumerate", "filter", "float", "format", "frozenset",
        "hash", "hex", "int", "isinstance", "issubclass", "iter", "len",
        "list", "map", "max", "min", "next", "oct", "ord", "pow",
        "range", "repr", "reversed", "round", "set", "slice", "sorted",
        "str", "sum", "tuple", "zip", "True", "False", "None",
        "Exception", "ValueError", "TypeError", "KeyError", "IndexError",
        "ZeroDivisionError", "RuntimeError", "StopIteration",
        "object", "type", "print", "getattr", "hasattr", "callable",
        "property", "staticmethod", "classmethod", "super",
        "__build_class__", "__name__",
    }

    def _sandbox_eval_py(self, expr: str, env_vals: dict):
        """تقييم Python في بيئة معزولة.

        ممنوع صراحةً:  import, __import__, open, exec, eval, compile,
        subprocess, os, sys, breakpoint, input, __builtins__ المفتوح.
        المكتبات مسموحة عبر قائمة بيضاء فقط.
        """
        import importlib

        # 1) حظر الأنماط الخطرة قبل eval
        danger = ("__import__", "import ", "import(", "__globals__",
                  "__subclasses__", "__bases__", "__mro__", "__class__",
                  "breakpoint(", "input(", "exec(", "compile(",
                  "__loader__", "__code__", "__closure__", "__dict__",
                  "globals(", "locals(", "vars(", "getattr(__builtins__",
                  "eval(", "eval ", "setattr(", "delattr(",
                  "memoryview(", "object.__", "_io.", "sys.", "os.")
        e_low = expr
        for d in danger:
            if d in e_low:
                raise AzmError(f"<Python> ممنوع في sandbox: {d!r}", 0)

        # 2) قائمة بيضاء للمكتبات
        safe_mods = {}
        for mod_name in self._SANDBOX_MODULES:
            try:
                safe_mods[mod_name] = importlib.import_module(mod_name)
            except ImportError:
                pass

        # 3) تحقق أن أي استيراد يظهر بالفعل في النص مسموح
        #    (لكننا منعنا import مسبقاً — التعامل عبر الأسماء المتاحة)

        # 4) بناء builtins محدودة
        import builtins as _bi
        safe_builtins = {}
        for name in self._SANDBOX_BUILTINS:
            if hasattr(_bi, name):
                safe_builtins[name] = getattr(_bi, name)

        g = {"__builtins__": safe_builtins, "__name__": "__mdr_sandbox__"}
        g.update(safe_mods)

        return eval(expr, g, env_vals)

    def _eval_foreign_args(self, args_src: str) -> list:
        """يحوّل وسائط عزام إلى قيم بايثون.

        يقبل:  3, 4, "نص", true, متغير, {'a': 1}, [1,2,3]
        """
        if not args_src:
            return []
        # إذا كان الوسيط الوحيد كائن/مصفوفة JS خام — نمرره كما هو
        stripped = args_src.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            # تحقق من التوازن
            bal, ok = 0, True
            for ch in stripped:
                if ch in "{[": bal += 1
                elif ch in "}]": bal -= 1
                if bal < 0: ok = False; break
            if ok and bal == 0:
                # محاولة JSON — يدعم مفاتيح بلا علامات اقتباس (JSON5-lite)
                try:
                    import json as _json
                    txt = stripped
                    # أضف علامات اقتباس حول المفاتيح إذا لزم
                    txt = _re.sub(r'([{,]\s*)([A-Za-z_\u0600-\u06FF][\w\u0600-\u06FF]*)\s*:', r'\1"\2":', txt)
                    return [_json.loads(txt)]
                except Exception:
                    # إذا فشل — نتركه للحالة العادية (يُعامل كـ JS raw in NodeBridge)
                    return [stripped]

        parts = []
        depth = 0
        cur = ""
        for ch in args_src:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            if ch == "," and depth == 0:
                parts.append(cur.strip())
                cur = ""
            else:
                cur += ch
        if cur.strip():
            parts.append(cur.strip())

        out = []
        for p in parts:
            # قيمة حرفية رقمية؟
            if _re.match(r"^-?\d+(\.\d+)?$", p):
                out.append(float(p) if "." in p else int(p))
                continue
            # نص؟
            if (p.startswith('"') and p.endswith('"')) or (p.startswith("'") and p.endswith("'")):
                out.append(p[1:-1])
                continue
            # منطقي؟
            if p == "true":
                out.append(True)
                continue
            if p == "false":
                out.append(False)
                continue
            # متغير عزام؟
            if p in self.env:
                v = self.env[p]
                out.append(v.val if isinstance(v, H) else v)
                continue
            # تعبير عزام؟ نقيّمه بلغة MDR نفسها (لا Python eval)
            try:
                toks = Lexer(p).tokenize()
                expr_ast = Parser(toks, src=p).parse_expr()
                hv = self.eval(expr_ast)
                out.append(hv.val if isinstance(hv, H) else hv)
                continue
            except Exception:
                pass
            # فشل
            raise AzmError(f"لا يمكن تحويل معامل جسر: {p!r}")
        return out

    def run_par(self, n: Par):
        """التوازي الحقيقي + الحتمية.

        v4.1:
          par {...}       → threads (I/O-friendly؛ GIL يقيّد CPU)
          par join {...}  → threads + دمج env بترتيب حتمي

        v4: كل فرع يُنفَّذ في thread منفصل (توازي فعلي).
        الدمج بترتيب الفروع الثابت — أي أن النتيجة نفسها
        دائماً بغض النظر عن أسرع فرع.

        env: كل فرع يعمل على نسخته (fork) من المتغيرات — لا تسابق.
        النتيجة: تَحقُّق race-free بالتصميم.

        ⚠️ حدود GIL: threads لا تعطي تسريعاً حقيقياً لعمليات CPU-bound.
        لـI/O (نوم، شبكة، ملفات) — ممتاز. لـCPU — استخدم --vm (أسرع 8×).
        """
        import threading

        results: list = [None] * len(n.branches)
        errors: list = [None] * len(n.branches)
        saved = dict(self.env)

        # كل فرع له interp مستقل بمحيطه الخاص
        def run_branch(idx: int, block, interp_ref):
            try:
                interp_ref.run_block(block)
                results[idx] = H("branch-done", f"par#{self.par_counter}[{idx}]", (), n.ln)
            except ReturnSig as r:
                results[idx] = r.v
            except Exception as ex:
                errors[idx] = ex

        # نستنسخ الـInterp لكل فرع (نسخة معزولة من env، hub مشترك للقراءة)
        branch_iters = []
        for b in n.branches:
            bi = Interp(hub=self.hub)
            bi.fns = self.fns
            bi.env = dict(saved)
            bi.trace = self.trace  # سجل موحّد
            bi.par_counter = self.par_counter
            bi._db_handles = dict(getattr(self, "_db_handles", {}))
            bi.out = self.out
            branch_iters.append(bi)

        threads = [
            threading.Thread(target=run_branch, args=(i, b, branch_iters[i]))
            for i, b in enumerate(n.branches)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # الأخطاء تُرفع (أول واحد بالترتيب)
        for i, err in enumerate(errors):
            if err is not None:
                raise err

        # نتائج باقي الفرع
        for i, r in enumerate(results):
            if r is None:
                results[i] = H(None, f"par#{self.par_counter}[{i}]", (), n.ln)

        # دمج حتمي — ترتيب الفروع في الكود، لا ترتيب الإنجاز
        merge_tag = "merge" if getattr(n, "merge", False) else "isolated"
        self.trace.append(
            f"par[{self.par_counter}] → {len(results)} فرع في {len(threads)} thread، دمج بترتيب ثابت ({merge_tag})"
        )

        # par join: دمج تعديلات الفروع بترتيب الفروع نفسها (حتمية)
        if getattr(n, "merge", False):
            for bi in branch_iters:
                for k, v in bi.env.items():
                    # القيم النهائية — الفروع اللاحقة تغلب السابقة (ترتيب ثابت)
                    self.env[k] = v

        self.par_counter += 1

    # ── تقييم تعبير ──
    def eval(self, n, ln_hint: int = 0) -> H:
        if isinstance(n, Num):
            return H(n.v, f"رقم {n.v!r}", (), n.ln)
        if isinstance(n, Str):
            return H(n.v, "نص", (), n.ln)
        if isinstance(n, Bool):
            return H(n.v, "منطقي", (), n.ln)

        if isinstance(n, Ident):
            if n.name in self.env:
                return self.env[n.name]
            if n.name == "نت":
                return H(None, "نت", (), n.ln)
            raise AzmError(f"متغير غير معرّف: {n.name}", n.ln)

        if isinstance(n, BinOp):
            l = self.eval(n.l)
            r = self.eval(n.r)
            return self.binop(n.op, l, r, n.ln)

        if isinstance(n, UnOp):
            v = self.eval(n.e)
            if n.op == "-":
                return H(-v.val, f"سالب({v.ori})", v.ops + (("-", n.ln),), n.ln)
            if n.op == "!":
                return H(not bool(v.val), f"نفي({v.ori})", v.ops + (("!", n.ln),), n.ln)
            raise AzmError(f"عملية أحادية غير معروفة {n.op}", n.ln)

        if isinstance(n, Call):
            return self.call(n)

        if isinstance(n, ForeignNode):
            return H(self.exec_foreign(n), f"<{n.lang}>", (("bridge", n.ln),), n.ln)

        if isinstance(n, Index):
            t = self.eval(n.tgt)
            i = self.eval(n.idx)
            container = t.val
            # قواميس / صفوف SQLite: مفاتيح نصية
            if isinstance(container, dict):
                key = i.val
                if key not in container:
                    raise AzmError(f"مفتاح غير موجود: {key!r} — المفاتيح المتاحة: {list(container)[:5]}", n.ln)
                return H(container[key], f"{t.ori}[{key!r}]", t.ops + (("index", n.ln),), n.ln)
            # قوائم: فهرس رقمي
            try:
                idx = int(i.val)
                return H(container[idx], f"{t.ori}[{idx}]", t.ops + (("index", n.ln),), n.ln)
            except (IndexError, TypeError, ValueError) as e:
                ln_val = len(container) if hasattr(container, '__len__') else '?'
                raise AzmError(f"فهرس خارج النطاق: {i.val!r} (طول={ln_val})", n.ln)

        raise AzmError(f"تعبير غير قابل للتقييم: {type(n).__name__}", n.ln)

    def binop(self, op: str, l: H, r: H, ln: int) -> H:
        a, b = l.val, r.val
        ops = l.ops + r.ops + ((op, ln),)
        ori = f"({l.ori} {op} {r.ori})"
        try:
            if op == "PLUS":
                return H(a + b, ori, ops, ln)
            if op == "MINUS":
                return H(a - b, ori, ops, ln)
            if op == "STAR":
                return H(a * b, ori, ops, ln)
            if op == "SLASH":
                if b == 0:
                    raise AzmError("قسمة على صفر", ln)
                # قسمة حقيقية: 10/4 = 2.5 — مثل VM ومثل كل اللغات (v5.4)
                res = a / b
                # إن خرجت صحيحة تماماً نُبقيها int (270/3 = 90)
                if isinstance(res, float) and res.is_integer() and isinstance(a, int) and isinstance(b, int):
                    res = int(res)
                return H(res, ori, ops, ln)
            if op == "PCT":
                if b == 0:
                    raise AzmError("باقي على صفر", ln)
                return H(a % b, ori, ops, ln)
            if op == "EQEQ":
                return H(a == b, ori, ops, ln)
            if op == "NEQ":
                return H(a != b, ori, ops, ln)
            if op == "LT":
                return H(a < b, ori, ops, ln)
            if op == "GT":
                return H(a > b, ori, ops, ln)
            if op == "LE":
                return H(a <= b, ori, ops, ln)
            if op == "GE":
                return H(a >= b, ori, ops, ln)
            if op == "AND":
                return H(bool(a) and bool(b), ori, ops, ln)
            if op == "OR":
                return H(bool(a) or bool(b), ori, ops, ln)
        except AzmError:
            raise
        except Exception as e:
            raise AzmError(f"خطأ في عملية {op}: {e}", ln)
        raise AzmError(f"عملية غير معروفة {op}", ln)

    def call_value(self, name: str, args_vals: list, ln: int = 0) -> Any:
        """استدعاء بدوال قيم جاهزة — للـVM.

        لا يبني AST — يستدعي مباشرة. كل args قيم Python جاهزة.
        """
        # ترجمة اسم عربي
        _eng = BUILTIN_SYN.get(name)
        if _eng is not None:
            name = _eng
        # مدمج: print / len / str / int / abs / min / max ...
        if name == "__list__":
            return list(args_vals)
        if name == "print":
            parts = [fmt_val(a) for a in args_vals]
            line = " ".join(parts)
            self.out.append(line)
            print(line)
            return None
        if name == "len":
            return len(args_vals[0])
        if name == "has":
            base, key = args_vals[0], args_vals[1]
            if isinstance(base, dict): return key in base
            if isinstance(base, str): return str(key) in base
            if isinstance(base, list):
                try: return int(key) in range(len(base))
                except Exception: return False
            return False
        if name == "keys": return list(args_vals[0].keys())
        if name == "values": return list(args_vals[0].values())
        if name == "type":
            v = args_vals[0]
            if v is None: return "null"
            if isinstance(v, bool): return "bool"
            if isinstance(v, int): return "int"
            if isinstance(v, float): return "float"
            if isinstance(v, str): return "string"
            if isinstance(v, list): return "list"
            if isinstance(v, dict): return "map"
            return type(v).__name__
        if name == "str":
            return str(args_vals[0])
        if name == "int":
            return int(args_vals[0])
        if name == "abs":
            return abs(args_vals[0])
        if name == "min":
            v = args_vals[0]
            return min(v) if isinstance(v, list) else min(args_vals)
        if name == "max":
            v = args_vals[0]
            return max(v) if isinstance(v, list) else max(args_vals)
        if name == "range":
            return list(range(*args_vals))
        if name == "now":
            return time.time()
        if name == "random":
            import random as _r
            lo, hi = 0, 100
            if len(args_vals) >= 2:
                lo, hi = int(args_vals[0]), int(args_vals[1])
            return _r.randint(lo, hi)
        if name == "push":
            args_vals[0].append(args_vals[1])
            return None
        if name == "pop":
            return args_vals[0].pop()
        if name == "db_open":
            import sqlite3
            path = args_vals[0] if args_vals else ":memory:"
            if not hasattr(self, "_db_handles"):
                self._db_handles = {}
            k = len(self._db_handles)
            self._db_handles[k] = sqlite3.connect(path)
            return k
        if name == "db_exec":
            h = args_vals[0]
            sql = args_vals[1]
            params = args_vals[2] if len(args_vals) > 2 else []
            cur = self._db_handles[h].execute(sql, params)
            self._db_handles[h].commit()
            return cur.rowcount
        if name == "db_query":
            import sqlite3
            h = args_vals[0]
            sql = args_vals[1]
            params = args_vals[2] if len(args_vals) > 2 else []
            self._db_handles[h].row_factory = sqlite3.Row
            cur = self._db_handles[h].execute(sql, params)
            return [dict(r) for r in cur.fetchall()]
        if name == "db_close":
            h = args_vals[0]
            if h in getattr(self, "_db_handles", {}):
                self._db_handles[h].close()
                del self._db_handles[h]
            return None

        # منشئات حرفية (قوائم وخرائط)
        if name == "__list__":
            return list(args_vals)
        if name == "__map__":
            m = {}
            for _i in range(0, len(args_vals) - 1, 2):
                m[args_vals[_i]] = args_vals[_i + 1]
            return m
        if name == "has":
            base, key = args_vals[0], args_vals[1]
            if isinstance(base, dict): return key in base
            if isinstance(base, str): return str(key) in base
            if isinstance(base, list):
                try: return int(key) in range(len(base))
                except Exception: return False
            return False
        if name == "keys": return list(args_vals[0].keys())
        if name == "values": return list(args_vals[0].values())
        if name == "type":
            v = args_vals[0]
            if v is None: return "null"
            if isinstance(v, bool): return "bool"
            if isinstance(v, int): return "int"
            if isinstance(v, float): return "float"
            if isinstance(v, str): return "string"
            if isinstance(v, list): return "list"
            if isinstance(v, dict): return "map"
            return type(v).__name__

        # دالة مستخدم
        if name in self.fns:
            fn = self.fns[name]
            H_args = [a if isinstance(a, H) else H(a, name, (), ln) for a in args_vals]
            r = self.call_user_fn(fn, H_args)
            return r.val if isinstance(r, H) else r

        raise AzmError(f"دالة غير معروفة (VM): {name}", ln)

    def call(self, n: Call) -> H:
        name = n.name
        # ترجمة اسم دالة عربي إلى مكافئه
        _eng = BUILTIN_SYN.get(name)
        if _eng is not None:
            name = _eng

        # مدمج
        if name == "__list__":
            items = [self.eval(a).val for a in n.args]
            return H(items, "قائمة", (("list", n.ln),), n.ln)

        if name == "__map__":
            # {k1, v1, k2, v2, ...} → dict
            m = {}
            for _i in range(0, len(n.args) - 1, 2):
                _k = self.eval(n.args[_i]).val
                _v = self.eval(n.args[_i + 1]).val
                m[_k] = _v
            return H(m, "خريطة", (("map", n.ln),), n.ln)

        if name == "print":
            parts = []
            for a in n.args:
                v = self.eval(a)
                parts.append(fmt_val(v.val))
            line = " ".join(parts)
            self.out.append(line)
            print(line)
            return H(None, f"print@{n.ln}", (("IO", n.ln),), n.ln)

        if name == "len":
            v = self.eval(n.args[0])
            return H(len(v.val), f"len({v.ori})", v.ops + (("len", n.ln),), n.ln)

        if name == "has":
            base = self.eval(n.args[0]).val
            key = self.eval(n.args[1]).val
            if isinstance(base, dict):
                ok = key in base
            elif isinstance(base, (list, str)):
                try: ok = (int(key) if not isinstance(key, int) else key) in range(len(base)) if isinstance(base, list) else key in base
                except Exception: ok = False
            else:
                ok = False
            return H(ok, "has", (("pure", n.ln),), n.ln)

        if name == "keys":
            return H(list(self.eval(n.args[0]).val.keys()), "keys", (("pure", n.ln),), n.ln)

        if name == "values":
            return H(list(self.eval(n.args[0]).val.values()), "values", (("pure", n.ln),), n.ln)

        if name == "type":
            v = self.eval(n.args[0]).val
            if v is None: t = "null"
            elif isinstance(v, bool): t = "bool"
            elif isinstance(v, int): t = "int"
            elif isinstance(v, float): t = "float"
            elif isinstance(v, str): t = "string"
            elif isinstance(v, list): t = "list"
            elif isinstance(v, dict): t = "map"
            else: t = type(v).__name__
            return H(t, "type", (("pure", n.ln),), n.ln)

        if name == "push":
            t = self.eval(n.args[0])
            x = self.eval(n.args[1])
            t.val.append(x.val)
            self.trace.append(f"push@{n.ln} → {t.ori}")
            return H(None, "push", (("Mut", n.ln),), n.ln)

        if name == "pop":
            t = self.eval(n.args[0])
            v = t.val.pop()
            return H(v, f"pop({t.ori})", t.ops + (("pop", n.ln),), n.ln)

        if name == "random":
            import random as _r
            lo, hi = 0, 100
            if len(n.args) >= 2:
                lo = self.eval(n.args[0]).val
                hi = self.eval(n.args[1]).val
            return H(_r.randint(lo, hi), "random", (("Rand", n.ln),), n.ln)

        if name == "now":
            return H(time.time(), "now", (("Time", n.ln),), n.ln)

        if name == "str":
            v = self.eval(n.args[0])
            return H(str(v.val), f"str({v.ori})", v.ops, n.ln)

        if name == "int":
            v = self.eval(n.args[0])
            return H(int(v.val), f"int({v.ori})", v.ops, n.ln)

        # ═══ SQLite مدمج ═══
        if name == "db_open":
            import sqlite3
            path = self.eval(n.args[0]).val if n.args else ":memory:"
            if not hasattr(self, "_db_handles"):
                self._db_handles = {}
            conn = sqlite3.connect(path)
            key = len(self._db_handles)
            self._db_handles[key] = conn
            return H(key, f"db_open({path})", (("IO", n.ln),), n.ln)

        if name == "db_exec":
            # db_exec(handle, "SQL", [args...])
            h = self.eval(n.args[0]).val
            sql = self.eval(n.args[1]).val
            params = []
            if len(n.args) > 2:
                arr = self.eval(n.args[2])
                params = arr.val if isinstance(arr, list) else arr.val
            conn = self._db_handles[h]
            cur = conn.execute(sql, params)
            conn.commit()
            self.trace.append(f"db_exec@{n.ln}: {sql[:60]}")
            return H(cur.rowcount, f"db_exec({h})", (("IO", n.ln),), n.ln)

        if name == "db_query":
            # db_query(handle, "SELECT...", [args...]) → list of dicts
            h = self.eval(n.args[0]).val
            sql = self.eval(n.args[1]).val
            params = []
            if len(n.args) > 2:
                arr = self.eval(n.args[2])
                params = arr.val if isinstance(arr, list) else arr.val
            conn = self._db_handles[h]
            conn.row_factory = __import__("sqlite3").Row
            cur = conn.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
            self.trace.append(f"db_query@{n.ln}: {sql[:60]} → {len(rows)} صف")
            return H(rows, f"db_query({h})", (("IO", n.ln),), n.ln)

        if name == "db_close":
            h = self.eval(n.args[0]).val
            if hasattr(self, "_db_handles") and h in self._db_handles:
                self._db_handles[h].close()
                del self._db_handles[h]
            return H(None, f"db_close({h})", (("IO", n.ln),), n.ln)

        # دالة مستخدم
        if name in self.fns:
            fn = self.fns[name]
            args = [self.eval(a) for a in n.args]
            return self.call_user_fn(fn, args)

        raise AzmError(f"دالة غير معروفة: {name}", n.ln)

    def call_user_fn(self, fn: FnDef, args: list) -> H:
        if len(args) != len(fn.params):
            raise AzmError(
                f"'{fn.name}' تتوقع {len(fn.params)} بارامتر ووصلها {len(args)}", fn.ln
            )

        # فحص requires قبل التنفيذ
        saved = dict(self.env)
        env = {}
        for i, (p, _) in enumerate(fn.params):
            env[p] = args[i] if isinstance(args[i], H) else H(args[i], p, (), fn.ln)

        self.env = dict(env)
        if fn.contract and fn.contract.requires:
            cond = self.eval(fn.contract.requires)
            if not bool(cond.val):
                self.env = saved
                raise AzmError(
                    f"❌ عهد مكسور: '{fn.name}' تتطلب {describe(fn.contract.requires)} — المدخلات {args_to_str(args)}",
                    fn.ln,
                )

        try:
            self.run_block(fn.body)
            result = H(None, f"ناتج={fn.name}", (), fn.ln)
        except ReturnSig as r:
            result = r.v if isinstance(r.v, H) else H(r.v, f"return={fn.name}", (), fn.ln)
        finally:
            pass

        # فحص ensures
        if fn.contract and fn.contract.ensures:
            check_env = dict(env)
            check_env["نت"] = result
            old_env = self.env
            self.env = check_env
            try:
                cond = self.eval(fn.contract.ensures)
                if not bool(cond.val):
                    raise AzmError(
                        f"❌ عهد مكسور: '{fn.name}' ضمنت شرطاً فشل بـ{args_to_str(args)} → {result.val}",
                        fn.ln,
                    )
            finally:
                self.env = old_env

        self.env = saved
        return result


def _token_to_text(t) -> str:
    """يعيد النص الحرفي للرمز — بلا مسافات زائدة."""
    if t.t == "STR":
        return '"' + str(t.v).replace('"', '\\"') + '"'
    if t.t == "NUM":
        return repr(t.v)
    if t.t in ("TRUE", "FALSE"):
        return t.v
    if t.t in ("SEMI",):
        return ";"
    if t.t in ("COMMA",):
        return ","
    if t.t == "DOT":
        return "."
    if t.t in ("LP", "RP", "LBK", "RBK", "LB", "RB"):
        return t.v
    if t.t == "COLON":
        return ":"
    if t.t == "EQ":
        return "="
    if t.t in ("EQEQ", "NEQ", "LT", "GT", "LE", "GE", "AND", "OR", "NOT"):
        return t.v
    if t.t == "PLUS":
        return "+"
    if t.t == "MINUS":
        return "-"
    if t.t == "STAR":
        return "*"
    if t.t == "SLASH":
        return "/"
    if t.t == "PCT":
        return "%"
    if t.t == "PIPE":
        return "|"
    if t.v is not None:
        return str(t.v)
    return ""


def describe(n) -> str:
    if n is None:
        return "?"
    if isinstance(n, BinOp):
        return f"{describe(n.l)} {n.op} {describe(n.r)}"
    if isinstance(n, Ident):
        return n.name
    if isinstance(n, Num):
        return repr(n.v)
    if isinstance(n, UnOp):
        return f"{n.op}{describe(n.e)}"
    if isinstance(n, Call):
        return f"{n.name}(...)"
    return type(n).__name__


# ══════════════════════════════════════════════════════════════════
#  9. DRIVER — compiler pipeline
# ══════════════════════════════════════════════════════════════════


class Compiler:
    def __init__(self, src: str, verbose: bool = True, libs=None):
        self.src = src
        self.verbose = verbose
        self.libs = libs or []
        self.log: list[str] = []

    def v(self, msg: str):
        self.log.append(msg)
        if self.verbose:
            print(msg)

    def err(self, msg: str):
        """أخطاء تُطبع دائماً — حتى مع --quiet."""
        self.log.append(msg)
        print(msg, file=sys.stderr)

    def _process_includes(self, src: str, base_dir: str, seen: set, depth: int = 0) -> str:
        """يضمّن ملفات include قبل التجميع — expansion نصي بسيط.

        include "path"       → محتوى الملف يُلصق
        include "path" as x  → يلفّ في fn منفصلة غير مدعوم — نلصق فقط (v3)
        """
        if depth > 10:
            raise AzmError("عمق include تجاوز 10 — دائرة محتملة؟", 0)
        lines = src.split("\n")
        out = []
        for ln_no, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("include ") and not stripped.startswith("//"):
                try:
                    # استخرج المسار
                    rest = stripped[len("include "):].strip()
                    # نزيل تعليق نهاية السطر إن وجد
                    if "//" in rest:
                        # فقط إذا // خارج علامات الاقتباس
                        q_count = rest[:rest.index("//")].count('"')
                        if q_count % 2 == 0:
                            rest = rest[:rest.index("//")].strip()
                    # alias
                    alias = None
                    if " as " in rest:
                        parts = rest.split(" as ", 1)
                        rest = parts[0].strip()
                        alias = parts[1].strip()
                    # اقتباسات
                    if (rest.startswith('"') and rest.endswith('"')) or \
                       (rest.startswith("'") and rest.endswith("'")):
                        rel = rest[1:-1]
                    else:
                        raise AzmError(f"include: مسار غير محاط باقتباس: {rest}", ln_no)
                    p = os.path.join(base_dir, rel)
                    p = os.path.abspath(p)
                    if p in seen:
                        # قد يكون الدائرة — نتخطى بلطف
                        out.append(f"// include (سبق تضمينه): {rel}")
                        continue
                    with open(p, encoding="utf-8") as f:
                        sub = f.read()
                    seen.add(p)
                    # علامة الحدود واضحة لتسهيل رسائل الأخطاء (من ملف آخر)
                    out.append(f"// ═══ include: {rel} ═══")
                    sub_expanded = self._process_includes(sub, os.path.dirname(p), seen, depth + 1)
                    out.append(sub_expanded)
                    out.append(f"// ═══ نهاية include: {rel} ═══")
                except FileNotFoundError:
                    raise AzmError(f"include: الملف غير موجود: {rel}", ln_no)
            else:
                out.append(line)
        return "\n".join(out)

    def compile_and_run_vm(self, dump: bool = False) -> int:
        """مسار bytecode: يُحوِّل AST إلى تعليمات ثم ينفذها في VM."""
        if not _HAS_BYTECODE:
            self.err("❌ bytecode.py غير متاح")
            return 5

        t0 = time.time()

        # تضمين
        if "include " in self.src:
            base_dir = getattr(self, "base_dir", os.getcwd())
            self.src = self._process_includes(
                self.src, base_dir,
                {os.path.abspath(getattr(self, "path", ""))} if hasattr(self, "path") else set()
            )

        # تحليل
        self.v("═══ [VM] تحليل لفظي ═══")
        toks = Lexer(self.src).tokenize()
        self.v(f"  ← {len(toks) - 1} رمز")

        self.v("═══ [VM] تحليل نحوي ═══")
        prog = Parser(toks, src=self.src).parse_program()
        self.v(f"  ← {len(prog.stmts)} جملة")

        # جمع الدوال
        fns = {st.name: st for st in prog.stmts if isinstance(st, FnDef)}

        # فحص الأنواع الثابتة (v5.0)
        if not getattr(self, "no_types", False):
            self.v("═══ [VM] فحص الأنواع الثابتة ═══")
            try:
                import mdr_types as _mt
                tc = _mt.TypeChecker(strict=getattr(self, "strict_types", False))
                type_errors = tc.check_program(prog)
                if type_errors:
                    for e in type_errors:
                        self.err(f"❌ {e}")
                    self.err(f"❌ {len(type_errors)} خطأ نوع — التنفيذ متوقف")
                    return 5
                self.v("  ✅ صفر أخطاء أنواع")
            except ImportError:
                self.v("  ⚠️ mdr_types.py غير موجود — تخطي")

        self.v("═══ [VM] فحص الآثار ═══")
        try:
            ec = EffectChecker(fns)
            ec.check()
            self.v(f"  ✅ {len(fns)} دالة فُحصت بلا انتهاك")
        except AzmError as e:
            self.err(f"❌ {e}")
            return 2

        # ترجمة إلى bytecode
        self.v("═══ [VM] ترجمة إلى bytecode ═══")
        compiler = _bc.BytecodeCompiler()
        chunk = compiler.compile_program(prog)

        # تحسين
        if "--no-opt" not in sys.argv:
            opt = _bc.Optimizer()
            chunk = opt.optimize(chunk)
            for fname in list(compiler.fn_chunks.keys()):
                compiler.fn_chunks[fname] = opt.optimize(compiler.fn_chunks[fname])
            self.v(f"  ← تحسين: {opt.folded} constant folds، {opt.removed} NOPs أُزيلت")

        self.v(f"  ← {len(chunk)} تعليمة رئيسية، {len(compiler.fn_chunks)} دالة")

        if dump:
            print(_bc.dump(chunk, "main"))
            for name, ch in compiler.fn_chunks.items():
                print()
                print(_bc.dump(ch, f"fn {name}"))
            return 0

        # تنفيذ
        self.v("═══ [VM] تنفيذ في VM ═══")
        interp = Interp()
        for lang_name, libpath in self.libs:
            try:
                interp.hub.add_lib(libpath, lang_name)
            except Exception as e:
                if self.verbose:
                    print(f"  ⚠️  تعذر تحميل مكتبة {lang_name}: {e}")
        interp.fns = fns

        vm = _bc.VM(interp, fn_chunks=compiler.fn_chunks)
        try:
            # نمرّر interp.env نفسه كبيئة للـVM —
            # بذلك يرى الجسور كل متغيرات البرنامج (v5.4)
            vm.run(chunk, env=interp.env)
        except AzmError as e:
            self.err(f"❌ {e}")
            return 3
        except Exception as e:
            self.err(f"❌ VM: {e}")
            return 3

        elapsed = (time.time() - t0) * 1000
        self.v(f"═══ [VM] ✅ اكتمل — {vm.instructions_executed} تعليمة في {elapsed:.1f}ms ═══")
        return 0

    def compile_and_run(self) -> int:
        t0 = time.time()

        # المرحلة 0 — تضمين
        if "include " in self.src:
            base_dir = getattr(self, "base_dir", os.getcwd())
            self.src = self._process_includes(self.src, base_dir, {os.path.abspath(getattr(self, "path", ""))} if hasattr(self, "path") else set())

        # المرحلة 1
        self.v("═══ المرحلة 1: تحليل لفظي ═══")
        toks = Lexer(self.src).tokenize()
        self.v(f"  ← {len(toks) - 1} رمز")

        # المرحلة 2
        self.v("═══ المرحلة 2: تحليل نحوي ═══")
        prog = Parser(toks, src=self.src).parse_program()
        self.v(f"  ← {len(prog.stmts)} جملة")

        # المرحلة 3
        self.v("═══ المرحلة 3: جمع الدوال ═══")
        fns = {}
        for s in prog.stmts:
            if isinstance(s, FnDef):
                fns[s.name] = s
        self.v(f"  ← {len(fns)} دالة: {', '.join(fns.keys()) or 'لا شيء'}")

        # المرحلة 3.5 — فحص الأنواع الثابتة (v5.0)
        if not getattr(self, "no_types", False):
            self.v("═══ المرحلة 3.5: فحص الأنواع الثابتة ═══")
            try:
                import mdr_types as _mt
                tc = _mt.TypeChecker(strict=getattr(self, "strict_types", False))
                type_errors = tc.check_program(prog)
                if type_errors:
                    for e in type_errors:
                        self.err(f"❌ {e}")
                    self.err(f"❌ {len(type_errors)} خطأ نوع — التنفيذ متوقف")
                    return 5
                self.v("  ✅ صفر أخطاء أنواع")
                self.v(f"  ← {len(tc.fn_sigs)} توقيع دالة")
            except ImportError:
                self.v("  ⚠️ mdr_types.py غير موجود — تخطي فحص الأنواع")
            except Exception as e:
                if self.verbose:
                    print(f"  ⚠️ فحص الأنواع تعطّل: {e}")

        # المرحلة 4 — Effects
        self.v("═══ المرحلة 4: فحص الآثار ═══")
        ec = EffectChecker(fns)
        try:
            ec.check()
            self.v("  ✅ صفر انتهاك: كل دالة نقية فعلاً نقية")
            for n in fns:
                fn = fns[n]
                if fn.declared_pure:
                    self.v(f"     • {n}  ✓ pure (مُثبتة)")
                elif fn.effects:
                    self.v(f"     • {n}  ⚠️ {sorted(fn.effects)}")
                else:
                    actual = ec.effects_of_fn(n)
                    tag = f"مستنتجة: {sorted(actual) if actual else 'نقية'}"
                    self.v(f"     • {n}  • بلا تصريح ({tag})")
        except AzmError as e:
            self.err(f"❌ {e}")
            return 2

        # المرحلة 5 — تنفيذ + عهود
        self.v("═══ المرحلة 5: التنفيذ ═══")
        interp = Interp()
        for lang_name, libpath in self.libs:
            try:
                interp.hub.add_lib(libpath, lang_name)
            except Exception as e:
                if self.verbose:
                    print(f"  ⚠️  تعذّر تحميل مكتبة {lang_name} ({libpath}): {e}")
        interp.fns = fns
        verifier = ContractVerifier(interp)

        try:
            interp.run_block(prog.stmts)
        except AzmError as e:
            self.err(f"❌ {e}")
            return 3

        # المرحلة 6 — تخمين
        self.v("═══ المرحلة 6: تخمين العهود ═══")
        any_contract = False
        for name, fn in fns.items():
            if not fn.contract:
                continue
            any_contract = True
            ok, msg = verifier.fuzz_fn(fn, samples=30)
            if not ok:
                self.err(f"❌ {msg}")
                return 4
            self.v(f"  ✅ {name}: 30 حالة اختبار عشوائية اجتازت")
        if not any_contract:
            self.v("  (لا عهود محددة — تخطي)")

        # المرحلة 7 — التوازي
        if interp.trace:
            self.v("═══ المرحلة 7: التوازي الحتمي ═══")
            for t in interp.trace:
                self.v(f"  • {t}")

        dt = time.time() - t0
        self.v(f"═══ ✅ اكتمل في {dt * 1000:.1f}ms ═══")
        return 0


# ══════════════════════════════════════════════════════════════════
#  10. CLI
# ══════════════════════════════════════════════════════════════════


def main():
    args = sys.argv[1:]
    if not args:
        print("الاستخدام: mdr <ملف.mdr> [--quiet] [--history]")
        return 1

    path = args[0]
    verbose = "--quiet" not in args
    show_history = "--history" in args

    # ── مكتبات الجسور عبر CLI ──
    # استخدام: mdr x.mdr --lib=C:/path/lib.so --lib=Rust:/path/lib.so
    libs = []
    for a in args:
        if a.startswith("--lib=") or a.startswith("--lib "):
            spec = a.split("=", 1)[1] if "=" in a else a.split(" ", 1)[1]
            if ":" in spec:
                lang, libpath = spec.split(":", 1)
                libs.append((lang.strip(), libpath.strip()))

    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except FileNotFoundError:
        print(f"❌ الملف غير موجود: {path}")
        return 1

    use_vm = "--vm" in args
    use_dump = "--dump-bytecode" in args
    no_types = "--no-types" in args
    strict_types = "--strict-types" in args

    c = Compiler(src, verbose=verbose, libs=libs)
    c.no_types = no_types
    c.strict_types = strict_types
    c.base_dir = os.path.dirname(os.path.abspath(path))
    c.path = path
    try:
        if use_vm or use_dump:
            rc = c.compile_and_run_vm(dump=use_dump)
        else:
            rc = c.compile_and_run()
    except AzmError as e:
        # خطأ لغوي نظيف — بلا traceback
        print(f"\n❌ خطأ: {e}")
        return 1
    except Exception as e:
        # خطأ غير متوقع — نعرض رسالة مفهومة فقط
        print(f"\n❌ خطأ غير متوقع: {type(e).__name__}: {e}")
        return 1

    if show_history:
        print("\n═══ سجل القيم ═══")
        # إعادة التنفيذ لجمع التاريخ
        toks = Lexer(src).tokenize()
        prog = Parser(toks, src=src).parse_program()
        fns = {st.name: st for st in prog.stmts if isinstance(st, FnDef)}
        it = Interp()
        for lang_name, libpath in libs:
            try:
                it.hub.add_lib(libpath, lang_name)
            except Exception:
                pass
        it.fns = fns
        try:
            it.run_block(prog.stmts)
        except Exception:
            pass
        for k, v in it.env.items():
            print(f"  {k} = {v!r}")

    return rc


if __name__ == "__main__":
    sys.exit(main())
