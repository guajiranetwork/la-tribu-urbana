"""Quita el fondo de una foto de producto (rembg isnet). Uso: recortar.py entrada.jpg salida.webp info.json"""
import json, sys
import numpy as np
from PIL import Image, ImageFilter
from rembg import remove, new_session
ent, sal, info = sys.argv[1:4]
im = Image.open(ent).convert('RGB'); W, H = im.size
im = im.crop((int(W*.06), int(H*.06), int(W*.94), int(H*.96)))   # quita bordes de la foto
im.thumbnail((1100, 1100))
r = remove(im, session=new_session('isnet-general-use'))
a = r.getchannel('A')
bb = a.point(lambda v: 255 if v > 60 else 0).getbbox()
if not bb: sys.exit(2)
r = r.crop(bb)
r.putalpha(r.getchannel('A').filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.6)))
if r.height > 900: r = r.resize((int(r.width*900/r.height), 900), Image.LANCZOS)
r.save(sal, quality=86, method=6)
A = np.asarray(r.getchannel('A')) > 128; h, w = A.shape
ancho, y = max((A[y].sum(), y) for y in range(int(h*.25), int(h*.75)))
xs = np.where(A[y])[0]
json.dump(dict(w=round(w/h, 3), esfera=dict(x=round((xs.min()+xs.max())/2/w, 3), y=round(y/h, 3), r=round(ancho*.42/h, 3))), open(info, 'w'))
