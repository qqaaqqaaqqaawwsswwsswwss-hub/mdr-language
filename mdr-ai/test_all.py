"""
MDR AI — اختبار شامل (يعمل محلياً وعلى النت)
=============================================
python3 test_all.py [URL]
"""
import json, sys, time, urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:7860'

def call(path, payload=None):
    if payload is None:
        req = urllib.request.Request(BASE + path)
    else:
        req = urllib.request.Request(
            BASE + path, data=json.dumps(payload).encode(),
            headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.status, json.loads(r.read())

print(f'═══ اختبار MDR AI — {BASE} ═══\n')

# ① الصفحة
import urllib.request as ur
with ur.urlopen(BASE + '/', timeout=30) as r:
    html = r.read().decode()
assert 'MDR' in html and 'AI' in html, 'الصفحة ما تحمّلت'
print(f'✓ الصفحة: {len(html)} bytes — عنوان MDR AI')

# ② health
s, d = call('/health')
assert s == 200 and d['ok']
print(f'✓ Health: ok')

# ③ QA عربي — مجموعة اختبارات
QA_TESTS = [
    ('متى تأسست بغداد؟',
     'بغداد عاصمة العراق. تأسست سنة 762 ميلادية على يد الخليفة المنصور.',
     ['762']),
    ('ما هي عملة العراق؟',
     'العراق بلد عربي، عاصمته بغداد، وعملته الدينار العراقي.',
     ['دينار']),
    ('كم عدد اختبارات MDR؟',
     'لغة MDR فيها 250 اختباراً ناجحاً. تعمل على 3 محركات.',
     ['250']),
    ('Who built the Great Pyramid?',
     'The Great Pyramid of Giza was built for pharaoh Khufu around 2560 BC.',
     ['khufu', 'Khufu']),
]

ok = 0
for q, ctx, must in QA_TESTS:
    s, d = call('/api/qa', {'question': q, 'context': ctx})
    ans = d.get('answer', '')
    hit = any(m.lower() in ans.lower() for m in must)
    print(f'  {"✓" if hit else "✗"} {q[:42]:44} → «{ans}» ({d["ms"]}ms)')
    ok += hit

print(f'\n✓ QA: {ok}/{len(QA_TESTS)} صحيحة')

# ④ المخزن المؤقت
s, d = call('/api/qa', {'question': QA_TESTS[0][0], 'context': QA_TESTS[0][1]})
assert d.get('cached'), 'المخزن المؤقت ما اشتغل'
print(f'✓ المخزن المؤقت: يعمل (cached=True)')

# ⑤ LLM (اختياري — بطيء)
print('\n[LLM — بطيء، اختبار ١٦ توكن فقط…]', flush=True)
t0 = time.time()
try:
    s, d = call('/api/llm', {'prompt': 'ما هي بغداد؟', 'max_tokens': 16})
    print(f'✓ LLM: {d["tokens"]} توكن في {time.time()-t0:.0f}ث')
    print(f'  «{d["text"][:100]}»')
except Exception as e:
    print(f'✗ LLM: {e}')

# ⑥ Stats
s, d = call('/api/stats')
print(f'\n✓ الإحصاءات:')
print(f'  QA requests: {d["qa_requests"]}')
print(f'  Cache hits:  {d["cache_hits"]}')
print(f'  مفاتيح:      {d["keys_required"]}')
print(f'  اشتراكات:    {d["subscriptions"]}')
print(f'  إنترنت:      {"مطلوب" if d["internet_required"] else "غير مطلوب"}')

print('\n' + '=' * 50)
print('✅ MDR AI يعمل بنجاح')
