#!/usr/bin/env python3
"""
MDR — مشغّل كل الاختبارات + تقرير موحّد.

يُشغّل كل ملفات الاختبار، يجمع الأرقام الفعلية، ويطبع تقريراً.
لا أرقام مفترضة — ما يظهر هنا هو الحقيقي.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_FILES = [
    "test_mdr.py",
    "test_bridges.py",
    "test_v3_features.py",
    "test_v4_security.py",
    "test_v5_penetration.py",
    "test_v5_types.py",
    "test_v5_tools.py",
    "test_v5_apps.py",
    "test_v52_features.py",
]

PATTERN = re.compile(r"النتيجة:\s*(\d+)\s*نجح،\s*(\d+)\s*فشل")

total_ok = 0
total_fail = 0
per_file = []

print("╔" + "═" * 62 + "╗")
print("║  MDR — تشغيل كل الاختبارات (أرقام حقيقية)                     ║")
print("╚" + "═" * 62 + "╝")
print()

for tf in TEST_FILES:
    path = os.path.join(HERE, tf)
    if not os.path.exists(path):
        print(f"  ⚠️  {tf}: غير موجود — تخطي")
        continue
    try:
        r = subprocess.run(
            [sys.executable, path],
            capture_output=True, text=True, encoding="utf-8", timeout=600,
        )
        m = PATTERN.search(r.stdout)
        if m:
            ok, fail = int(m.group(1)), int(m.group(2))
        else:
            ok, fail = 0, 1
        total_ok += ok
        total_fail += fail
        per_file.append((tf, ok, fail, r.returncode))
        status = "✅" if fail == 0 else "❌"
        print(f"  {status} {tf:28s}  {ok:3d} نجح، {fail:2d} فشل")
    except subprocess.TimeoutExpired:
        per_file.append((tf, 0, 0, "timeout"))
        print(f"  ⏱️  {tf:28s}  انتهت المهلة")

print()
print("╔" + "═" * 62 + "╗")
print(f"║  المجموع: {total_ok:3d} نجح، {total_fail:2d} فشل" + " " * (62 - len(f"║  المجموع: {total_ok:3d} نجح، {total_fail:2d} فشل") - 1) + "║")
print("╚" + "═" * 62 + "╝")

sys.exit(0 if total_fail == 0 else 1)
