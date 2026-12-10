"""
MDR AI 1.1 — خادم محصّن
========================
طبقات الحماية:
• Token Bucket لكل IP (30 req/min، 3 llm/min)
• حجب أنماط هجوم (XSS/SQLi/traversal)
• حد حجم Body (32KB chat، 128KB llm)
• حد طول النص المرجعي (8000)
• قتل LLM تلقائي لو >2 طلب منتظر
• ترويسات أمان كاملة
• منع كشف server header
• Honeypot paths بافتراضية
"""
import json, os, re, sys, time, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_fast as E

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get('PORT', 7860))

# ═══ إعدادات ═══
MAX_BODY_CHAT = 32 * 1024
MAX_BODY_LLM = 128 * 1024
MAX_MSG = 2000
MAX_CTX = 8000
LLM_MAX_WAITING = 2
RATE_WINDOW = 60_000
RATE_LIMITS = {'chat': 40, 'qa': 40, 'llm': 3, 'stats': 60, 'health': 60}
GLOBAL_LLM_GUARD = threading.BoundedSemaphore(1)

_pages = {}
_rate = {}
_rate_lock = threading.Lock()
_llm_pending = 0
_block_log = []

BAD_PATTERNS = [
    re.compile(r'<script', re.I),
    re.compile(r'javascript:', re.I),
    re.compile(r'on(error|load|click|mouseover)\s*=', re.I),
    re.compile(r'union\s+select', re.I),
    re.compile(r'etc/passwd', re.I),
    re.compile(r'base64_decode\(', re.I),
    re.compile(r'\$\{jndi:', re.I),
    re.compile(r'\.\./'),
    re.compile(r'%00'),
    re.compile(r'eval\(', re.I),
]

HONEY_PATHS = {'/.env', '/.git/config', '/wp-login.php', '/wp-admin', '/phpmyadmin',
               '/config.php', '/admin', '/backup', '/.aws', '/server-status',
               '/actuator', '/console', '/debug', '/xmlrpc.php', '/shell', '/cgi-bin'}


def page(name):
    if name not in _pages:
        with open(os.path.join(BASE, name), 'rb') as f:
            _pages[name] = f.read()
    return _pages[name]


def _ip(req):
    xff = req.headers.get('X-Forwarded-For', '')
    if xff:
        return xff.split(',')[0].strip()
    cf = req.headers.get('CF-Connecting-IP', '')
    if cf:
        return cf
    return req.client_address[0]


def _rate_ok(key, limit):
    now = time.time() * 1000
    with _rate_lock:
        e = _rate.get(key)
        if not e or now - e['t'] > RATE_WINDOW:
            _rate[key] = {'t': now, 'n': 1}
            return True
        e['n'] += 1
        if len(_rate) > 5000:
            keep = {k: v for k, v in _rate.items() if now - v['t'] < RATE_WINDOW}
            _rate.clear(); _rate.update(keep)
        return e['n'] <= limit


def _bad(s):
    return any(p.search(s) for p in BAD_PATTERNS)


SEC_HEADERS = {
    'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https://innovations-marshall-cab-vernon.trycloudflare.com; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    'Strict-Transport-Security': 'max-age=63072000; includeSubDomains; preload',
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'geolocation=(), microphone=(), camera=(), payment=(), usb=()',
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Resource-Policy': 'same-origin',
    'X-Permitted-Cross-Domain-Policies': 'none',
}


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'mdr'
    sys_version = ''

    def log_message(self, *a):
        pass

    def version_string(self):
        return 'mdr'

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
            for k, v in SEC_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in SEC_HEADERS.items():
            self.send_header(k, v)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        ip = _ip(self)
        p = urlsplit(self.path).path
        try:
            if any(p == h or p.startswith(h.rstrip('/') + '/') or p.startswith(h) for h in HONEY_PATHS):
                time.sleep(0.8)
                return self._send(200, '{"ok":true}', 'application/json')
            if not _rate_ok(f'g:{ip}', 120):
                return self._send(429, {'ok': False, 'error': 'طلبات كثيرة'})
            if p in ('/', '/index.html'):
                return self._send(200, page('chat.html'), 'text/html; charset=utf-8')
            if p == '/health':
                return self._send(200, {'ok': True, 'now': int(time.time() * 1000)})
            if p == '/api/stats':
                return self._send(200, E.stats())
            return self._send(404, {'ok': False, 'error': 'غير موجود'})
        except Exception as ex:
            return self._send(500, {'ok': False, 'error': str(ex)[:200]})

    def do_POST(self):
        global _llm_pending
        ip = _ip(self)
        p = urlsplit(self.path).path

        cl = int(self.headers.get('Content-Length', 0) or 0)
        lim = MAX_BODY_LLM if p == '/api/llm' else MAX_BODY_CHAT
        if cl > lim:
            return self._send(413, {'ok': False, 'error': f'الحجم كبير — الحد {lim // 1024}KB'})
        if cl == 0:
            return self._send(400, {'ok': False, 'error': 'body فارغ'})

        try:
            raw = self.rfile.read(cl)
            d = json.loads(raw or b'{}')
        except Exception:
            return self._send(400, {'ok': False, 'error': 'JSON غير صالح'})

        # ═══ المحادثة ═══
        if p == '/api/chat':
            if not _rate_ok(f'chat:{ip}', RATE_LIMITS['chat']):
                return self._send(429, {'ok': False, 'error': 'طلبات كثيرة — انتظر'})
            msg = str(d.get('message', '')).strip()
            ctx = str(d.get('context', '')).strip()
            if not msg:
                return self._send(400, {'ok': False, 'error': 'الرسالة فارغة'})
            if len(msg) > MAX_MSG:
                return self._send(400, {'ok': False, 'error': f'الرسالة طويلة (الحد {MAX_MSG})'})
            if len(ctx) > MAX_CTX:
                return self._send(400, {'ok': False, 'error': f'النص طويل (الحد {MAX_CTX})'})
            if _bad(msg) or _bad(ctx):
                time.sleep(0.5)
                return self._send(403, {'ok': False, 'error': 'محتوى مرفوض'})

            r = E.rules_engine(msg)
            if r:
                E._stats['rules'] += 1
                return self._send(200, {'ok': True, 'kind': 'answer', **r})
            if ctx:
                r = E.qa(msg, ctx)
                return self._send(200, {'ok': True, 'kind': 'answer', **r})
            return self._send(200, {
                'ok': True, 'kind': 'need_context',
                'answer': 'أحتاج نصاً لأستخرج منه الجواب',
                'explain': 'أضف النص عبر زر 📄 في الأعلى، أو فعّل «توليد نثر».',
                'engine': 'router', 'confidence': 0, 'ms': 1,
            })

        # ═══ QA ═══
        if p == '/api/qa':
            if not _rate_ok(f'qa:{ip}', RATE_LIMITS['qa']):
                return self._send(429, {'ok': False, 'error': 'طلبات كثيرة'})
            q = str(d.get('question', '')).strip()
            c = str(d.get('context', '')).strip()
            if not q or not c:
                return self._send(400, {'ok': False, 'error': 'question و context مطلوبان'})
            if len(c) > MAX_CTX:
                return self._send(400, {'ok': False, 'error': 'النص طويل'})
            if _bad(q) or _bad(c):
                return self._send(403, {'ok': False, 'error': 'محتوى مرفوض'})
            return self._send(200, {'ok': True, **E.qa(q, c)})

        # ═══ LLM (حماية CPU) ═══
        if p == '/api/llm':
            if not _rate_ok(f'llm:{ip}', RATE_LIMITS['llm']):
                return self._send(429, {'ok': False, 'error': 'توليد كثير — ٣/دقيقة فقط (حماية CPU)'})
            if _llm_pending >= LLM_MAX_WAITING:
                return self._send(503, {'ok': False, 'error': 'الخادم مشغول — جرّب بعد دقيقة',
                                        'retry': 60})
            pr = str(d.get('prompt', '')).strip()
            if not pr or len(pr) > 1000:
                return self._send(400, {'ok': False, 'error': 'prompt مطلوب (الحد ١٠٠٠)'})
            if _bad(pr):
                return self._send(403, {'ok': False, 'error': 'محتوى مرفوض'})
            mx = max(8, min(int(d.get('max_tokens', 48)), 160))
            _llm_pending += 1
            try:
                return self._send(200, {'ok': True, **E.llm(pr, max_new_tokens=mx)})
            finally:
                _llm_pending -= 1

        return self._send(404, {'ok': False, 'error': 'غير موجود'})


if __name__ == '__main__':
    print(f'MDR AI 1.1 (محصّن) — http://0.0.0.0:{PORT}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', PORT), H).serve_forever()
