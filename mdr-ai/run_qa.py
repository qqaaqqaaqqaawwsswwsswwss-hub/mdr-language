import os, time, json

os.environ['HF_HOME'] = '/home/user/mdr-ai/models'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'

import torch
from transformers import AutoTokenizer, AutoModelForQuestionAnswering

MODEL = 'deepset/xlm-roberta-base-squad2'
tok = AutoTokenizer.from_pretrained(MODEL)
model = AutoModelForQuestionAnswering.from_pretrained(MODEL)
model.eval()
print(f'✓ النموذج محمّل محلياً — 277.5M معامل — بلا إنترنت', flush=True)
print('=' * 70, flush=True)

TESTS = [
    (
        'عربي · بغداد',
        'بغداد هي عاصمة العراق وأكبر مدنها. تقع على ضفاف نهر دجلة. '
        'يبلغ عدد سكانها أكثر من سبعة ملايين نسمة. تأسست سنة 762 ميلادية.',
        'متى تأسست بغداد؟',
    ),
    (
        'عربي · العراق',
        'العراق بلد عربي يقع في غرب آسيا. عاصمته بغداد، وعملته الدينار العراقي. '
        'يبلغ عدد سكانه نحو 43 مليون نسمة. لغته الرسمية العربية والكردية.',
        'ما هي عملة العراق؟',
    ),
    (
        'عربي · MDR (سؤال عن مشروعك)',
        'لغة MDR هي لغة برمجة عربية كاملة. أنشأها المطور لكتابة البرامج بالعربية. '
        'تحتوي على 250 اختباراً ناجحاً، وتعمل على ثلاثة محركات: المفسّر والـVM والمتصفح. '
        'إصدارها الحالي 5.4.',
        'كم عدد اختبارات لغة MDR؟',
    ),
    (
        'إنجليزي · Pyramids',
        'The Great Pyramid of Giza was built around 2560 BC for the pharaoh Khufu. '
        'It stood as the tallest man-made structure for over 3800 years.',
        'Who was the Great Pyramid built for?',
    ),
]

for i, (label, ctx, q) in enumerate(TESTS, 1):
    t0 = time.time()
    inputs = tok(q, ctx, return_tensors='pt', truncation=True, max_length=512)
    with torch.no_grad():
        out = model(**inputs)
    start = torch.argmax(out.start_logits)
    end = torch.argmax(out.end_logits) + 1
    ans = tok.decode(inputs['input_ids'][0][start:end], skip_special_tokens=True)
    conf = float(torch.softmax(out.start_logits, -1)[0][start] * torch.softmax(out.end_logits, -1)[0][end - 1])
    ms = (time.time() - t0) * 1000

    print(f'\n[{i}] {label}', flush=True)
    print(f'    سؤال: {q}', flush=True)
    print(f'    جواب: «{ans}»', flush=True)
    print(f'    ثقة: {conf:.1%}  |  زمن: {ms:.0f}ms  |  بلا إنترنت', flush=True)

print('\n' + '=' * 70, flush=True)
print('✓ أربعة أسئلة — ثلاثة عربية وواحد إنجليزي — كلها من نفس النموذج المحلي', flush=True)
