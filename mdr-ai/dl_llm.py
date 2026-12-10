import os, time

os.environ['HF_HOME'] = '/home/user/mdr-ai/models'

print('=== تنزيل Qwen2.5-0.5B-Instruct (LLM يولّد نثر حر) ===', flush=True)
t0 = time.time()

from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained('Qwen/Qwen2.5-0.5B-Instruct')
print(f'✓ tokenizer في {time.time()-t0:.1f}ث', flush=True)

t1 = time.time()
from transformers import AutoModelForCausalLM
model = AutoModelForCausalLM.from_pretrained('Qwen/Qwen2.5-0.5B-Instruct', torch_dtype='float32')
print(f'✓ model في {time.time()-t1:.1f}ث', flush=True)

n = sum(p.numel() for p in model.parameters()) / 1e6
print(f'✓ المعاملات: {n:.1f}M', flush=True)
print('تم', flush=True)
