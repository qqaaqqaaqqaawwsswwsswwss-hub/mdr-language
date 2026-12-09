# MDR Language v5.2 — دليل الملفات

**كل ما يتعلق بالغة في هذا المجلد.** مشروع قيد التطوير، غير إنتاجي.

**v5.2:** Generics + REPL + Debugger — 250 اختباراً، صفر فشل.

## الكود الأساسي

| الملف | الأسطر | الوصف |
|-------|--------|-------|
| `mdr.py` | 2,251 | المحلل اللفظي، النحوي، المفسّر الشجري، فحص الآثار، العهود، `par`، `include`، SQLite |
| `mdr_types.py` | 828 | فاحص الأنواع الثابتة (هيندلي-ميلنر) — جديد في 5.0 |
| `mdr_tools.py` | 310 | أدوات CLI: check / json / ast / tokens / types / fmt — جديد في 5.0 |
| `bytecode.py` | 623 | مترجم bytecode + VM + Optimizer |
| `bridges.py` | 640 | جسور C / Rust / Go / Node / Python |
| `mdr_repl.py` | 324 | **REPL تفاعلي** — جديد 5.2 |
| `mdr_debug.py` | 270 | **مصحح أخطاء** — breakpoints، متغيرات، تتبع — جديد 5.2 |
| `run.sh` | — | سكربت التثبيت والتشغيل |

## الاختبارات — 250 اختباراً، صفر فشل

| الملف | العدد |
|-------|-------|
| `tests/test_mdr.py` | 22 |
| `tests/test_bridges.py` | 21 |
| `tests/test_v3_features.py` | 20 |
| `tests/test_v4_security.py` | 26 |
| `tests/test_v5_penetration.py` | 39 |
| `tests/test_v5_types.py` | 42 |
| `tests/test_v5_tools.py` | 29 |
| `tests/test_v52_features.py` | 27 |
| **المجموع** | **250** |

```bash
python3 tests/run_all.py     # 16 ثانية
```

## الأمثلة — 15 ملف

`hello` · `types_demo` · `match_demo` · `contracts` · `history` · `par` ·
`bridges` · `multi-lang` · `full-stack` · `include_demo` · `db_demo` ·
`bytecode_demo` · `generics_demo`

## الإصدارات — `releases/`

| الملف | الوصف |
|-------|-------|
| `MDR-Language-v50.zip` | 80,709 B — الإصدار الحالي |
| `MDR-Language-v41.zip` | 64,490 B |
| `MDR-Language-v4.zip` | 59,723 B |
| `MDR-Language.zip` | 45,637 B — v3 |
| `AZM-Language.zip` | 20,231 B — الاسم القديم |
| `MDR-Audit-Prompt.md` | برومبت التدقيق الأمني |

## الروابط

- **الكود (خاص):** https://github.com/qqaaqqaaqqaawwsswwsswwss-hub/mdr-language
- **الصفحة العامة:** https://qqaaqqaaqqaawwsswwsswwss-hub.github.io/mdr/
- **الفيديو:** https://drive.google.com/file/d/1CBP8SLj2ukYK81kXZOnDfJULJA3DVZkN/view

## الحالة — بصراحة

| المكوّن | الإنجاز |
|---------|---------|
| المحلل اللفظي والنحوي | 100% |
| فحص الآثار | 100% |
| بيئة العزل (sandbox) | 100% |
| مفسّر + VM | 100% |
| جسور 5 لغات | 100% |
| SQLite · include · match | 100% |
| التزامن | 38% (GIL) |
| نظام الأنواع | 70% (بلا Generics) |
| أدوات التطوير | 45% (بلا LSP) |
| Backend أصلي | 0% |

**نيست إنتاجية.** ليست بديلاً عن Python / Rust / C.
