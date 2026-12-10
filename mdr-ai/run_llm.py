import os, time

os.environ['HF_HOME'] = '/home/user/mdr-ai/models'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'

import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

MODEL = 'Qwen/Qwen2.5-0.5B-Instruct'
print('=== تحميل Qwen2.5-0.5B محلياً ===', flush=True)
tok = AutoTokenizer.from_pretrained(MODEL)
model = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.bfloat16)
model.eval()
print(f'✓ 494M معامل — بلا إنترنت — بلا مفاتيح', flush=True)
print('=' * 70, flush=True)

TESTS = [
    'اكتب جملتين عن بغداد.',
    'ما هي لغة البرمجة؟ اشرح باختصار.',
    'اكتب لي تحية قصيرة للمطورين العرب.',
]

for i, q in enumerate(TESTS, 1):
    msgs = [{'role': 'user', 'content': q}]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    ids = tok(text, return_tensors='pt')
    t0 = time.time()
    with torch.no_grad():
        out = model.generate(
            **ids, max_new_tokens=120, do_sample=True,
            temperature=0.7, top_p=0.9,
            pad_token_id=tok.eos_token_id,
        )
    gen = tok.decode(out[0][ids['input_ids'].shape[1]:], skip_special_tokens=True)
    sec = time.time() - t0
    ntok = out.shape[1] - ids['input_ids'].shape[1]
    print(f'\n[{i}] سؤال: {q}', flush=True)
    print(f'    رد ({ntok} توكن في {sec:.1f}ث = {ntok/sec:.1f} توكن/ث):', flush=True)
    print(f'    {gen.strip()}', flush=True)

print('\n' + '=' * 70, flush=True)
print('✓ LLM محلي يولّد نثر حر — بلا إنترنت', flush=True)
