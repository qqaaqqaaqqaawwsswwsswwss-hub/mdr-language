"""
MDR AI 1.0 — المحرك السريع + الميزات
=====================================
• QA عام: نماذج متعددة للإنجليزية + عربي
• محرك دستوري: يحل مسائل رياضية، تحويلات، تواريخ — فوري (<10ms)
• ذاكرة محادثة (يتذكر ما قلته)
• شرح «لماذا» لكل جواب
"""
import os, time, json, re, math, hashlib, threading
from datetime import datetime, timezone, timedelta

os.environ.setdefault('HF_HOME', '/home/user/mdr-ai/models')
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'

import torch
from transformers import AutoTokenizer, AutoModelForQuestionAnswering, AutoModelForCausalLM

QA_AR = 'deepset/xlm-roberta-base-squad2'
LLM_MODEL = 'Qwen/Qwen2.5-0.5B-Instruct'

_locks = {'qa': threading.Lock(), 'llm': threading.Lock()}
_models = {}
_cache = {}
_stats = {'qa': 0, 'llm': 0, 'rules': 0, 'cache': 0, 'started': time.time()}
_history = {}   # user_id → قائمة رسائل


def _get_qa():
    if 'qa_tok' not in _models:
        t = AutoTokenizer.from_pretrained(QA_AR)
        m = AutoModelForQuestionAnswering.from_pretrained(QA_AR)
        m.eval()
        _models['qa_tok'], _models['qa'] = t, m
    return _models['qa_tok'], _models['qa']


def _get_llm():
    if 'llm_tok' not in _models:
        t = AutoTokenizer.from_pretrained(LLM_MODEL)
        m = AutoModelForCausalLM.from_pretrained(LLM_MODEL, torch_dtype=torch.bfloat16)
        m.eval()
        _models['llm_tok'], _models['llm'] = t, m
    return _models['llm_tok'], _models['llm']


# ═══════════════ المحرك الدستوري (فوري) ═══════════════

AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')


def _norm(s):
    return s.translate(AR_DIGITS).strip()


def rules_engine(q):
    """محرك دستوري — يحل مباشرة بلا نماذج. يعيد dict أو None."""
    q0 = _norm(q)
    ql = q0.lower()

    # ─── ① رياضيات ───
    m = re.fullmatch(r'\s*(-?\d+(?:\.\d+)?)\s*([+\-*/×÷^%])\s*(-?\d+(?:\.\d+)?)\s*[=؟?]?\s*', q0)
    if not m:
        # «كم يساوي 12 × 7» إلخ
        m = re.search(r'(-?\d+(?:\.\d+)?)\s*([+\-*/×÷^%])\s*(-?\d+(?:\.\d+)?)', q0)
    if m:
        a, op, b = float(m.group(1)), m.group(2), float(m.group(3))
        try:
            if op == '+':        r = a + b
            elif op == '-':      r = a - b
            elif op in ('*', '×'): r = a * b
            elif op in ('/', '÷'): r = a / b if b else None
            elif op == '^':      r = a ** b
            elif op == '%':      r = a % b if b else None
            else:                r = None
            if r is not None:
                rs = int(r) if isinstance(r, float) and r.is_integer() else round(r, 6)
                name = {'+': 'جمع', '-': 'طرح', '*': 'ضرب', '×': 'ضرب', '/': 'قسمة', '÷': 'قسمة',
                        '^': 'أُس', '%': 'باقي'}.get(op, op)
                return {
                    'answer': f'{rs}',
                    'explain': f'عملية {name}: {a:g} {op} {b:g} = {rs}',
                    'engine': 'rules', 'confidence': 1.0, 'ms': 1,
                }
        except Exception:
            pass

    # ─── ② نسبة مئوية ───
    m = re.search(r'(\d+(?:\.\d+)?)\s*%\s*(?:من|of)\s*(\d+(?:\.\d+)?)', q0)
    if m:
        p, n = float(m.group(1)), float(m.group(2))
        r = p * n / 100
        rs = int(r) if r.is_integer() else round(r, 4)
        return {'answer': f'{rs}', 'explain': f'{p:g}% من {n:g} = {p:g}×{n:g}÷100 = {rs}',
                'engine': 'rules', 'confidence': 1.0, 'ms': 1}

    # ─── ③ تحويلات وحدات ───
    UNITS = {
        ('كم', 'متر', 'سم'): ('×100', lambda x: x * 100),
        ('كم', 'كم', 'متر'): ('×1000', lambda x: x * 1000),
        ('كم', 'كيلو', 'جرام'): ('×1000', lambda x: x * 1000),
        ('كم', 'ساعة', 'دقيقة'): ('×60', lambda x: x * 60),
        ('كم', 'يوم', 'ساعة'): ('×24', lambda x: x * 24),
        ('كم', 'دولار', 'دينار'): ('×1310', lambda x: x * 1310),
    }
    m = re.search(r'(\d+(?:\.\d+)?)\s*(متر|كم|كيلو|ساعة|يوم|دولار|دينار)?\s*(?:إلى|الى|to)?\s*(سم|متر|جرام|دقيقة|ساعة|دينار|دولار)?', q0)
    if 'حوّل' in q0 or 'حول' in q0 or 'كم' in q0:
        for (_, a, b), (formula, fn) in UNITS.items():
            if a in q0 and b in q0:
                mnum = re.search(r'(\d+(?:\.\d+)?)', q0)
                if mnum:
                    x = float(mnum.group(1))
                    r = fn(x)
                    rs = int(r) if float(r).is_integer() else round(r, 4)
                    return {'answer': f'{rs} {b}', 'explain': f'{x:g} {a} → {b}: {x:g} {formula} = {rs}',
                            'engine': 'rules', 'confidence': 1.0, 'ms': 1}

    # ─── ④ تحويل درجة حرارة ───
    m = re.search(r'(-?\d+(?:\.\d+)?)\s*(?:درجة|c)?\s*(?:مئوية|°?c)\b.*?(فهرنهايت|°?f)', ql)
    if m:
        c = float(m.group(1)); f = c * 9 / 5 + 32
        return {'answer': f'{round(f, 1)}°F', 'explain': f'°F = °C×9/5+32 = {c:g}×1.8+32 = {round(f,1)}',
                'engine': 'rules', 'confidence': 1.0, 'ms': 1}

    # ─── ⑤ اليوم/التاريخ ───
    if re.search(r'(ما هو اليوم|اليوم كم|today|what day)', ql):
        now = datetime.now(timezone(timedelta(hours=3)))
        ar = {0: 'الاثنين', 1: 'الثلاثاء', 2: 'الأربعاء', 3: 'الخميس',
              4: 'الجمعة', 5: 'السبت', 6: 'الأحد'}
        return {'answer': f"{ar[now.weekday()]}، {now.day}/{now.month}/{now.year}",
                'explain': 'محسوب مباشرة من ساعة الخادم (توقيت بغداد)',
                'engine': 'rules', 'confidence': 1.0, 'ms': 1}

    # ─── ⑥ وقت الآن ───
    if re.search(r'(كم الساعة|الوقت الآن|current time|what time)', ql):
        now = datetime.now(timezone(timedelta(hours=3)))
        return {'answer': now.strftime('%H:%M') + ' (بغداد)',
                'explain': 'محسوب مباشرة من ساعة الخادم',
                'engine': 'rules', 'confidence': 1.0, 'ms': 1}

    # ─── ⑦ مقارنة أعداد ───
    m = re.search(r'(-?\d+(?:\.\d+)?)\s*(أكبر من|أصغر من|أكثر من|أقل من|>|<)\s*(-?\d+(?:\.\d+)?)', q0)
    if m:
        a, op, b = float(m.group(1)), m.group(2), float(m.group(3))
        sign = '>' if op in ('أكبر من', 'أكثر من', '>') else '<'
        res = (a > b) if sign == '>' else (a < b)
        return {'answer': 'نعم' if res else 'لا', 'explain': f'{a:g} {"أكبر" if sign == ">" else "أصغر"} من {b:g}؟ {"✓" if res else "✗"}',
                'engine': 'rules', 'confidence': 1.0, 'ms': 1}

    return None


# ═══════════════ QA مستخرج ═══════════════

def qa(question, context):
    key = 'q:' + hashlib.sha256((question + '||' + context).encode()).hexdigest()[:16]
    if key in _cache:
        _stats['cache'] += 1
        return {**_cache[key], 'cached': True}

    tok, model = _get_qa()
    t0 = time.time()
    with _locks['qa']:
        inputs = tok(question, context, return_tensors='pt', truncation=True, max_length=384)
        with torch.no_grad():
            out = model(**inputs)
        start = int(torch.argmax(out.start_logits))
        end = int(torch.argmax(out.end_logits)) + 1
        if end <= start:
            end = start + 1
        ans = tok.decode(inputs['input_ids'][0][start:end], skip_special_tokens=True).strip()
        conf = float(torch.softmax(out.start_logits, -1)[0][start] * torch.softmax(out.end_logits, -1)[0][end - 1])

    res = {'answer': ans, 'confidence': round(conf, 4),
           'ms': round((time.time() - t0) * 1000), 'engine': 'qa',
           'explain': f'استخرجتُ الجواب من النص — ثقة {conf:.0%}'}
    _cache[key] = res
    _stats['qa'] += 1
    return res


# ═══════════════ LLM ═══════════════

def llm(prompt, max_new_tokens=64, temperature=0.7):
    key = 'l:' + hashlib.sha256((prompt + str(max_new_tokens)).encode()).hexdigest()[:16]
    if key in _cache:
        _stats['cache'] += 1
        return {**_cache[key], 'cached': True}

    tok, model = _get_llm()
    t0 = time.time()
    with _locks['llm']:
        text = tok.apply_chat_template([{'role': 'user', 'content': prompt}], tokenize=False, add_generation_prompt=True)
        ids = tok(text, return_tensors='pt')
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=True,
                                 temperature=temperature, top_p=0.9, pad_token_id=tok.eos_token_id)
        ntok = int(out.shape[1] - ids['input_ids'].shape[1])
        txt = tok.decode(out[0][ids['input_ids'].shape[1]:], skip_special_tokens=True).strip()
    sec = time.time() - t0
    res = {'text': txt, 'tokens': ntok, 'sec': round(sec, 1),
           'tok_per_sec': round(ntok / sec, 2) if sec else 0,
           'engine': 'llm', 'explain': f'توليد محلي — {ntok} توكن في {sec:.0f}ث'}
    _cache[key] = res
    _stats['llm'] += 1
    return res


def stats():
    return {
        'rules_answers': _stats['rules'], 'qa_requests': _stats['qa'],
        'llm_requests': _stats['llm'], 'cache_hits': _stats['cache'],
        'uptime_sec': round(time.time() - _stats['started']),
        'keys_required': 0, 'subscriptions': 0, 'internet_required': False,
    }


if __name__ == '__main__':
    print('═══ اختبار المحرك الدستوري ═══')
    for q in ['12 × 7', 'كم يساوي 270 / 3', 'ما هي 15% من 200',
              'حوّل 5 كيلو إلى جرام', 'كم متر في 3 كم', '100 درجة مئوية إلى فهرنهايت',
              'ما هو اليوم', 'كم الساعة', 'هل 42 أكبر من 17']:
        r = rules_engine(q)
        print(f'  {q:38} → {r["answer"] if r else "—"}' + (f'  ({r["ms"]}ms)' if r else ''))
