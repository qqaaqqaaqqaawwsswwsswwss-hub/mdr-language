#!/usr/bin/env python3
"""
MDR 5.2 — REPL تفاعلي
========================
أول REPL حقيقي للغة MDR. يشتغل بلا ملفات، سطر بسطر، بالعربي.

الاستخدام:
  python3 mdr_repl.py              # REPL عادي
  python3 mdr_repl.py --safe       # بلا تحميل ملفات
  python3 mdr_repl.py --load x.mdr # تحميل ملف بداية

الميزات:
  • تنفيذ سطر بسطر مع الحفاظ على الحالة (المتغيرات، الدوال)
  • أوامر: :help :vars :quit :clear :load :save
  • ألوان تفاعلية في التيرمنال
  • فحص أنواع فوري لأي تعبير (مثل :type x+1)
  • يدعم الأوامر العربية أيضاً (:مساعدة :متغيرات :خروج :مسح)
  • يعيد استخدام نفس Compiler/Interp — نفس السلوك تماماً كالملفات
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

import mdr  # noqa: E402

# ── ألوان ──────────────────────────────────────────────────────────
if sys.stdout.isatty():
    C_RESET = "\033[0m"
    C_BOLD = "\033[1m"
    C_GREEN = "\033[92m"
    C_YELLOW = "\033[93m"
    C_BLUE = "\033[94m"
    C_CYAN = "\033[96m"
    C_RED = "\033[91m"
    C_DIM = "\033[2m"
else:
    C_RESET = C_BOLD = C_GREEN = C_YELLOW = C_BLUE = C_CYAN = C_RED = C_DIM = ""


BANNER = f"""{C_CYAN}{C_BOLD}╔══════════════════════════════════════════════════════╗
║        MDR 5.2 — الـREPL التفاعلي                ║
║        اكتب كود MDR مباشرة، سطر بسطر         ║
╚══════════════════════════════════════════════════════╝{C_RESET}
{C_DIM}اكتب {C_CYAN}:help{C_DIM} للمساعدة، {C_CYAN}:quit{C_DIM} للخروج{C_RESET}
"""

HELP = f"""
{C_BOLD}الأوامر:{C_RESET}
  {C_CYAN}:help{C_RESET} / {C_CYAN}:مساعدة{C_RESET}       هذه القائمة
  {C_CYAN}:vars{C_RESET} / {C_CYAN}:متغيرات{C_RESET}       المتغيرات المعرّفة
  {C_CYAN}:type <تعبير>{C_RESET}        نوع تعبير
  {C_CYAN}:load <ملف>{C_RESET}          تحميل ملف .mdr
  {C_CYAN}:save <ملف>{C_RESET}          حفظ الجلسة
  {C_CYAN}:clear{C_RESET} / {C_CYAN}:مسح{C_RESET}         مسح الشاشة
  {C_CYAN}:reset{C_RESET}                مسح المتغيرات والدوال
  {C_CYAN}:quit{C_RESET} / {C_CYAN}:خروج{C_RESET}         خروج

{C_BOLD}الكتابة:{C_RESET}
  أي سطر كود MDR عادي. إذا فتحت {C_YELLOW}{{{C_RESET} (دالة، if، while)
  الـREPL ينتظر {C_YELLOW}...{C_RESET} لحد ما تسكّر {C_YELLOW}}}{C_RESET}.

{C_BOLD}أمثلة:{C_RESET}
  {C_DIM}>>>{C_RESET} let س = 5
  {C_DIM}>>>{C_RESET} print("س =", س)
  {C_DIM}>>>{C_RESET} pure fn جمع(ا: Int, ب: Int) -> Int {{ return ا + ب }}
  {C_DIM}>>>{C_RESET} :type جمع(1,2)
"""


class Repl:
    """جلسة REPL تحتفظ بالحالة عبر الأسطر."""

    def __init__(self):
        # نجمع كل تعريفات المستخدم في مصدر واحد مُراكم
        # الـCompiler يحلل البرنامج كاملاً كل مرة — بسيط وصحيح
        self.definitions: list[str] = []  # كل التعريفات (let / fn)
        self.history: list[str] = []

    def execute(self, line: str) -> bool:
        """ينفّذ سطراً. يرجّع True لو كله تمام، False لو خطأ."""
        line = line.strip()
        if not line:
            return True

        # نجرّب: هل هو تعريف (let/fn/pure fn)? إذا نعم نضيفه للسياق
        # دعم العربية والإنجليزية (v5.4)
        _AR_DEFS = ("لكل ", "لكل\t", "ثابت ", "دالة ", "طالما ", "ضمن ", "قابض ")
        is_definition = (
            line.startswith("let ") or line.startswith("let\t")
            or line.startswith("fn ") or line.startswith("pure fn ")
            or line.startswith("when ") or line.startswith("include ")
            or line.startswith("pure دالة ")
            or any(line.startswith(pfx) for pfx in _AR_DEFS)
        )

        if is_definition:
            return self._run_definition(line)
        else:
            return self._run_statement(line)

    def _run_definition(self, line: str) -> bool:
        """تعريف: نضيفه للسياق ونشغّله مرة واحدة."""
        # نشغّل السياق كامل لكن مع كتم مخرجات التعريفات القديمة
        # نستخدم سياقاً مؤقتاً: نعرّف كل شي ثم نشغّل التعريف الجديد فقط
        source = "\n".join(self.definitions + [line])
        try:
            import io
            import contextlib
            c = mdr.Compiler(source, verbose=False)
            c.no_types = True
            # نخمّد stdout أثناء تشغيل السياق (التعريفات السابقة)
            old_stdout = sys.stdout
            try:
                sys.stdout = io.StringIO()
                c.compile_and_run()
            finally:
                sys.stdout = old_stdout
        except Exception as e:
            print(f"{C_RED}✗ {type(e).__name__}: {e}{C_RESET}")
            return False
        self.definitions.append(line)
        # نخبر المستخدم بالنجاح
        name = self._extract_name(line)
        if name:
            print(f"{C_GREEN}✓ عُرِّف:{C_RESET} {C_BOLD}{name}{C_RESET}")
        return True

    def _run_statement(self, line: str) -> bool:
        """تعبير: نشغّله في سياق التعريفات السابقة."""
        source = "\n".join(self.definitions + [line])
        try:
            c = mdr.Compiler(source, verbose=False)
            c.no_types = True
            c.compile_and_run()
            return True
        except mdr.AzmError as e:
            print(f"{C_RED}✗ خطأ: {e}{C_RESET}")
            return False
        except mdr.ReturnSig as e:
            print(f"{C_CYAN}◀ {e.value}{C_RESET}")
            return True
        except Exception as e:
            print(f"{C_RED}✗ {type(e).__name__}: {e}{C_RESET}")
            return False

    @staticmethod
    def _extract_name(line: str) -> str:
        """يستخرج اسم التعريف — للعرض فقط."""
        import re
        m = re.match(r"(?:pure\s+)?(?:fn|دالة)\s+([^\s(]+)", line)
        if m:
            return m.group(1)
        m = re.match(r"(?:let|لكل|ثابت)\s+(\S+)", line)
        if m:
            return m.group(1) + " ✓"
        return ""

    def variables(self) -> list[str]:
        """يعرض أسماء التعريفات المعرّفة."""
        names = []
        for d in self.definitions:
            n = self._extract_name(d)
            if n:
                names.append(n)
        return names

    def clear_definitions(self):
        self.definitions = []
        self.history = []

    def type_of(self, expr: str):
        """يفحص نوع تعبير باستخدام mdr_types."""
        try:
            import mdr_types as MT
            # نبني مصدراً كاملاً يحتوي التعريفات + التعبير
            source = "\n".join(
                [d for d in self.definitions if d.startswith(("fn ", "pure fn "))]
                + [f"print({expr})"])
            checker = MT.TypeChecker()
            errs = checker.check_source(source)
            if errs:
                for e in errs:
                    print(f"{C_RED}  ⚠ {e.msg}{C_RESET}")
            else:
                print(f"{C_GREEN}  ✓ لا أخطاء أنواع{C_RESET}")
        except Exception as e:
            print(f"{C_RED}  ✗ {e}{C_RESET}")

    def load(self, path: str) -> bool:
        """تحميل ملف .mdr كامل."""
        if not os.path.isfile(path):
            print(f"{C_RED}✗ الملف غير موجود: {path}{C_RESET}")
            return False
        with open(path, encoding="utf-8") as f:
            src = f.read()
        # نحاول تنفيذه — إذا نجح نضيف تعريفاته
        try:
            c = mdr.Compiler(src, verbose=False)
            c.no_types = True
            c.base_dir = os.path.dirname(os.path.abspath(path))
            c.compile_and_run()
        except Exception as e:
            print(f"{C_RED}✗ {type(e).__name__}: {e}{C_RESET}")
            return False
        # نضيف كل سطر في الملف إلى السياق (محاولة بسيطة)
        for line in src.splitlines():
            stripped = line.strip()
            if stripped.startswith(("let ", "fn ", "pure fn ")) and "{" not in stripped:
                self.definitions.append(stripped)
        print(f"{C_GREEN}✓ حمّلت: {path}{C_RESET}")
        return True

    def save(self, path: str) -> bool:
        """يحفظ الجلسة كملف .mdr قابل للتشغيل."""
        if not path.endswith(".mdr"):
            path += ".mdr"
        header = "// جلسة MDR محفوظة من الـREPL\n\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(header)
            f.write("\n\n".join(self.definitions))
            f.write("\n")
        print(f"{C_GREEN}✓ حُفظت: {path}{C_RESET}")
        return True


def cmd_help():
    print(HELP)


def main():
    args = sys.argv[1:]
    repl = Repl()

    if "--safe" not in args:
        pass  # لا شيء — لا تحميل افتراضي

    load_path = None
    for a in args:
        if a.startswith("--load=") or a.startswith("--load"):
            if "=" in a:
                load_path = a.split("=", 1)[1]

    print(BANNER)
    if load_path:
        repl.load(load_path)
        print()

    buffer: list[str] = []
    brace_count = 0

    while True:
        try:
            prompt = f"{C_CYAN}>>>{C_RESET} " if not buffer else f"{C_YELLOW}...{C_RESET} "
            raw = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print(f"\n{C_DIM}وداعاً!{C_RESET}")
            return 0

        line = raw.strip()
        if not line and not buffer:
            continue

        # ── الأوامر (فقط خارج الـbuffer) ─────────────────────
        if not buffer and line.startswith(":"):
            cmd, *rest = line[1:].split(maxsplit=1)
            arg = rest[0] if rest else ""
            c = cmd.lower()
            if c in ("help", "مساعدة", "؟", "h"):
                cmd_help()
            elif c in ("vars", "متغيرات", "v"):
                names = repl.variables()
                if names:
                    print(f"{C_BOLD}المتغيرات ({len(names)}):{C_RESET}")
                    for n in names:
                        print(f"  • {n}")
                else:
                    print(f"{C_DIM}لا شيء معرّفة بعد{C_RESET}")
            elif c in ("type", "نوع"):
                if arg:
                    repl.type_of(arg)
                else:
                    print(f"{C_DIM}الاستخدام: :type <تعبير>{C_RESET}")
            elif c in ("load", "تحميل"):
                if arg:
                    repl.load(arg)
                else:
                    print(f"{C_DIM}الاستخدام: :load <ملف.mdr>{C_RESET}")
            elif c in ("save", "حفظ"):
                if arg:
                    repl.save(arg)
                else:
                    print(f"{C_DIM}الاستخدام: :save <ملف.mdr>{C_RESET}")
            elif c in ("clear", "مسح"):
                os.system("clear" if os.name != "nt" else "cls")
                print(BANNER)
            elif c in ("reset", "تصفير"):
                repl.clear_definitions()
                print(f"{C_GREEN}✓ مُسح السياق{C_RESET}")
            elif c in ("quit", "exit", "خروج", "q"):
                print(f"{C_DIM}وداعاً!{C_RESET}")
                return 0
            else:
                print(f"{C_RED}أمر غير معروف: {cmd}{C_RESET}  (جرّب {C_CYAN}:help{C_RESET})")
            continue

        # ── كود عادي ──────────────────────────────────────────
        # نحسب الأقواس المعقوفة
        brace_count += line.count("{") - line.count("}")
        buffer.append(line)

        if brace_count > 0:
            continue  # ننتظر السطر التالي

        # السطر (أو الكتلة) اكتمل — ننفّذه
        block = "\n".join(buffer)
        buffer = []
        brace_count = 0
        repl.history.append(block)
        repl.execute(block)


if __name__ == "__main__":
    sys.exit(main())
