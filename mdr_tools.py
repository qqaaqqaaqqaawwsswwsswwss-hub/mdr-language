#!/usr/bin/env python3
"""
MDR 5.2 — أدوات بيئة التطوير (Dev Tools)
==========================================

سطر أوامر للمحررين وأدوات البناء:

  mdr_tools.py check  <file.mdr>        — فحص أنواع بلا تنفيذ
  mdr_tools.py json   <file.mdr>        — أخطاء بصيغة JSON (للمحررات)
  mdr_tools.py ast    <file.mdr>        — شجرة التحليل النحوي
  mdr_tools.py tokens <file.mdr>        — رموز التحليل اللفظي
  mdr_tools.py types  <expr>            — نوع تعبير
  mdr_tools.py fmt    <file.mdr>        — تنسيق أساسي

صيغة JSON متوافقة مع LSP diagnostics:
  [{"line": 5, "column": 0, "severity": "error",
    "message": "...", "hint": "...", "code": "type-error"}]
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mdr_types as MT


def load_module():
    import importlib
    return importlib.import_module("mdr")


# ══════════════════════════════════════════════════════════════════
#  check — فحص أنواع فقط
# ══════════════════════════════════════════════════════════════════


def cmd_check(path: str, strict: bool = False, as_json: bool = False) -> int:
    src = open(path, encoding="utf-8").read()

    try:
        tc = MT.TypeChecker(strict=strict)
        errors = tc.check_source(src)
    except Exception as e:
        # خطأ تحليل نحوي — نرجعه كخطأ واحد
        ln = getattr(e, "ln", 0)
        if as_json:
            print(json.dumps([{
                "line": ln, "column": 0, "severity": "error",
                "message": str(e), "hint": "", "code": "parse-error",
            }], ensure_ascii=False, indent=2))
        else:
            print(f"❌ سطر {ln}: {e}")
        return 2

    if as_json:
        out = [{
            "file": path,
            "line": e.ln,
            "column": 0,
            "endLine": e.ln,
            "endColumn": 0,
            "severity": "error",
            "message": e.msg,
            "hint": e.hint,
            "code": "type-error",
        } for e in errors]
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if not errors else 1

    if not errors:
        print(f"✅ {path}: صفر أخطاء أنواع")
        return 0

    print(f"❌ {path}: {len(errors)} خطأ نوع")
    print()
    print(MT.report(errors, src))
    return 1


# ══════════════════════════════════════════════════════════════════
#  ast / tokens
# ══════════════════════════════════════════════════════════════════


def cmd_ast(path: str, as_json: bool = False) -> int:
    mdr = load_module()
    src = open(path, encoding="utf-8").read()

    toks = mdr.Lexer(src).tokenize()
    prog = mdr.Parser(toks, src=src).parse_program()

    if as_json:
        print(json.dumps(_ast_to_dict(prog), ensure_ascii=False, indent=2))
    else:
        _print_ast(prog, 0)
    return 0


def _ast_to_dict(node) -> dict:
    if node is None:
        return None
    if isinstance(node, (int, float, str, bool)):
        return node
    if isinstance(node, list):
        return [_ast_to_dict(x) for x in node]
    if isinstance(node, set):
        return sorted(node)

    out = {"type": type(node).__name__}
    if hasattr(node, "__dataclass_fields__"):
        for f in node.__dataclass_fields__:
            if f == "ln":
                continue
            out[f] = _ast_to_dict(getattr(node, f, None))
    elif hasattr(node, "__slots__"):
        for f in node.__slots__:
            out[f] = _ast_to_dict(getattr(node, f, None))
    if hasattr(node, "ln"):
        out["line"] = node.ln
    return out


def _print_ast(node, depth: int):
    pad = "  " * depth
    if node is None:
        return
    if isinstance(node, list):
        for x in node:
            _print_ast(x, depth)
        return

    name = type(node).__name__
    extra = ""
    if hasattr(node, "v") and not hasattr(node, "body"):
        extra = f" = {node.v!r}"
    elif hasattr(node, "name"):
        extra = f" {node.name}"
    elif hasattr(node, "op"):
        extra = f" ({node.op})"
    ln = f"  «سطر {node.ln}»" if getattr(node, "ln", 0) else ""
    print(f"{pad}{name}{extra}{ln}")

    if hasattr(node, "__dataclass_fields__"):
        for f in node.__dataclass_fields__:
            if f in ("ln", "v", "name", "op"):
                continue
            val = getattr(node, f, None)
            if val is None or val == [] or val == set():
                continue
            if isinstance(val, (list, tuple)) or hasattr(val, "__dataclass_fields__"):
                print(f"{pad}  .{f}:")
                if isinstance(val, tuple):
                    print(f"{pad}    {val!r}")
                else:
                    _print_ast(val, depth + 2)


def cmd_tokens(path: str, as_json: bool = False) -> int:
    mdr = load_module()
    src = open(path, encoding="utf-8").read()
    toks = mdr.Lexer(src).tokenize()

    if as_json:
        out = [{"type": t.t, "value": t.v, "line": t.ln,
                "start": t.pos, "end": t.end} for t in toks if t.t != "EOF"]
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for t in toks:
            if t.t == "EOF":
                break
            print(f"سطر {t.ln:3d}  {t.t:12s} {t.v!r}")
    return 0


# ══════════════════════════════════════════════════════════════════
#  types — نوع تعبير
# ══════════════════════════════════════════════════════════════════


def cmd_type(expr: str) -> int:
    t = MT.infer_expression_type(expr)
    print(f"{expr}  :  {t}")
    return 0


# ══════════════════════════════════════════════════════════════════
#  fmt — تنسيق أساسي
# ══════════════════════════════════════════════════════════════════


def cmd_fmt(path: str, write: bool = False) -> int:
    """تنسيق مبدئي: مسافات موحدة، سطر جديد بنهاية الملف."""
    src = open(path, encoding="utf-8").read()
    lines = src.split("\n")

    out = []
    depth = 0
    for raw in lines:
        line = raw.rstrip()
        stripped = line.lstrip()
        if not stripped:
            out.append("")
            continue
        if stripped.startswith("//") or stripped.startswith("#"):
            out.append("  " * depth + stripped)
            continue

        # الإغلاق يقلل الإزاحة قبل الطباعة
        closes_first = len(stripped) - len(stripped.lstrip("}"))
        if closes_first:
            depth = max(0, depth - closes_first)

        out.append("  " * depth + stripped)

        # صافي الأقواس بهذا السطر
        net = stripped.count("{") - stripped.count("}")
        # نتجاهل الأقواس بنصوص التعليق
        if "//" in stripped:
            code_part = stripped.split("//", 1)[0]
            net = code_part.count("{") - code_part.count("}")
        depth = max(0, depth + net)

    result = "\n".join(out).rstrip() + "\n"

    # لا نكسر الملفات بصيغة معقدة — نتحقق أولاً
    try:
        mdr = load_module()
        mdr.Parser(mdr.Lexer(result).tokenize(), src=result).parse_program()
    except Exception:
        print("⚠️ التنسيق قد يكسر الملف — لم يُطبَّق")
        return 1

    if write:
        open(path, "w", encoding="utf-8").write(result)
        print(f"✅ نُسّق {path}")
    else:
        print(result)
    return 0


# ══════════════════════════════════════════════════════════════════
#  CLI
# ══════════════════════════════════════════════════════════════════


USAGE = """MDR 5.2 — أدوات بيئة التطوير

  mdr_tools.py check  <file.mdr> [--strict] [--json]
  mdr_tools.py json   <file.mdr>          (مرادف check --json)
  mdr_tools.py ast    <file.mdr> [--json]
  mdr_tools.py tokens <file.mdr> [--json]
  mdr_tools.py types  "<expr>"
  mdr_tools.py fmt    <file.mdr> [--write]
  mdr_tools.py repl                       (جلسة تفاعلية)
  mdr_tools.py debug  <file.mdr> [--bp]   (مصحح أخطاء)
"""


def main():
    args = sys.argv[1:]
    if not args:
        print(USAGE)
        return 1

    cmd = args[0]
    rest = args[1:]

    try:
        if cmd == "check":
            if not rest:
                print(USAGE); return 1
            return cmd_check(rest[0], "--strict" in rest, "--json" in rest)
        if cmd == "json":
            if not rest:
                print(USAGE); return 1
            return cmd_check(rest[0], "--strict" in rest, as_json=True)
        if cmd == "ast":
            return cmd_ast(rest[0], "--json" in rest)
        if cmd == "tokens":
            return cmd_tokens(rest[0], "--json" in rest)
        if cmd == "types":
            return cmd_type(" ".join(rest))
        if cmd == "fmt":
            return cmd_fmt(rest[0], "--write" in rest)
        if cmd == "repl":
            import mdr_repl
            return mdr_repl.main()
        if cmd == "debug":
            if not rest:
                print(USAGE); return 1
            sys.argv = ["mdr_debug.py"] + rest
            import mdr_debug
            return mdr_debug.main()
        if cmd in ("-h", "--help", "help"):
            print(USAGE)
            return 0
        print(f"أمر غير معروف: {cmd}")
        print(USAGE)
        return 1
    except FileNotFoundError:
        print(f"❌ الملف غير موجود: {rest[0] if rest else '?'}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
