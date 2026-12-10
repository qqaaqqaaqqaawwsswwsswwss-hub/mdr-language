"""
MDR AI — خادم HTTP
==================
• GET  /           → الواجهة
• POST /api/qa     → {question, context} → جواب
• POST /api/llm    → {prompt, max_tokens} → نثر حر
• GET  /api/stats  → إحصاءات
• GET  /health     → نبض
"""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(__file__))
import mdr_ai

HOST = '0.0.0.0'
PORT = int(os.environ.get('PORT', 7860))

_pages = {}
_base = os.path.dirname(os.path.abspath(__file__))


def _read(name):
    if name not in _pages:
        with open(os.path.join(_base, name), 'rb') as f:
            _pages[name] = f.read()
    return _pages[name]


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        p = self.path.split('?')[0]
        if p in ('/', '/index.html'):
            self._send(200, _read('index.html'), 'text/html; charset=utf-8')
        elif p == '/health':
            self._send(200, {'ok': True, 'now': int(time.time() * 1000)})
        elif p == '/api/stats':
            self._send(200, mdr_ai.stats())
        else:
            self._send(404, {'ok': False, 'error': 'غير موجود'})

    def do_POST(self):
        p = self.path.split('?')[0]
        n = int(self.headers.get('Content-Length', 0) or 0)
        try:
            data = json.loads(self.rfile.read(n) or b'{}')
        except Exception:
            return self._send(400, {'ok': False, 'error': 'JSON غير صالح'})

        try:
            if p == '/api/qa':
                q = str(data.get('question', '')).strip()
                c = str(data.get('context', '')).strip()
                if not q or not c:
                    return self._send(400, {'ok': False, 'error': 'question و context مطلوبان'})
                if len(c) > 8000:
                    return self._send(400, {'ok': False, 'error': 'النص طويل — الحد 8000 حرف'})
                return self._send(200, {'ok': True, **mdr_ai.qa(q, c)})

            if p == '/api/llm':
                pr = str(data.get('prompt', '')).strip()
                if not pr:
                    return self._send(400, {'ok': False, 'error': 'prompt مطلوب'})
                mx = max(16, min(int(data.get('max_tokens', 64)), 200))
                return self._send(200, {'ok': True, **mdr_ai.llm(pr, max_new_tokens=mx)})

            return self._send(404, {'ok': False, 'error': 'غير موجود'})
        except Exception as e:
            return self._send(500, {'ok': False, 'error': str(e)[:300]})


if __name__ == '__main__':
    print(f'MDR AI — http://{HOST}:{PORT}', flush=True)
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
