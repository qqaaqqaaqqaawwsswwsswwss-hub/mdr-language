# MDR AI 0.1 — ذكاء اصطناعي محلي عربي

**بلا مفاتيح · بلا اشتراكات · بلا إنترنت · رخصة MIT**

## المحركان

| النموذج | المعاملات | المهمة | السرعة (CPU) |
|---|---:|---|---|
| `deepset/xlm-roberta-base-squad2` | 277M | سؤال-وجواب استخلاصي (عربي/إنجليزي) | ~1-2 ثانية ⚡ |
| `Qwen/Qwen2.5-0.5B-Instruct` | 494M | توليد نثر حر | ~0.3 توكن/ث 🐢 |

## التشغيل

```bash
pip install torch transformers sentencepiece protobuf

# تنزيل النماذج مرة واحدة
python3 dl_model.py   # QA (277MB)
python3 dl_llm.py     # LLM (1GB)

# تشغيل الخادم
python3 server.py
# → http://0.0.0.0:7860
```

## واجهات API

```bash
# سؤال-وجواب
curl -X POST http://localhost:7860/api/qa \
  -H 'Content-Type: application/json' \
  -d '{"question":"متى تأسست بغداد؟","context":"بغداد... تأسست سنة 762 ميلادية."}'

# توليد نثر
curl -X POST http://localhost:7860/api/llm \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"اكتب جملة عن بغداد","max_tokens":32}'

# إحصاءات
curl http://localhost:7860/api/stats
```

## نتائج موثّقة (اختبار فعلي)

```
✓ متى تأسست بغداد؟              → «762 ميلادية»
✓ ما هي عملة العراق؟            → «الدينار العراقي»
✓ كم عدد اختبارات MDR؟          → «250»
✓ Who built the Great Pyramid? → «pharaoh Khufu»

QA: 4/4 صحيحة · المخزن المؤقت ✓ · LLM ✓
```

## لماذا هذان النموذجان؟

**البيئة هنا CPU بذاكرة 1.9GB.** أي LLM أكبر ينقتل (Out of Memory):
- `Qwen 0.5B` float32 = 2GB → **Killed**
- `Qwen 0.5B` bfloat16 = 358MB → **يعمل ✓** لكن بطيء (0.3 tok/s)

QA نموذج صغير متخصص → سريع ودقيق على مهمته.

## الترخيص

MIT — الكود والنماذج (xlm-roberta: MIT · Qwen2.5: Apache 2.0)
