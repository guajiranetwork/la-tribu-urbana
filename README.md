# La Tribu Urbana · Catálogo de relojes + Panel

Catálogo virtual de la tienda **La Tribu Urbana** (relojes, pulseras de oro laminado, estuches y bolsitos) con pedido por WhatsApp como imagen, y un **panel** para que la tienda maneje precios, cantidades y productos.

- Catálogo: https://guajiranetwork.ve/tribu/
- Catálogo (GitHub Pages): https://guajiranetwork.github.io/la-tribu-urbana/
- Panel: https://guajiranetwork.github.io/la-tribu-urbana/panel/ (sin clave, decisión de la tienda: no compartir el link)

**Datos en Firebase** (proyecto `latribuurbana`): `catalogo/productos` guarda todos los productos en un campo `json` (1 lectura por visita) y `fotos/{id}` las fotos que sube el panel. Reglas en `firestore.rules`. Si Firebase no responde, el catálogo usa `datos/productos.json` del repo.

> `api/` y `despliegue/` son la versión anterior en el VPS (ya apagada); quedan como referencia.

## Estructura

| Carpeta / archivo | Qué es |
|---|---|
| `index.html` | El catálogo (un solo archivo: estilos, shader de fondo, transiciones, carrito y ticket). Lee los productos de `api/productos`; si el servidor no responde usa `inventario.js`. |
| `panel/index.html` | Panel de la tienda: precios, cantidades, visible/oculto, crear, editar y borrar productos, cambiar fotos. |
| `api/servidor.py` | API en Python (sin dependencias) en `127.0.0.1:8797`, detrás de nginx en `/tribu/api/`. |
| `api/recortar.py` | Quita el fondo de las fotos nuevas (rembg `isnet-general-use`, corre aparte con límite de memoria). |
| `datos/productos.json` | **Fuente de verdad** de los productos (lo edita el panel). Respaldo diario automático en `datos/respaldos/` (no se sube). |
| `inv/`, `img/`, `img2/` | Fotos de productos (`.webp`). `tipo: recorte` = reloj sin fondo que flota; `tipo: foto` = foto completa con marco negro. |
| `despliegue/` | Servicio systemd y bloque de nginx. |
| `publicar.sh` | Copia todo a `/var/www/tribu` y reinicia la API. |

## Datos de cada producto

`id, cat (Relojes|Pulseras|Estuches), marca, modelo, n (nombre), detalle, desc, img, tipo, w, esfera{x,y,r}, precio (null = "Precio por WhatsApp"), stock (null = sin contar, 0 = Agotado, 1-2 = Últimas unidades), visible, sello (NUEVO|TOP), orden`

El catálogo se ordena en **secciones por modelo** (Datejust, Submariner, GMT-Master, Santos, Nautilus, Seamaster, Formula 1…) y filtros por marca con una segunda fila de modelos.

## Clave del panel

Solo se guarda el hash (`datos/clave.hash`, fuera del repo). Para cambiarla:

```sh
cd api && python3 servidor.py --clave 'NUEVA-CLAVE'
```

## Pedidos

WhatsApp de la tienda: +58 412-7130921. El pedido se arma como imagen (ticket) y se comparte por WhatsApp.
