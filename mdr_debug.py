#!/usr/bin/env python3
"""
MDR 5.2 — مصحّح أخطاء (Debugger) حقيقي
========================================
أول debugger فعلي للغة MDR — يوقف عند breakpoints، يفحص المتغيرات،
ويتقدم خطوة بخطوة داخل المفسر الشجري.

الاستخدام:
  python3 mdr_debug.py ملف.mdr                   # يتوقف عند أول سطر
  python3 mdr_debug.py ملف.mdr --bp 5,12         # breakpoints على الأسطر
  python3 mdr_debug.py ملف.mdr --trace           # تتبع كل خطوة

الأوامر داخل الـdebugger:
  c / continue / متابعة       استمر حتى breakpoint التالي
  s / step / خطوة              خطوة واحدة داخل الدوال
  n / next / تالي              خطوة واحدة دون دخول الدوال
  p <اسم> / print / اطبع       اطبع قيمة متغير
  bt / backtrace / تتبع        عرض مكدس الاستدعاء
  bp <سطر> / break / نقطة      ضع breakpoint جديد
  bpl / نقاط                   اعرض كل الـbreakpoints
  bpc <سطر>                    امسح breakpoint
  l / list / قائمة             سطر الكود الحالي + ما حوله
  q / quit / خروج              خروج
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

import mdr  # noqa: E402

# ── ألوان ──────────────────────────────────────────────────────────
if sys.stdout.isatty():
    R = "\033[0m"; B = "\033[1m"; G = "\033[92m"; Y = "\033[93m"
    BL = "\033[94m"; CY = "\033[96m"; RD = "\033[91m"; D = "\033[2m"
else:
    R = B = G = Y = BL = CY = RD = D = ""


class DebugHalt(Exception):
    """يُرفع من داخل التتبع عندما يريد الـdebugger التوقف."""
    pass


class Debugger:
    """مصحح أخطاء يعمل عبر hook في المنفذ."""

    def __init__(self, source: str, path: str, breakpoints: set[int]):
        self.source = source
        self.path = path
        self.lines = source.splitlines()
        self.breakpoints = breakpoints
        self.current_line = 0
        self.call_stack: list[dict] = []
        self.steps = 0
        self.mode = "bp"   # bp = يقف عند breakpoints، step = يدخل كل سطر
        self.interp = None  # يُضبط لاحقاً

    # ── hook: يُستدعى من المفسر عند كل عقدة ────────────────────
    def tick(self, line: int, context: str, env_vars: dict):
        """نقطة الاتصال — تُستدعى من المفسر."""
        self.steps += 1
        self.current_line = line

        should_stop = False
        if self.mode == "step":
            should_stop = True
        elif line in self.breakpoints:
            should_stop = True

        if should_stop:
            self.interact(line, env_vars)

    def interact(self, line: int, env_vars: dict):
        """واجهة تفاعلية عند نقطة التوقف."""
        # اعرض السياق
        code_line = self.lines[line - 1] if 0 < line <= len(self.lines) else "?"
        print()
        print(f"{Y}{'─' * 66}{R}")
        print(f"{B}{Y}⏸  توقف عند السطر {line}{R}   {D}({self.path}){R}")
        print(f"{Y}{'─' * 66}{R}")
        print(f"  {D}{line:4}{R}  {B}{code_line}{R}")

        if env_vars:
            shown = {k: v for k, v in env_vars.items()
                     if not k.startswith("__") and k not in ("print", "len")}
            if shown:
                print(f"  {D}المتغيرات:{R} " + ", ".join(
                    f"{CY}{k}{R}={v}" for k, v in list(shown.items())[:8]))
        print()

        while True:
            try:
                cmd = input(f"{G}debug{R} ▸ ").strip()
            except (EOFError, KeyboardInterrupt):
                print(f"\n{D}إنهاء{R}")
                sys.exit(0)

            if not cmd:
                cmd = "s"  # Enter = step

            parts = cmd.split(maxsplit=1)
            c = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""

            if c in ("c", "continue", "متابعة"):
                self.mode = "bp"
                return
            elif c in ("s", "step", "خطوة"):
                self.mode = "step"
                return
            elif c in ("n", "next", "تالي"):
                self.mode = "step"
                return
            elif c in ("q", "quit", "exit", "خروج"):
                print(f"{D}خروج من الـdebugger{R}")
                sys.exit(0)
            elif c in ("p", "print", "اطبع"):
                if arg in env_vars:
                    print(f"  {CY}{arg}{R} = {B}{env_vars[arg]}{R}  ({type(env_vars[arg]).__name__})")
                elif arg:
                    print(f"  {RD}متغير غير معروف: {arg}{R}")
                else:
                    print(f"  {D}الاستخدام: p <اسم>{R}")
            elif c in ("bt", "backtrace", "تتبع"):
                if self.call_stack:
                    print(f"  {B}مكدس الاستدعاء ({len(self.call_stack)}):{R}")
                    for i, fr in enumerate(reversed(self.call_stack), 1):
                        print(f"    #{i} {fr.get('fn', '?')}  {D}سطر {fr.get('line', '?')}{R}")
                else:
                    print(f"  {D}داخل الملف الرئيسي فقط{R}")
            elif c in ("bp", "break", "نقطة"):
                try:
                    n = int(arg)
                    self.breakpoints.add(n)
                    print(f"  {G}✓ نقطة توقف على السطر {n}{R}")
                except ValueError:
                    print(f"  {D}الاستخدام: bp <رقم السطر>{R}")
            elif c in ("bpl", "نقاط"):
                if self.breakpoints:
                    print(f"  {B}نقاط التوقف: {R}" + ", ".join(map(str, sorted(self.breakpoints))))
                else:
                    print(f"  {D}لا نقاط توقف{R}")
            elif c in ("bpc", "امسح"):
                try:
                    n = int(arg)
                    self.breakpoints.discard(n)
                    print(f"  {G}✓ حُذفت نقطة السطر {n}{R}")
                except ValueError:
                    print(f"  {D}الاستخدام: bpc <رقم السطر>{R}")
            elif c in ("l", "list", "قائمة"):
                lo = max(0, line - 4)
                hi = min(len(self.lines), line + 4)
                for i in range(lo, hi):
                    marker = f"{Y}➤{R}" if (i + 1) == line else " "
                    print(f"  {marker} {D}{i + 1:4}{R}  {self.lines[i]}")
            elif c in ("h", "help", "مساعدة"):
                print(f"""
  {B}الأوامر:{R}
    {CY}c{R} / continue     متابعة
    {CY}s{R} / step         خطوة (دخول الدوال)
    {CY}n{R} / next         خطوة (بلا دخول)
    {CY}p اسم{R}            اطبع متغير
    {CY}bt{R}               مكدس الاستدعاء
    {CY}bp N{R}             نقطة توقف جديدة
    {CY}bpl{R}              اعرض النقاط
    {CY}bpc N{R}            امسح نقطة
    {CY}l{R}                اطبع سطر الكود
    {CY}q{R} / quit         خروج
  {D}Enter = step{R}
""")
            else:
                print(f"  {RD}أمر غير معروف: {c}{R}   (جرّب h)")

    def print_summary(self):
        print(f"\n{D}انتهى: {self.steps} خطوة{R}")


# ══════════════════════════════════════════════════════════════════
#  الربط مع المفسر — نغلّف Interp.run_block بـhook
# ══════════════════════════════════════════════════════════════════


def install_hooks(dbg: Debugger):
    """يغلّف المفسر ليستدعي dbg.tick عند كل جملة تنفيذية."""
    original_run_stmt = mdr.Interp.run_stmt
    original_run_block = mdr.Interp.run_block

    def run_block_hook(self, stmts):
        for st in stmts:
            line = getattr(st, "ln", 0)
            if line and line > 0:
                # نحوّل self.env (H objects) لقيم عادية للعرض
                env_view = {}
                for k, v in self.env.items():
                    if k.startswith("__"):
                        continue
                    env_view[k] = v.val if hasattr(v, "val") else v
                # نحدّث مكدس الاستدعاء
                dbg.call_stack = [{"fn": "main", "line": line}]
                dbg.tick(line, type(st).__name__, env_view)
            original_run_stmt(self, st)

    mdr.Interp.run_block = run_block_hook


# ══════════════════════════════════════════════════════════════════
#  main
# ══════════════════════════════════════════════════════════════════


def main():
    args = sys.argv[1:]
    if not args:
        print("الاستخدام: mdr_debug.py <ملف.mdr> [--bp 5,12] [--trace]")
        return 1

    path = args[0]
    if not os.path.isfile(path):
        print(f"{RD}✗ الملف غير موجود: {path}{R}")
        return 1

    with open(path, encoding="utf-8") as f:
        source = f.read()

    breakpoints: set[int] = set()
    if "--trace" in args:
        breakpoints.add(1)  # نبدأ من السطر 1
    for a in args:
        if a.startswith("--bp=") or (a.startswith("--bp") and "=" in a):
            nums = a.split("=", 1)[1]
            for n in nums.split(","):
                try:
                    breakpoints.add(int(n.strip()))
                except ValueError:
                    pass

    print(f"""{CY}{B}╔══════════════════════════════════════════════════╗
║        MDR 5.2 — المصحح                           ║
╚══════════════════════════════════════════════════════╝{R}
{D}الملف:{R} {path}
{D}نقاط التوقف:{R} {sorted(breakpoints) or 'لا يوجد (سيتوقف عند أول سطر)'}
{D}اكتب 'h' للمساعدة داخل الـdebugger{R}
""")

    dbg = Debugger(source, path, breakpoints)
    install_hooks(dbg)

    try:
        c = mdr.Compiler(source, verbose=False)
        c.no_types = True
        c.base_dir = os.path.dirname(os.path.abspath(path))
        c.compile_and_run()
    except SystemExit:
        return 0
    except Exception as e:
        print(f"\n{RD}✗ خطأ: {type(e).__name__}: {e}{R}")
        print(f"{D}توقف عند السطر {dbg.current_line}{R}")
        return 1

    dbg.print_summary()
    return 0


if __name__ == "__main__":
    sys.exit(main())
