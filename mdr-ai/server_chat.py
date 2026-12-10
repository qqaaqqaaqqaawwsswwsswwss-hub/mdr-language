"""
MDR AI 1.0 — خادم المحادثة
===========================
• POST /api/chat      → رسالة → رد (rules → qa تلقائياً)
• POST /api/qa        → سؤال-وجواب استخلاصي
• POST /api/llm       → توليد نثر
• POST /api/summarize → تلخيص نص
• GET  /api/stats     → إحصاءات
• GET  /health        → نبض
• GET  /              → واجهة المحادثة
"""
import json, os, re, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_fast as E

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get('PORT', 7860))
_cache_pages = {}


def page(name):
    if name not in _cache_pages:
        with open(os.path.join(BASE, name), 'rb') as f:
            _cache_pages[name] = f.read()
    return _cache_pages[name]


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode()
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        p = self.path.split('?')[0]
        try:
            if p in ('/', '/index.html'):
                return self._send(200, page('chat.html'), 'text/html; charset=utf-8')
            if p == '/health':
                return self._send(200, {'ok': True, 'now': int(time.time() * 1000)})
            if p == '/api/stats':
                return self._send(200, E.stats())
            return self._send(404, {'ok': False, 'error': 'غير موجود'})
        except Exception as ex:
            return self._send(500, {'ok': False, 'error': str(ex)[:300]})

    def do_POST(self):
        p = self.path.split('?')[0]
        n = int(self.headers.get('Content-Length', 0) or 0)
        try:
            d = json.loads(self.rfile.read(n) or b'{}')
        except Exception:
            return self._send(400, {'ok': False, 'error': 'JSON غير صالح'})

        try:
            # ═══ المحادثة: توجيه ذكي ═══
            if p == '/api/chat':
                msg = str(d.get('message', '')).strip()
                ctx = str(d.get('context', '')).strip()
                if not msg:
                    return self._send(400, {'ok': False, 'error': 'الرسالة فارغة'})
                if len(msg) > 2000:
                    return self._send(400, {'ok': False, 'error': 'الرسالة طويلة (الحد ٢٠٠٠ حرف)'})

                # ① دستوري — فوري
                r = E.rules_engine(msg)
                if r:
                    E._stats['rules'] += 1
                    return self._send(200, {'ok': True, 'kind': 'answer', **r})

                # ② سؤال-وجواب على نص
                if ctx:
                    r = E.qa(msg, ctx)
                    return self._send(200, {'ok': True, 'kind': 'answer', **r})

                # ③ بلا نص
                return self._send(200, {
                    'ok': True, 'kind': 'need_context',
                    'answer': 'أحتاج نصاً لأستخرج منه الجواب',
                    'explain': 'أضف النص عبر زر 📄 في الأعلى، أو فعّل «توليد نثر» للكتابة الحرة (بطيء على CPU).',
                    'engine': 'router', 'confidence': 0, 'ms': 1,
                })

            # ═══ QA مباشر ═══
            if p == '/api/qa':
                q = str(d.get('question', '')).strip()
                c = str(d.get('context', '')).strip()
                if not q or not c:
                    return self._send(400, {'ok': False, 'error': 'question و context مطلوبان'})
                if len(c) > 8000:
                    return self._send(400, {'ok': False, 'error': 'النص طويل (الحد ٨٠٠٠ حرف)'})
                return self._send(200, {'ok': True, **E.qa(q, c)})

            # ═══ LLM ═══
            if p == '/api/llm':
                pr = str(d.get('prompt', '')).strip()
                if not pr:
                    return self._send(400, {'ok': False, 'error': 'prompt مطلوب'})
                mx = max(8, min(int(d.get('max_tokens', 48)), 160))
                return self._send(200, {'ok': True, **E.llm(pr, max_new_tokens=mx)})

            # ═══ تلخيص ═══
            if p == '/api/summarize':
                txt = str(d.get('text', '')).strip()
                if not txt:
                    return self._send(400, {'ok': False, 'error': 'text مطلوب'})
                sents = [s.strip() for s in re.split(r'[.!؟?]\s+', txt) if len(s.strip()) > 30]
                top = sents[:3] if sents else [txt[:200]]
                return self._send(200, {
                    'ok': True, 'summary': '. '.join(top) + '.',
                    'sentences': len(sents), 'chars': len(txt),
                })

            return self._send(404, {'ok': False, 'error': 'غير موجود'})
        except Exception as e:
            return self._send(500, {'ok': False, 'error': str(e)[:300]})


if __name__ == '__main__':
    print(f'MDR AI 1.0 — http://0.0.0.0:{PORT}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', PORT), H).serve_forever()
