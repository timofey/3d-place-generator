"""python engine/viewer/serve.py [port] -> http://127.0.0.1:8731/viewer/ (next free port if taken).  Serves the viewer and built models only."""
import functools, http.server, json, os, sys, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
class H(http.server.SimpleHTTPRequestHandler):
    def do_GET(s):
        p = urllib.parse.urlsplit(s.path).path
        if p == '/': s.send_response(302); s.send_header('Location', '/viewer/'); s.end_headers(); return
        if p != '/districts.json': return super().do_GET()
        out = []
        for d in sorted(os.listdir(f'{ROOT}/districts')):
            j = f'{ROOT}/districts/{d}/out/viewer.json'
            if os.path.exists(j): v = json.load(open(j)); v['glb'] = f'/models/{d}.glb?v={int(os.path.getmtime(f"{ROOT}/districts/{d}/out/{d}.glb"))}'; out.append(v)
        b = json.dumps(out, ensure_ascii=False).encode(); s.send_response(200); s.send_header('Content-Type', 'application/json; charset=utf-8'); s.send_header('Content-Length', str(len(b))); s.end_headers(); s.wfile.write(b)
    def translate_path(s, path):
        q = os.path.normpath(urllib.parse.unquote(urllib.parse.urlsplit(path).path)).strip('/').split('/')
        if '..' in q: return '/nonexistent'
        if q[0] == 'viewer': return '/'.join([f'{ROOT}/engine/viewer', *q[1:]])+('/' if path.split('?')[0].endswith('/') else '')
        if q[0] == 'models' and len(q) == 2 and q[1].endswith('.glb'): return f'{ROOT}/districts/{q[1][:-4]}/out/{q[1]}'
        return '/nonexistent'
    def end_headers(s): s.send_header('Cache-Control', 'no-cache'); super().end_headers()
    def log_message(s, *a): pass
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8731
for k in range(50):
    try: srv = http.server.ThreadingHTTPServer(('127.0.0.1', port+k), H); break
    except OSError: continue
else: sys.exit('no free port')
print(f'http://127.0.0.1:{port+k}/viewer/', flush=True); srv.serve_forever()
