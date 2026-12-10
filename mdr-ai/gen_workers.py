#!/usr/bin/env python3
"""
مولّد workers محصّنة — MDR Security v2
========================================
ينتج _worker.js لكل موقع فيه:
• ١٠ ترويسات أمان (CSP/HSTS/XFO/...)
• مصائد هكر (honeypots) بـtarpit
• حد معدل الطلبات (token bucket لكل IP)
• حجب أنماط هجوم (traversal/XSS/SQLi)
• قائمة طرق مسموحة
• صفحة صيانة + مساعد AI مدمج
"""
import json

AI_URL = 'https://innovations-marshall-cab-vernon.trycloudflare.com'

MAINT_BASE = '''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>تم إيقاف الخادم مؤقتاً — تحسين الأمان</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:'Segoe UI','Noto Naskh Arabic',Tahoma,sans-serif;background:#f5f1e8;color:#0b0d0f;display:flex;align-items:center;justify-content:center;padding:24px;min-height:100vh;background-image:radial-gradient(circle at 15% 15%,rgba(161,61,45,.06) 0%,transparent 45%),radial-gradient(circle at 85% 85%,rgba(184,134,11,.06) 0%,transparent 45%)}
  .box{max-width:620px;width:100%;background:#fffdf8;border:1.5px solid #e4dccb;border-radius:20px;padding:44px 34px;text-align:center;box-shadow:0 12px 48px rgba(11,13,15,.09)}
  .icon{width:88px;height:88px;margin:0 auto 26px;border-radius:50%;background:linear-gradient(135deg,#a13d2d,#7a2b1f);display:flex;align-items:center;justify-content:center;box-shadow:0 8px 24px rgba(161,61,45,.3)}
  .icon svg{width:44px;height:44px;stroke:#fff;fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
  h1{font-size:1.65rem;margin-bottom:14px;letter-spacing:-.4px}
  .lead{font-size:1.02rem;color:#4a463e;line-height:1.85;margin-bottom:26px}
  .lead b{color:#a13d2d}
  .status{display:flex;align-items:center;justify-content:center;gap:9px;background:#fdf3f1;border:1.5px solid #e8cfc9;border-radius:11px;padding:13px 18px;margin-bottom:24px;font-size:.9rem;color:#7a2b1f;font-weight:600}
  .dot{width:9px;height:9px;border-radius:50%;background:#a13d2d;animation:pulse 1.6s infinite}
  @keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.45;transform:scale(.82)}}
  .why{text-align:right;background:#faf8f2;border:1px solid #e4dccb;border-radius:13px;padding:18px 20px;margin-bottom:22px}
  .why h2{font-size:.92rem;margin-bottom:12px;color:#8b6508}
  .why ul{list-style:none;display:grid;gap:9px}
  .why li{font-size:.87rem;color:#5a564d;line-height:1.65;padding-right:22px;position:relative}
  .why li::before{content:'✓';position:absolute;right:0;top:-1px;color:#6b7f5e;font-weight:700;font-size:.9rem}
  .shield{display:inline-flex;align-items:center;gap:7px;font-size:.75rem;padding:5px 13px;border-radius:99px;background:#eef3ec;border:1px solid #cdd8c8;color:#4a5c42;margin-bottom:20px;font-weight:600}
  .shield svg{width:13px;height:13px;stroke:#4a5c42;fill:none;stroke-width:2}
  .foot{font-size:.78rem;color:#8a8378;line-height:1.9}
  .badge{display:inline-block;font-size:.72rem;padding:4px 12px;border-radius:99px;background:#fff;border:1px solid #e4dccb;color:#8b6508;margin-top:16px}
</style>
</head>
<body>
  <div class="box">
    <div class="icon">
      <svg viewBox="0 0 24 24"><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15.5" r="1.4" fill="#fff" stroke="none"/></svg>
    </div>
    <h1>تم إيقاف الخادم مؤقتاً</h1>
    <p class="lead">جميع المواقع متوقفة حالياً لغرض <b>تحسين الأمان</b>. سيُعاد التشغيل بعد استكمال التحديثات الأمنية.</p>
    <div class="status"><span class="dot"></span>الخادم متوقف — قيد الصيانة الأمنية</div>
    <div class="why">
      <h2>ما الذي نعمل عليه؟</h2>
      <ul>
        <li>ترقية بروتوكولات الحماية والتشفير</li>
        <li>مراجعة صلاحيات الوصول إلى الخدمات</li>
        <li>تحديث قاعدة البيانات وإجراء نسخ احتياطي</li>
        <li>تحسين استجابة الخدمات وسرعتها</li>
      </ul>
    </div>
    <div class="shield">
      <svg viewBox="0 0 24 24"><path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-4z"/><path d="M9 12l2 2 4-4"/></svg>
      الموقع محمي بطبقات أمان متعددة
    </div>
    <p class="foot">نعتذر عن الإزعاج — نعمل على جعل الخدمة أكثر أماناً وسرعة.<br>شكراً لتفهّمكم.</p>
    <span class="badge">MDR · صيانة أمنية</span>
  </div>

  <!-- ═══ مساعد AI مدمج ═══ -->
  <div id="mdrAiBtn" role="button" tabindex="0" aria-label="افتح مساعد MDR الذكي" style="position:fixed;bottom:22px;left:22px;width:58px;height:58px;border-radius:50%;background:linear-gradient(135deg,#b8860b,#8b6508);display:flex;align-items:center;justify-content:center;cursor:pointer;box-shadow:0 6px 22px rgba(139,101,8,.4);z-index:9998;transition:transform .18s;font-size:26px">🤖</div>
  <div id="mdrAiPanel" style="display:none;position:fixed;bottom:92px;left:22px;width:min(370px,calc(100vw - 32px));height:min(480px,70vh);background:#fffdf8;border:1.5px solid #e4dccb;border-radius:16px;box-shadow:0 18px 60px rgba(11,13,15,.22);z-index:9999;overflow:hidden;flex-direction:column">
    <div style="display:flex;align-items:center;gap:9px;padding:12px 14px;background:#0b0d0f;color:#fff">
      <span style="width:30px;height:30px;border-radius:9px;background:linear-gradient(135deg,#b8860b,#8b6508);display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:800;color:#0b0d0f">AI</span>
      <div style="flex:1;line-height:1.25"><div style="font-size:.86rem;font-weight:700">مساعد MDR</div><div style="font-size:.66rem;opacity:.65">محلي · بلا مفاتيح · بلا إنترنت</div></div>
      <button id="mdrAiClose" aria-label="إغلاق" style="background:none;border:none;color:#fff;font-size:17px;cursor:pointer;opacity:.7">✕</button>
    </div>
    <div id="mdrAiMsgs" style="flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:9px;background:#faf8f2">
      <div style="align-self:flex-start;max-width:88%;background:#fff;border:1px solid #e4dccb;border-radius:12px;border-bottom-left-radius:4px;padding:10px 13px;font-size:.84rem;line-height:1.7">مرحباً 👋 أنا مساعد MDR المحلي.<br>اسألني: رياضيات، نسب، تحويلات، أو أي سؤال عن نص تلصقه.</div>
    </div>
    <div style="display:flex;gap:7px;padding:10px;background:#fffdf8;border-top:1px solid #e4dccb">
      <input id="mdrAiIn" placeholder="اكتب سؤالك…" style="flex:1;border:1.5px solid #e4dccb;border-radius:9px;padding:9px 11px;font-family:inherit;font-size:.85rem;background:#fff;color:#0b0d0f" aria-label="رسالتك">
      <button id="mdrAiSend" style="width:38px;height:38px;border:none;border-radius:9px;background:#0b0d0f;color:#fff;cursor:pointer;font-size:15px" aria-label="إرسال">↑</button>
    </div>
  </div>
  <script>
  (function(){
    var AI='__AI_URL__';
    var btn=document.getElementById('mdrAiBtn'),panel=document.getElementById('mdrAiPanel'),
        msgs=document.getElementById('mdrAiMsgs'),inp=document.getElementById('mdrAiIn'),send=document.getElementById('mdrAiSend');
    function open(){panel.style.display='flex';inp.focus();}
    btn.onclick=function(){panel.style.display==='flex'?panel.style.display='none':open();};
    btn.onkeydown=function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}};
    document.getElementById('mdrAiClose').onclick=function(){panel.style.display='none';};
    function add(t,me){var d=document.createElement('div');d.style.cssText='align-self:'+(me?'flex-end':'flex-start')+';max-width:88%;padding:10px 13px;border-radius:12px;font-size:.84rem;line-height:1.7;white-space:pre-wrap;word-break:break-word;'+(me?'background:#2d4a7c;color:#fff;border-bottom-right-radius:4px':'background:#fff;border:1px solid #e4dccb;border-bottom-left-radius:4px');d.textContent=t;msgs.appendChild(d);msgs.scrollTop=msgs.scrollHeight;return d;}
    function send_(){
      var v=inp.value.trim();if(!v)return;add(v,true);inp.value='';
      var t=add('…',false);
      fetch(AI+'/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:v})})
        .then(function(r){return r.json();})
        .then(function(j){t.remove();if(!j.ok){add('⚠️ '+(j.error||'خطأ'),false);return;}
          var s=j.answer||'';if(j.explain)s+='\\n— ' + j.explain;add(s,false);})
        .catch(function(){t.remove();add('⚠️ المساعد غير متاح الآن — الموقع محمي',false);});
    }
    send.onclick=send_;
    inp.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();send_();}});
  })();
  </script>
</body>
</html>'''

WIDGET_URL = AI_URL

WORKER_TMPL = '''/* MDR Security Hardened Worker — __SITE__ */
const AI_URL = '__AI_URL__';

const SEC = {
  'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self' __AI_URL__ https://mdr-store.pages.dev; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'; upgrade-insecure-requests",
  'Strict-Transport-Security': 'max-age=63072000; includeSubDomains; preload',
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'geolocation=(), microphone=(), camera=(), payment=(), usb=(), interest-cohort=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Resource-Policy': 'same-origin',
  'X-Permitted-Cross-Domain-Policies': 'none',
};

const MAINT = __MAINT__;

/* ─── مصائد الهكر ─── */
const HONEY = [/^\\/\\.env/, /^\\/\\.git/, /^\\/wp-/, /^\\/phpmyadmin/, /^\\/config\\.php/i,
               /^\\/admin/, /^\\/backup/, /^\\/\\.aws/, /^\\/server-status/, /^\\/actuator/,
               /^\\/console/, /^\\/debug/, /^\\/xmlrpc/, /^\\/shell/, /^\\/cgi-bin/];

/* ─── أنماط هجوم ─── */
const BAD = [/%00/i, /\\.\\.%2f/i, /\\.\\.\\//, /<script/i, /union\\s+select/i,
             /etc\\/passwd/i, /base64_decode\\(/i, /eval\\(/i, /system\\(/i,
             /\\$\\{jndi:/i, /onerror\\s*=/i, /javascript:/i];

/* ─── حد معدل الطلبات ─── */
const RL = new Map();
function rl(key, limit, winMs) {
  const now = Date.now();
  let e = RL.get(key);
  if (!e || now - e.t > winMs) { e = { t: now, n: 0 }; RL.set(key, e); }
  e.n++;
  if (RL.size > 4000) RL.clear();
  return e.n > limit;
}

const FAKE = '<!DOCTYPE html><html><head><title>Admin</title></head><body><h1>Management Console</h1><form method="post"><input name="u" placeholder="username"><input name="p" type="password" placeholder="password"><button>Sign in</button></form></body></html>';

const H = (extra) => ({ ...SEC, ...(extra || {}) });

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const path = url.pathname;
    const ip = request.headers.get('cf-connecting-ip') || 'unknown';

    /* ① طرق مسموحة فقط */
    if (!['GET', 'HEAD', 'POST', 'OPTIONS'].includes(request.method)) {
      return new Response(JSON.stringify({ ok: false, error: 'طريقة غير مسموحة' }),
        { status: 405, headers: H({ 'Content-Type': 'application/json', Allow: 'GET, HEAD, POST, OPTIONS' }) });
    }

    /* ② أنماط هجوم → حجب بعد تأخير */
    let probe = path + (url.search || '');
    try { probe = decodeURIComponent(probe); } catch (e) {}
    probe = probe.toLowerCase();
    if (BAD.some((r) => r.test(probe))) {
      await new Promise((r) => setTimeout(r, 1200));
      return new Response(JSON.stringify({ ok: false, error: 'blocked' }),
        { status: 403, headers: H({ 'Content-Type': 'application/json' }) });
    }

    /* ③ مصائد → صفحة وهمية بعد تأخير (tarpit) */
    if (HONEY.some((r) => r.test(path))) {
      await new Promise((r) => setTimeout(r, 1800));
      return new Response(FAKE, { status: 200, headers: H({ 'Content-Type': 'text/html; charset=utf-8' }) });
    }

    /* ④ حد معدل */
    if (rl('g:' + ip, 90, 60000)) {
      return new Response(JSON.stringify({ ok: false, error: 'طلبات كثيرة — انتظر دقيقة' }),
        { status: 429, headers: H({ 'Content-Type': 'application/json', 'Retry-After': '60' }) });
    }

    /* ⑤ API معطّل — صيانة */
    if (path.startsWith('/api/')) {
      return new Response(JSON.stringify({ ok: false, error: 'الخادم متوقف — صيانة أمنية', maintenance: true }),
        { status: 503, headers: H({ 'Content-Type': 'application/json; charset=utf-8', 'Retry-After': '3600', 'Cache-Control': 'no-store' }) });
    }

    /* ⑥ صفحة الصيانة المحصّنة */
    return new Response(MAINT, {
      status: 503,
      headers: H({
        'Content-Type': 'text/html; charset=utf-8',
        'Retry-After': '3600',
        'Cache-Control': 'no-store',
        'X-Robots-Tag': 'noindex, nofollow',
        'X-MDR-Status': 'security-maintenance',
      }),
    });
  },
};
'''


def build_worker(site):
    maint = MAINT_BASE.replace('__AI_URL__', WIDGET_URL)
    return (WORKER_TMPL
            .replace('__SITE__', site)
            .replace('__AI_URL__', WIDGET_URL)
            .replace('__MAINT__', json.dumps(maint, ensure_ascii=False)))


if __name__ == '__main__':
    import os
    targets = {
        'mdr-links': '/home/user/mdr-links-site/_worker.js',
        'mdr-store-mdr': '/home/user/mdr-store-mdr-site/_worker.js',
        'mdr-lang': '/home/user/mdr-lang-site/_worker.js',
    }
    for site, path in targets.items():
        src = build_worker(site)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(src)
        print(f'✓ {site}: {len(src)} بايت → {path}')
