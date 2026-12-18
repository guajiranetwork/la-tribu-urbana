#!/usr/bin/env python3
"""
La Tribu Urbana · API del catálogo y del panel  (127.0.0.1:8797, nginx /tribu/api/)

Público:
  GET  /productos                 -> productos visibles (lo que lee el catálogo)
Panel (requiere sesión):
  POST /login        {clave}      -> {token}
  GET  /admin/productos           -> todos los productos (incluye ocultos)
  POST /admin/productos           -> crear  {n, marca, cat, precio, stock, detalle, desc, foto(base64), recortar}
  PUT  /admin/productos/<id>      -> editar campos
  DELETE /admin/productos/<id>    -> borrar (la foto va a la papelera)

Datos: datos/productos.json (escritura atómica + respaldo diario en datos/respaldos/)
Fotos nuevas: /var/www/tribu/inv/<id>.webp
"""
import base64, hashlib, hmac, io, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATOS = os.path.join(RAIZ, 'datos', 'productos.json')
RESPALDOS = os.path.join(RAIZ, 'datos', 'respaldos')
SESIONES = os.path.join(RAIZ, 'datos', 'sesiones.json')
CLAVE_HASH = os.path.join(RAIZ, 'datos', 'clave.hash')
FOTOS = '/var/www/tribu/inv'
PAPELERA = os.path.join(RAIZ, 'datos', 'papelera')
RECORTAR = os.path.join(RAIZ, 'api', 'recortar.py')
PY_REMBG = '/home/ubuntu/.venvs/rembg/bin/python'
PUERTO = 8797
CAMPOS_EDITABLES = {'n', 'marca', 'modelo', 'cat', 'detalle', 'desc', 'precio', 'stock', 'visible', 'sello', 'orden'}
CATS = {'Relojes', 'Pulseras', 'Estuches'}

candado = threading.Lock()
intentos = {}   # ip -> [tiempos de intentos fallidos]


def leer():
    with open(DATOS, encoding='utf-8') as f:
        return json.load(f)


def guardar(prods):
    os.makedirs(RESPALDOS, exist_ok=True)
    hoy = os.path.join(RESPALDOS, time.strftime('productos-%Y%m%d.json'))
    if not os.path.exists(hoy) and os.path.exists(DATOS):
        shutil.copy2(DATOS, hoy)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(DATOS))
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(prods, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATOS)


def publico(p):
    return {k: v for k, v in p.items() if k not in ('orden',)}


# ---------- sesiones ----------
def cargar_sesiones():
    try:
        with open(SESIONES) as f:
            s = json.load(f)
        return {k: v for k, v in s.items() if v > time.time()}
    except Exception:
        return {}


sesiones = cargar_sesiones()


def guardar_sesiones():
    with open(SESIONES, 'w') as f:
        json.dump(sesiones, f)


def clave_ok(clave):
    with open(CLAVE_HASH) as f:
        sal, h = f.read().strip().split(':')
    calc = hashlib.pbkdf2_hmac('sha256', clave.encode(), bytes.fromhex(sal), 200_000).hex()
    return hmac.compare_digest(calc, h)


def limpiar_num(v, entero=False):
    if v in (None, '', 'null'):
        return None
    try:
        x = float(str(v).replace(',', '.'))
    except ValueError:
        raise ValueError('número inválido')
    if x < 0:
        raise ValueError('no puede ser negativo')
    return int(x) if entero else round(x, 2)


def slug(t):
    t = t.lower()
    for a, b in zip('áéíóúñü', 'aeiounu'):
        t = t.replace(a, b)
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')[:40] or 'producto'


def procesar_foto(b64, ident, recortar):
    """Guarda la foto como webp. Si recortar=True intenta quitar el fondo (rembg, proceso aparte)."""
    from PIL import Image, ImageOps
    datos = base64.b64decode(b64.split(',')[-1])
    if len(datos) > 12 * 1024 * 1024:
        raise ValueError('la foto pesa demasiado')
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert('RGB')
    im.thumbnail((1400, 1400))
    destino = os.path.join(FOTOS, ident + '.webp')
    if recortar:
        with tempfile.TemporaryDirectory() as td:
            ent, sal = os.path.join(td, 'e.jpg'), os.path.join(td, 's.json')
            im.save(ent, quality=92)
            r = subprocess.run([PY_REMBG, '-I', RECORTAR, ent, destino, sal],
                               capture_output=True, text=True, timeout=180,
                               env={**os.environ, 'OMP_NUM_THREADS': '2'})
            if r.returncode == 0 and os.path.exists(sal):
                with open(sal) as f:
                    info = json.load(f)
                return dict(tipo='recorte', w=info['w'], esfera=info['esfera'])
            print('recorte falló, se usa foto completa:', r.stderr[-400:], file=sys.stderr)
    # foto completa con marco: encuadre 4:5
    W, H = im.size
    obj = 4 / 5
    if W / H > obj:
        nw = int(H * obj); im = im.crop(((W - nw) // 2, 0, (W - nw) // 2 + nw, H))
    else:
        nh = int(W / obj); im = im.crop((0, (H - nh) // 2, W, (H - nh) // 2 + nh))
    im = im.resize((800, 1000), Image.LANCZOS)
    im.save(destino, quality=82, method=6)
    return dict(tipo='foto', w=.8, esfera=dict(x=.5, y=.5, r=.3))


class Manejador(BaseHTTPRequestHandler):
    server_version = 'TribuAPI/1.0'

    def log_message(self, fmt, *a):
        sys.stderr.write('%s %s\n' % (self.headers.get('X-Real-IP', '-'), fmt % a))

    ORIGENES = {'https://guajiranetwork.github.io', 'https://guajiranetwork.ve'}

    def cors(self):
        o = self.headers.get('Origin', '')
        if o in self.ORIGENES:
            self.send_header('Access-Control-Allow-Origin', o)
            self.send_header('Vary', 'Origin')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
            self.send_header('Access-Control-Max-Age', '86400')

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors()
        self.end_headers()

    def responder(self, codigo, obj):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.cors()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def cuerpo(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 16 * 1024 * 1024:
            raise ValueError('envío demasiado grande')
        return json.loads(self.rfile.read(n) or b'{}')

    def autorizado(self):
        tok = (self.headers.get('Authorization') or '').replace('Bearer ', '')
        return bool(tok) and sesiones.get(tok, 0) > time.time()

    # ---------- GET ----------
    def do_GET(self):
        if self.path.split('?')[0] == '/productos':
            prods = sorted(leer(), key=lambda p: p.get('orden', 0))
            return self.responder(200, [publico(p) for p in prods if p.get('visible', True)])
        if self.path.split('?')[0] == '/admin/productos':
            if not self.autorizado():
                return self.responder(401, {'error': 'Inicia sesión'})
            return self.responder(200, sorted(leer(), key=lambda p: p.get('orden', 0)))
        self.responder(404, {'error': 'no existe'})

    # ---------- POST ----------
    def do_POST(self):
        try:
            if self.path == '/login':
                ip = self.headers.get('X-Real-IP', self.client_address[0])
                ahora = time.time()
                intentos[ip] = [t for t in intentos.get(ip, []) if ahora - t < 900]
                if len(intentos[ip]) >= 8:
                    return self.responder(429, {'error': 'Demasiados intentos. Espera 15 minutos.'})
                d = self.cuerpo()
                if not clave_ok(str(d.get('clave', ''))):
                    intentos[ip].append(ahora)
                    time.sleep(1)
                    return self.responder(401, {'error': 'Clave incorrecta'})
                tok = secrets.token_urlsafe(32)
                sesiones[tok] = ahora + 30 * 86400
                guardar_sesiones()
                return self.responder(200, {'token': tok})
            if self.path == '/admin/productos':
                if not self.autorizado():
                    return self.responder(401, {'error': 'Inicia sesión'})
                d = self.cuerpo()
                n = str(d.get('n', '')).strip()[:80]
                if not n:
                    return self.responder(400, {'error': 'Ponle un nombre'})
                if not d.get('foto'):
                    return self.responder(400, {'error': 'Falta la foto'})
                cat = d.get('cat') if d.get('cat') in CATS else 'Relojes'
                with candado:
                    prods = leer()
                    ids = {p['id'] for p in prods}
                    base = 'n-' + slug(n); ident = base; k = 2
                    while ident in ids:
                        ident = f'{base}-{k}'; k += 1
                img = procesar_foto(d['foto'], ident, bool(d.get('recortar')))
                p = dict(id=ident, cat=cat, marca=str(d.get('marca', '')).strip()[:40] or cat,
                         n=n, modelo=str(d.get('modelo', '')).strip()[:40] or None, detalle=str(d.get('detalle', '')).strip()[:120],
                         desc=str(d.get('desc', '')).strip()[:500] or n,
                         img=f'inv/{ident}.webp?v={int(time.time())}', **img,
                         precio=limpiar_num(d.get('precio')), stock=limpiar_num(d.get('stock'), True),
                         visible=True, sello=str(d.get('sello', '')).strip()[:20] or None)
                with candado:
                    prods = leer()
                    p['orden'] = min([q.get('orden', 0) for q in prods] + [0]) - 1   # sale primero
                    prods.append(p)
                    guardar(prods)
                return self.responder(200, p)
            self.responder(404, {'error': 'no existe'})
        except ValueError as e:
            self.responder(400, {'error': str(e)})
        except Exception as e:
            print('ERROR', repr(e), file=sys.stderr)
            self.responder(500, {'error': 'Error del servidor'})

    # ---------- PUT ----------
    def do_PUT(self):
        try:
            m = re.fullmatch(r'/admin/productos/([\w.-]+)', self.path)
            if not m:
                return self.responder(404, {'error': 'no existe'})
            if not self.autorizado():
                return self.responder(401, {'error': 'Inicia sesión'})
            d = self.cuerpo()
            nueva_img = None
            if d.get('foto'):   # cambiar la foto (con o sin recorte)
                nueva_img = procesar_foto(d['foto'], m.group(1), bool(d.get('recortar')))
            with candado:
                prods = leer()
                p = next((x for x in prods if x['id'] == m.group(1)), None)
                if not p:
                    return self.responder(404, {'error': 'Ese producto ya no existe'})
                if nueva_img:
                    p.update(nueva_img, img=f'inv/{m.group(1)}.webp?v={int(time.time())}')
                for k, v in d.items():
                    if k not in CAMPOS_EDITABLES:
                        continue
                    if k == 'precio': v = limpiar_num(v)
                    elif k == 'stock': v = limpiar_num(v, True)
                    elif k == 'visible': v = bool(v)
                    elif k == 'orden': v = int(v)
                    elif k == 'cat':
                        if v not in CATS: continue
                    else: v = (str(v).strip()[:500] or None) if k in ('sello', 'detalle', 'desc') else str(v).strip()[:80]
                    p[k] = v
                guardar(prods)
            return self.responder(200, p)
        except ValueError as e:
            self.responder(400, {'error': str(e)})
        except Exception as e:
            print('ERROR', repr(e), file=sys.stderr)
            self.responder(500, {'error': 'Error del servidor'})

    # ---------- DELETE ----------
    def do_DELETE(self):
        m = re.fullmatch(r'/admin/productos/([\w.-]+)', self.path)
        if not m:
            return self.responder(404, {'error': 'no existe'})
        if not self.autorizado():
            return self.responder(401, {'error': 'Inicia sesión'})
        with candado:
            prods = leer()
            p = next((x for x in prods if x['id'] == m.group(1)), None)
            if not p:
                return self.responder(404, {'error': 'Ese producto ya no existe'})
            prods.remove(p)
            guardar(prods)
        foto = os.path.join(FOTOS, os.path.basename(p['img'].split('?')[0]))
        if p['img'].startswith('inv/') and os.path.exists(foto):
            os.makedirs(PAPELERA, exist_ok=True)
            shutil.move(foto, os.path.join(PAPELERA, os.path.basename(foto)))
        with open(os.path.join(os.path.dirname(DATOS), 'borrados.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({**p, 'borrado': time.strftime('%F %T')}, ensure_ascii=False) + '\n')
        self.responder(200, {'ok': True})


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--clave':
        sal = secrets.token_bytes(16)
        h = hashlib.pbkdf2_hmac('sha256', sys.argv[2].encode(), sal, 200_000).hex()
        with open(CLAVE_HASH, 'w') as f:
            f.write(sal.hex() + ':' + h)
        os.chmod(CLAVE_HASH, 0o600)
        print('clave guardada')
        sys.exit()
    print(f'API Tribu en 127.0.0.1:{PUERTO}', file=sys.stderr)
    ThreadingHTTPServer(('127.0.0.1', PUERTO), Manejador).serve_forever()
