import os, time, sys

os.environ['HF_HOME'] = '/home/user/mdr-ai/models'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'

print('=== تنزيل xlm-roberta-base-squad2 ===', flush=True)

t0 = time.time()
from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained('deepset/xlm-roberta-base-squad2')
print(f'✓ tokenizer في {time.time()-t0:.1f}ث', flush=True)

t1 = time.time()
from transformers import AutoModelForQuestionAnswering
model = AutoModelForQuestionAnswering.from_pretrained('deepset/xlm-roberta-base-squad2')
print(f'✓ model في {time.time()-t1:.1f}ث', flush=True)

n = sum(p.numel() for p in model.parameters()) / 1e6
print(f'✓ المعاملات: {n:.1f}M', flush=True)
print('تم', flush=True)
