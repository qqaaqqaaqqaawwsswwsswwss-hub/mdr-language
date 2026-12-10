"""
MDR AI 0.1 — محرك AI محلي بلا مفاتيح
=====================================
• QA مستخرج (xlm-roberta-base-squad2) — عربي/إنجليزي — سريع
• LLM توليدي (Qwen2.5-0.5B-Instruct) — نثر حر — بطيء على CPU
• تخزين مؤقت للاستعلامات
• عداد استخدام محلي (شبه لانهائي = بلا سقف مفروض)
• بلا مفاتيح، بلا حسابات، بلا اشتراكات
"""
import os, time, json, hashlib, threading

os.environ.setdefault('HF_HOME', '/home/user/mdr-ai/models')
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'

import torch
from transformers import AutoTokenizer, AutoModelForQuestionAnswering, AutoModelForCausalLM

QA_MODEL = 'deepset/xlm-roberta-base-squad2'
LLM_MODEL = 'Qwen/Qwen2.5-0.5B-Instruct'

_lock_tok = threading.Lock()
_lock_llm = threading.Lock()
_models = {}


def _qa():
    if 'qa_tok' not in _models:
        tok = AutoTokenizer.from_pretrained(QA_MODEL)
        model = AutoModelForQuestionAnswering.from_pretrained(QA_MODEL)
        model.eval()
        _models['qa_tok'] = tok
        _models['qa'] = model
    return _models['qa_tok'], _models['qa']


def _llm():
    if 'llm_tok' not in _models:
        tok = AutoTokenizer.from_pretrained(LLM_MODEL)
        model = AutoModelForCausalLM.from_pretrained(LLM_MODEL, torch_dtype=torch.bfloat16)
        model.eval()
        _models['llm_tok'] = tok
        _models['llm'] = model
    return _models['llm_tok'], _models['llm']


# ─── مخزن مؤقت ───
_cache = {}
_stats = {'qa': 0, 'llm': 0, 'cache_hit': 0, 'started': time.time()}


def qa(question, context, max_len=512):
    """سؤال استخلاصي: يطالع الجواب من النص."""
    key = 'q:' + hashlib.sha256((question + '||' + context).encode()).hexdigest()[:16]
    if key in _cache:
        _stats['cache_hit'] += 1
        return {**_cache[key], 'cached': True}

    tok, model = _qa()
    t0 = time.time()
    with _lock_tok:
        inputs = tok(question, context, return_tensors='pt', truncation=True, max_length=max_len)
        with torch.no_grad():
            out = model(**inputs)
        start = int(torch.argmax(out.start_logits))
        end = int(torch.argmax(out.end_logits)) + 1
        if end <= start:
            end = start + 1
        ids = inputs['input_ids'][0][start:end]
        answer = tok.decode(ids, skip_special_tokens=True).strip()
        conf = float(
            torch.softmax(out.start_logits, -1)[0][start]
            * torch.softmax(out.end_logits, -1)[0][end - 1]
        )
    res = {
        'answer': answer,
        'confidence': round(conf, 4),
        'ms': round((time.time() - t0) * 1000),
        'engine': 'qa',
        'model': QA_MODEL,
    }
    _cache[key] = res
    _stats['qa'] += 1
    return res


def llm(prompt, max_new_tokens=96, temperature=0.7):
    """توليد نثر حر — بطيء جداً على CPU (0.2-0.5 توكن/ث)."""
    key = 'l:' + hashlib.sha256((prompt + str(max_new_tokens)).encode()).hexdigest()[:16]
    if key in _cache:
        _stats['cache_hit'] += 1
        return {**_cache[key], 'cached': True}

    tok, model = _llm()
    t0 = time.time()
    with _lock_llm:
        msgs = [{'role': 'user', 'content': prompt}]
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        ids = tok(text, return_tensors='pt')
        with torch.no_grad():
            out = model.generate(
                **ids,
                max_new_tokens=max_new_tokens,
                do_sample=True,
                temperature=temperature,
                top_p=0.9,
                pad_token_id=tok.eos_token_id,
            )
        ntok = int(out.shape[1] - ids['input_ids'].shape[1])
        text_out = tok.decode(out[0][ids['input_ids'].shape[1]:], skip_special_tokens=True).strip()
    sec = time.time() - t0
    res = {
        'text': text_out,
        'tokens': ntok,
        'sec': round(sec, 1),
        'tok_per_sec': round(ntok / sec, 2) if sec else 0,
        'engine': 'llm',
        'model': LLM_MODEL,
        'note': 'توليد محلي بطيء على CPU — بلا إنترنت',
    }
    _cache[key] = res
    _stats['llm'] += 1
    return res


def stats():
    up = time.time() - _stats['started']
    return {
        'qa_requests': _stats['qa'],
        'llm_requests': _stats['llm'],
        'cache_hits': _stats['cache_hit'],
        'uptime_sec': round(up),
        'cache_size': len(_cache),
        'models': {'qa': QA_MODEL, 'llm': LLM_MODEL},
        'keys_required': 0,
        'subscriptions': 0,
        'internet_required': False,
    }


if __name__ == '__main__':
    print('═══ MDR AI 0.1 — اختبار المحرك ═══\n')

    print('① QA — عربي (سريع):')
    r = qa('متى تأسست بغداد؟',
           'بغداد عاصمة العراق. تأسست سنة 762 ميلادية على يد المنصور. يبلغ سكانها 7 ملايين.')
    print(f"   «{r['answer']}» — ثقة {r['confidence']:.0%} — {r['ms']}ms\n")

    print('② QA — نفس السؤال (ذاكرة مؤقتة):')
    r = qa('متى تأسست بغداد؟',
           'بغداد عاصمة العراق. تأسست سنة 762 ميلادية على يد المنصور. يبلغ سكانها 7 ملايين.')
    print(f"   «{r['answer']}» — cached={r.get('cached')}\n")

    print('③ الإحصاءات:')
    print(json.dumps(stats(), indent=2, ensure_ascii=False))
