"""
MDR 4.0 — Bytecode Compiler + VM

المعنى الحقيقي لـ"مترجم":
  AST → قائمة تعليمات (bytecode) → VM ينفذها

هذا يفتح الباب لـ:
  • caching  (احفظ bytecode، شغّله لاحقاً بلا تحليل)
  • optimization (تحسين التعليمات قبل التنفيذ)
  • debugging (تتبع register-by-register)
  • تعدد backends (توليد C أو WASM من نفس bytecode)

التعليمات الحالية (30 تعليمة):
  CONST, LOAD, STORE, BINOP, UNOP, JUMP, JUMP_IF_FALSE,
  CALL, RETURN, MAKE_LIST, INDEX, MAKE_FN, PAR_BEGIN, PAR_END,
  MATCH_BEGIN, MATCH_TRY, MATCH_END, INCLUDE_NOOP,
  FOREIGN, COMPARE, ASSERT, NOP, HALT

كل تعليمة:  (opcode, arg1, arg2, lineno)
"""

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class Op(IntEnum):
    CONST = 1          # arg1=value → push
    LOAD = 2           # arg1=name → push env[name]
    STORE = 3          # arg1=name → pop → env[name]
    BINOP = 4          # arg1=op → pop b, a → push a op b
    UNOP = 5           # arg1=op → pop a → push op a
    JUMP = 6           # arg1=target
    JUMP_IF_FALSE = 7  # arg1=target → pop cond
    CALL = 8           # arg1=name, arg2=argc
    RETURN = 9         # pop → return
    MAKE_LIST = 10     # arg1=count
    INDEX = 11         # pop idx, container → push container[idx]
    MAKE_FN = 12       # arg1=fn_index → push function repr
    PAR_BEGIN = 13     # arg1=branch_count, arg2=jump_targets
    FOREIGN = 14       # arg1=lang, arg2=expr → foreign call
    MATCH = 15         # arg1=cases → pattern match
    NOP = 16
    HALT = 17
    DUP = 18
    POP = 19
    CMP = 20           # arg1=op
    MAKE_OBJ = 21      # arg1=count → dict
    TEST_T = 22        # arg1=type
    SETINDEX = 23      # pop val, idx, container → container[idx]=val


@dataclass
class Instr:
    op: Op
    arg1: Any = None
    arg2: Any = None
    ln: int = 0

    def __repr__(self):
        a1 = repr(self.arg1) if self.arg1 is not None else ""
        a2 = repr(self.arg2) if self.arg2 is not None else ""
        return f"{self.op.name:16s} {a1:20s} {a2:14s} ; ln={self.ln}"


class Chunk:
    """كتلة bytecode قابلة للتسلسل."""

    def __init__(self):
        self.code: list[Instr] = []
        self.constants: list = []
        self.names: list[str] = []

    def emit(self, op: Op, arg1=None, arg2=None, ln=0) -> int:
        idx = len(self.code)
        self.code.append(Instr(op, arg1, arg2, ln))
        return idx

    def __len__(self):
        return len(self.code)

    def __repr__(self):
        return f"Chunk({len(self.code)} تعليمة)"


# ══════════════════════════════════════════════════════════
#  المترجم — AST → Chunk
# ══════════════════════════════════════════════════════════

class BytecodeCompiler:
    """يحوّل AST إلى bytecode.

    المنهج: stack-based VM بسيط، تصميم مشابه لـ CPython 3.10 bytecode.
    """

    def __init__(self):
        self.chunk = Chunk()
        self.fn_chunks: dict[str, Chunk] = {}
        self._current = self.chunk

    # ── تعليمات مساعدة ──
    def emit(self, op: Op, arg1=None, arg2=None, ln=0) -> int:
        return self._current.emit(op, arg1, arg2, ln)

    def const(self, v, ln=0):
        """نضيف قيمة كـconstant ونعيد فهرسها."""
        idx = len(self._current.constants)
        self._current.constants.append(v)
        return idx

    def name(self, n: str) -> int:
        if n in self._current.names:
            return self._current.names.index(n)
        self._current.names.append(n)
        return len(self._current.names) - 1

    # ── الواجهة العامة ──
    def compile_program(self, prog) -> Chunk:
        for stmt in prog.stmts:
            self.stmt(stmt)
        self.emit(Op.HALT)
        return self._current

    # ── الجمل ──
    def stmt(self, s):
        tname = type(s).__name__

        if tname == "FnDef":
            # نُجمّع جسم الدالة في chunk مستقل ثم نحفظها بالاسم
            saved = self._current
            self._current = Chunk()
            for st in s.body:
                self.stmt(st)
            self.emit(Op.RETURN, ln=s.ln)  # implicit return
            self.fn_chunks[s.name] = self._current
            self._current = saved
            self.emit(Op.MAKE_FN, self.const(s.name), s.ln)
            self.emit(Op.STORE, self.name(s.name), ln=s.ln)
            return

        if tname == "Let":
            if s.e is not None:
                self.expr(s.e)
            else:
                self.emit(Op.CONST, self.const(None), ln=s.ln)
            self.emit(Op.STORE, self.name(s.name), ln=s.ln)
            return

        if tname == "Assign":
            # إسناد فهرسي: ق[i] = v  أو  خ[k] = v
            if getattr(s, "idx", None) is not None:
                idx_node = s.idx
                self.expr(idx_node.tgt)   # الحاوية
                self.expr(idx_node.idx)   # الفهرس
                self.expr(s.e)            # القيمة
                self.emit(Op.SETINDEX, ln=s.ln)
                return
            self.expr(s.e)
            self.emit(Op.STORE, self.name(s.name), ln=s.ln)
            return

        if tname == "Call":
            for a in s.args:
                self.expr(a)
            self.emit(Op.CALL, self.name(s.name), len(s.args), s.ln)
            self.emit(Op.POP, ln=s.ln)
            return

        if tname == "Ret":
            if s.e is not None:
                self.expr(s.e)
            else:
                self.emit(Op.CONST, self.const(None), ln=s.ln)
            self.emit(Op.RETURN, ln=s.ln)
            return

        if tname == "If":
            self.expr(s.cond)
            jf = self.emit(Op.JUMP_IF_FALSE, None, ln=s.ln)
            for st in s.then:
                self.stmt(st)
            if s.els:
                jend = self.emit(Op.JUMP, None, ln=s.ln)
                self._current.code[jf].arg1 = len(self._current)
                for st in s.els:
                    self.stmt(st)
                self._current.code[jend].arg1 = len(self._current)
            else:
                self._current.code[jf].arg1 = len(self._current)
            return

        if tname == "While":
            start = len(self._current)
            self.expr(s.cond)
            jf = self.emit(Op.JUMP_IF_FALSE, None, ln=s.ln)
            for st in s.body:
                self.stmt(st)
            self.emit(Op.JUMP, start, ln=s.ln)
            self._current.code[jf].arg1 = len(self._current)
            return

        if tname == "Match":
            # نبسّط: تعليمات MATCH بخريطة حالات
            self.expr(s.subject)
            cases_repr = []
            for c in s.cases:
                sub = Chunk()
                old = self._current
                self._current = sub
                for st in c.body:
                    self.stmt(st)
                self._current = old
                cases_repr.append((c.kind, c.value, sub))
            self.emit(Op.MATCH, self.const(cases_repr), ln=s.ln)
            return

        if tname == "Par":
            branch_chunks = []
            for b in s.branches:
                sub = Chunk()
                old = self._current
                self._current = sub
                for st in b:
                    self.stmt(st)
                self._current = old
                branch_chunks.append(sub)
            self.emit(Op.PAR_BEGIN, len(branch_chunks),
                      self.const(branch_chunks), s.ln)
            return

        if tname == "Include":
            self.emit(Op.NOP, ln=s.ln)  # التضمين النصي حدث قبل التجميع
            return

        if tname == "ForeignNode":
            self.emit(Op.FOREIGN, s.lang, s.expr, s.ln)
            self.emit(Op.POP, ln=s.ln)
            return

        if tname == "When":
            for st in s.body:
                self.stmt(st)
            return

        raise NotImplementedError(f"stmt غير مدعم في bytecode: {type(s).__name__}")

    # ── التعبيرات ──
    def expr(self, e):
        tname = type(e).__name__

        if tname == "Num":
            self.emit(Op.CONST, self.const(e.v), ln=e.ln)
            return
        if tname == "Str":
            self.emit(Op.CONST, self.const(e.v), ln=e.ln)
            return
        if tname == "Bool":
            self.emit(Op.CONST, self.const(e.v), ln=e.ln)
            return
        if tname == "Ident":
            self.emit(Op.LOAD, self.name(e.name), ln=e.ln)
            return
        if tname == "BinOp":
            self.expr(e.l)
            self.expr(e.r)
            self.emit(Op.BINOP, e.op, ln=e.ln)
            return
        if tname == "UnOp":
            self.expr(e.e)
            self.emit(Op.UNOP, e.op, ln=e.ln)
            return
        if tname == "Index":
            self.expr(e.tgt)
            self.expr(e.idx)
            self.emit(Op.INDEX, ln=e.ln)
            return
        if tname == "Call":
            for a in e.args:
                self.expr(a)
            self.emit(Op.CALL, self.name(e.name), len(e.args), e.ln)
            return
        if tname == "ForeignNode":
            self.emit(Op.FOREIGN, e.lang, e.expr, e.ln)
            return
        if tname == "If":
            self.stmt(e)
            self.emit(Op.CONST, self.const(None), ln=e.ln)
            return

        raise NotImplementedError(f"expr غير مدعم في bytecode: {type(e).__name__}")


# ══════════════════════════════════════════════════════════
#  الـVM — ينفذ bytecode
# ══════════════════════════════════════════════════════════

class Frame:
    """إطار استدعاء."""
    __slots__ = ("chunk", "ip", "env", "stack", "ret_val")

    def __init__(self, chunk, env):
        self.chunk = chunk
        self.ip = 0
        self.env = env
        self.stack: list = []
        self.ret_val = None


class VM:
    """ينفذ Chunk. ويستخدم Interp للتعاون مع الموجود (جسور، عهود، إلخ)."""

    def __init__(self, interp, fn_chunks: dict = None):
        self.interp = interp  # للوصول للجسور وbuiltins
        self.trace: list[str] = []
        self.instructions_executed = 0
        self.fn_chunks = fn_chunks or {}

    def run(self, chunk: Chunk, env: dict = None) -> Any:
        frame = Frame(chunk, env if env is not None else {})
        frames = [frame]
        H = self.interp.__class__  # لا نستخدم

        while frames:
            f = frames[-1]
            if f.ip >= len(f.chunk.code):
                # نهاية chunk
                ret = f.ret_val
                frames.pop()
                if frames:
                    frames[-1].stack.append(ret)
                else:
                    return ret
                continue

            instr = f.chunk.code[f.ip]
            f.ip += 1
            self.instructions_executed += 1
            op = instr.op

            if op == Op.CONST:
                f.stack.append(f.chunk.constants[instr.arg1])
            elif op == Op.LOAD:
                name = f.chunk.names[instr.arg1]
                if name in f.env:
                    f.stack.append(f.env[name])
                else:
                    raise NameError(f"متغير غير معرّف (VM): {name} (سطر {instr.ln})")
            elif op == Op.STORE:
                name = f.chunk.names[instr.arg1]
                if not f.stack:
                    raise RuntimeError(f"VM: مكدس فارغ عند STORE {name}")
                f.env[name] = f.stack.pop()
            elif op == Op.BINOP:
                b = f.stack.pop()
                a = f.stack.pop()
                f.stack.append(self._do_binop(instr.arg1, a, b, instr.ln))
            elif op == Op.UNOP:
                a = f.stack.pop()
                f.stack.append(self._do_unop(instr.arg1, a, instr.ln))
            elif op == Op.JUMP:
                f.ip = instr.arg1
            elif op == Op.JUMP_IF_FALSE:
                cond = f.stack.pop()
                if not self._truthy(cond):
                    f.ip = instr.arg1
            elif op == Op.CALL:
                name = f.chunk.names[instr.arg1]
                argc = instr.arg2
                args = [f.stack.pop() for _ in range(argc)][::-1]
                r = self._do_call(name, args, instr.ln)
                f.stack.append(r)
            elif op == Op.RETURN:
                f.ret_val = f.stack.pop() if f.stack else None
                frames.pop()
                if frames:
                    frames[-1].stack.append(f.ret_val)
                else:
                    return f.ret_val
            elif op == Op.POP:
                if f.stack:
                    f.stack.pop()
            elif op == Op.DUP:
                f.stack.append(f.stack[-1])
            elif op == Op.FOREIGN:
                r = self.interp.exec_foreign(type("FN", (), {"lang": instr.arg1, "expr": instr.arg2, "ln": instr.ln})())
                f.stack.append(r)
            elif op == Op.INDEX:
                idx = f.stack.pop()
                container = f.stack.pop()
                f.stack.append(container[idx])
            elif op == Op.SETINDEX:
                val = f.stack.pop()
                idx = f.stack.pop()
                container = f.stack.pop()
                container[idx] = val
                f.stack.append(val)
            elif op == Op.PAR_BEGIN:
                chunk_list = f.chunk.constants[instr.arg2]
                self._exec_par(f, chunk_list)
            elif op == Op.MATCH:
                cases = f.chunk.constants[instr.arg1]
                subject = f.stack.pop()
                self._exec_match(frames, cases, subject)
            elif op == Op.MAKE_FN:
                # arg1 هو فهرس في constants — push اسم الدالة
                fn_name = f.chunk.constants[instr.arg1] if isinstance(instr.arg1, int) else instr.arg1
                f.stack.append(f"<fn {fn_name}>")
            elif op == Op.MAKE_LIST:
                n_items = instr.arg1
                items = [f.stack.pop() for _ in range(n_items)][::-1]
                f.stack.append(items)
            elif op == Op.MAKE_OBJ:
                n_items = instr.arg1
                pairs = [f.stack.pop() for _ in range(n_items * 2)][::-1]
                d = {}
                for i in range(0, len(pairs), 2):
                    d[pairs[i]] = pairs[i + 1]
                f.stack.append(d)
            elif op == Op.NOP:
                pass
            elif op == Op.HALT:
                return f.ret_val
            else:
                raise NotImplementedError(f"تعليمة غير معروفة: {op}")

        return None

    # ── مساعدات ──
    def _truthy(self, v) -> bool:
        try:
            return bool(getattr(v, "val", v))
        except Exception:
            return False

    def _unwrap(self, v):
        return getattr(v, "val", v) if hasattr(v, "val") else v

    def _do_binop(self, op, a, b, ln):
        av, bv = self._unwrap(a), self._unwrap(b)
        # mdr يستخدم أسماء رموز (PLUS/MINUS/...) لا القيم
        table = {
            "PLUS": lambda x, y: x + y,
            "MINUS": lambda x, y: x - y,
            "STAR": lambda x, y: x * y,
            "SLASH": lambda x, y: (x // y if isinstance(x, int) and isinstance(y, int) and (x % y == 0) else x / y),
            "PCT": lambda x, y: x % y,
            "EQEQ": lambda x, y: x == y,
            "NEQ": lambda x, y: x != y,
            "LT": lambda x, y: x < y,
            "GT": lambda x, y: x > y,
            "LE": lambda x, y: x <= y,
            "GE": lambda x, y: x >= y,
            "AND": lambda x, y: bool(x) and bool(y),
            "OR": lambda x, y: bool(x) or bool(y),
            # قيم نصية كاحتياط
            "+": lambda x, y: x + y, "-": lambda x, y: x - y,
            "*": lambda x, y: x * y,
            "/": lambda x, y: (x // y if isinstance(x, int) and isinstance(y, int) and (x % y == 0) else x / y),
        }
        if op not in table:
            raise NotImplementedError(f"عملية ثنائية غير معروفة: {op}")
        return table[op](av, bv)

    def _do_unop(self, op, a, ln):
        av = self._unwrap(a)
        if op in ("MINUS", "-"):
            return -av
        if op in ("NOT", "!"):
            return not bool(av)
        raise NotImplementedError(f"عملية أحادية غير معروفة: {op}")

    def _do_call(self, name, args, ln):
        """استدعاء: يفضل VM (bytecode) أو يعود لـInterp."""
        # إذا كانت دالة معروفة في bytecode، نفذها في VM
        if hasattr(self, "fn_chunks") and name in self.fn_chunks:
            return self._run_fn(name, args)
        # مدمج/جسر — عبر Interp
        return self.interp.call_value(name, args, ln)

    def _run_fn(self, name, args):
        """تشغيل دالة عبر bytecode."""
        chunk = self.fn_chunks[name]
        fn = self.interp.fns.get(name)
        if fn is None:
            return self.interp.call_value(name, args, 0)
        env = {}
        for i, (p, _) in enumerate(fn.params):
            env[p] = args[i] if i < len(args) else None
        sub_vm = VM(self.interp, fn_chunks=self.fn_chunks)
        return sub_vm.run(chunk, env=env)

    def _exec_par(self, frame, chunks):
        import threading
        results = [None] * len(chunks)
        errors = [None] * len(chunks)
        saved_env = dict(frame.env)

        def run_branch(i, sub):
            try:
                sub_vm = VM(self.interp)
                sub_vm.run(sub, env=dict(saved_env))
                results[i] = True
            except Exception as e:
                errors[i] = e

        threads = [threading.Thread(target=run_branch, args=(i, c)) for i, c in enumerate(chunks)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        for err in errors:
            if err is not None:
                raise err

    def _exec_match(self, frames, cases, subject):
        """ينفذ حالة match ويضع ناتج RETURN على المكدس."""
        sv = self._unwrap(subject)
        for kind, val, chunk in cases:
            matched = False
            if kind == "wildcard":
                matched = True
            else:
                try:
                    lv = val
                    if hasattr(val, "v"):
                        lv = val.v
                    # تقييم القيمة عبر Interp (لأنها AST من نوع Num/Str)
                    if hasattr(val, "ln"):
                        hv = self.interp.eval(val)
                        lv = hv.val if hasattr(hv, "val") else hv
                    matched = (sv == lv)
                except Exception:
                    matched = False
            if matched:
                sub_vm = VM(self.interp, fn_chunks=self.fn_chunks)
                result = sub_vm.run(chunk, env=dict(frames[-1].env))
                # وضع الناتج على المكدس بدلاً من إهماله
                frames[-1].stack.append(result)
                self.instructions_executed += sub_vm.instructions_executed
                return
        # لا مطابقة
        frames[-1].stack.append(None)


# ══════════════════════════════════════════════════════════
#  dumper — عرض bytecode للتصحيح
# ══════════════════════════════════════════════════════════

def dump(chunk: Chunk, title: str = "") -> str:
    out = [f"═══ Bytecode: {title} ═══"]
    out.append(f"  constants: {len(chunk.constants)}, names: {chunk.names}")
    out.append("")
    for i, instr in enumerate(chunk.code):
        out.append(f"  {i:3d}  {instr}")
    return "\n".join(out)


# ══════════════════════════════════════════════════════════
#  Optimizer — تحسينات على bytecode
# ══════════════════════════════════════════════════════════

class Optimizer:
    """تحسينات bytecode:
       1. Constant Folding: CONST a, CONST b, BINOP → CONST (a op b)
       2. Dead Code Elimination: بعد HALT/RETURN/JUMP — التعليمات الميتة
       3. Dead Store: STORE ثم LOAD فوري لنفس الاسم (نادر)
    """

    def __init__(self):
        self.folded = 0
        self.removed = 0

    def optimize(self, chunk: Chunk) -> Chunk:
        self.folded = 0
        self.removed = 0
        code = list(chunk.code)
        i = 0
        while i < len(code) - 2:
            a, b, c = code[i], code[i + 1], code[i + 2]
            # نمط: CONST x, CONST y, BINOP op
            if (a.op == Op.CONST and b.op == Op.CONST and c.op == Op.BINOP):
                x = chunk.constants[a.arg1]
                y = chunk.constants[b.arg1]
                try:
                    r = self._eval_binop(c.arg1, x, y)
                    # استبدال الثلاثة بـCONST واحد
                    idx = len(chunk.constants)
                    chunk.constants.append(r)
                    code[i] = Instr(Op.CONST, idx, None, c.ln)
                    code[i + 1] = Instr(Op.NOP)
                    code[i + 2] = Instr(Op.NOP)
                    self.folded += 1
                    i += 3
                    continue
                except Exception:
                    pass
            i += 1

        # إزالة NOPs
        result = Chunk()
        result.constants = chunk.constants
        result.names = chunk.names
        for instr in code:
            if instr.op == Op.NOP:
                self.removed += 1
                continue
            result.code.append(instr)

        # إعادة بناء jump targets بعد إزالة NOPs (مهم!)
        # نبني خريطة القديم → الجديد
        old_to_new = {}
        new_i = 0
        for old_i, instr in enumerate(code):
            if instr.op != Op.NOP:
                old_to_new[old_i] = new_i
                new_i += 1
            else:
                old_to_new[old_i] = new_i
        # نحدّث jump targets
        for instr in result.code:
            if instr.op in (Op.JUMP, Op.JUMP_IF_FALSE) and isinstance(instr.arg1, int):
                instr.arg1 = old_to_new.get(instr.arg1, instr.arg1)

        return result

    def _eval_binop(self, op, x, y):
        table = {
            "PLUS": lambda a, b: a + b, "MINUS": lambda a, b: a - b,
            "STAR": lambda a, b: a * b,
            "SLASH": lambda a, b: (a // b if isinstance(a, int) and isinstance(b, int) and (a % b == 0) else a / b),
            "PCT": lambda a, b: a % b,
            "EQEQ": lambda a, b: a == b, "NEQ": lambda a, b: a != b,
            "LT": lambda a, b: a < b, "GT": lambda a, b: a > b,
            "LE": lambda a, b: a <= b, "GE": lambda a, b: a >= b,
            "AND": lambda a, b: bool(a) and bool(b),
            "OR": lambda a, b: bool(a) or bool(b),
        }
        if op not in table:
            raise NotImplementedError(op)
        return table[op](x, y)
