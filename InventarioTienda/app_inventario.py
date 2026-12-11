"""
Inventario de Tienda · Aplicación web local
-------------------------------------------
Abre una pantalla en el navegador para gestionar la tienda sin tocar los CSV:

  * Registrar ventas (descuenta el stock al momento)
  * Reponer stock cuando llega mercancía
  * Dar de alta y de baja productos
  * Ver alertas de stock bajo y agotado
  * Generar los pedidos a proveedores y el informe con un clic
  * Importar los ficheros de ventas pendientes de datos/ventas/

Uso:
    python app_inventario.py        (se abre solo en el navegador)
    Para cerrarlo: Ctrl + C en la terminal, o el botón ⏹ de VS Code.

Solo usa la librería estándar de Python: no hay que instalar nada.
Proyecto desarrollado con ayuda de IA.
"""

import csv
import re
import shutil
import socket
import threading
import webbrowser
from collections import defaultdict
from datetime import date, datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

from inventario import (PROCESADAS, SALIDA, VENTAS, aplicar_ventas,
                        calcular_pedidos, cargar_inventario, exportar_pedidos,
                        generar_html, guardar_inventario, leer_ventas,
                        media_diaria)

DIAS_COBERTURA = 14


# ---------------------------------------------------------------- datos

def historial() -> tuple[list[dict], list]:
    return leer_ventas(PROCESADAS) if PROCESADAS.exists() else ([], [])


def registrar_venta(sku: str, cantidad: int, fecha: str) -> None:
    """Guarda la venta en el historial del día (datos/ventas/procesadas/ventas_FECHA.csv)."""
    PROCESADAS.mkdir(parents=True, exist_ok=True)
    fichero = PROCESADAS / f"ventas_{fecha}.csv"
    nuevo = not fichero.exists()
    with open(fichero, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if nuevo:
            w.writerow(["fecha", "sku", "cantidad"])
        w.writerow([fecha, sku, cantidad])


def estadisticas(inv: dict, ventas: list[dict]) -> dict:
    """Resumen de ventas a partir del historial, sin tocar el stock."""
    st = {"unidades": defaultdict(int), "ingresos": 0.0, "beneficio": 0.0, "errores": [], "dias": set()}
    for v in ventas:
        p = inv.get(v["sku"])
        if p:
            st["unidades"][v["sku"]] += v["cantidad"]
            st["ingresos"] += v["cantidad"] * p["precio_venta"]
            st["beneficio"] += v["cantidad"] * (p["precio_venta"] - p["precio_coste"])
            st["dias"].add(v["fecha"])
    return st


# ---------------------------------------------------------------- página

CSS = """
 *{box-sizing:border-box}
 body{font-family:system-ui,sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#1f2937;background:#f3f4f6}
 h1{margin:0 0 4px} h2{margin:0 0 14px;font-size:19px} .sub{color:#6b7280;margin:0 0 20px}
 .card{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:18px;margin-bottom:16px}
 .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}
 .kpi{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:14px} .kpi b{display:block;font-size:22px;margin-top:4px}
 .dos{display:grid;grid-template-columns:1fr 1fr;gap:16px}
 form.linea{display:grid;gap:10px;align-items:end}
 label{font-size:13px;color:#4b5563;display:flex;flex-direction:column;gap:4px}
 input,select{font:inherit;padding:9px 10px;border:1px solid #d1d5db;border-radius:8px;background:#fff;width:100%}
 button,.btn{font:inherit;cursor:pointer}
 .btn{background:#6366f1;color:#fff;border:0;border-radius:8px;padding:10px 16px;font-weight:600;text-decoration:none;display:inline-block;white-space:nowrap}
 .btn:hover{filter:brightness(.93)} .verde{background:#059669} .ambar{background:#d97706} .gris{background:#4b5563}
 .acciones{display:flex;gap:10px;flex-wrap:wrap}
 table{width:100%;border-collapse:collapse;font-size:14px} td,th{padding:8px;border-bottom:1px solid #f3f4f6;text-align:left}
 .r{text-align:right} .tag{padding:2px 8px;border-radius:999px;font-size:12px;font-weight:600}
 .t-rojo{background:#fee2e2;color:#b91c1c} .t-ambar{background:#fef3c7;color:#92400e} .t-verde{background:#d1fae5;color:#065f46}
 .mini{display:flex;gap:4px} .mini input{width:64px;padding:5px 6px} .mini button{border:1px solid #d1d5db;background:#fff;border-radius:6px;padding:4px 8px}
 .x{border:0;background:none;color:#9ca3af;font-size:15px} .x:hover{color:#dc2626}
 .msg{padding:10px 14px;border-radius:8px;margin-bottom:14px} .ok{background:#d1fae5;color:#065f46} .err{background:#fee2e2;color:#991b1b}
 .aviso{background:#fef3c7;color:#92400e;padding:12px 14px;border-radius:8px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:10px}
 details summary{cursor:pointer;font-weight:600;font-size:17px}
 .pedido{border:1px solid #e5e7eb;border-radius:8px;padding:6px 14px;margin-bottom:10px}
 @media(max-width:800px){.dos,.kpis{grid-template-columns:1fr}}
"""


def plantilla(titulo: str, cuerpo: str, ok: str = "", error: str = "") -> str:
    mensaje = (f'<div class="msg ok">{escape(ok)}</div>' if ok else "") + \
              (f'<div class="msg err">{escape(error)}</div>' if error else "")
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{titulo}</title><style>{CSS}</style></head>
<body>{mensaje}{cuerpo}</body></html>"""


def pagina_principal(ok: str = "", error: str = "") -> str:
    inv = cargar_inventario()
    ventas, _ = historial()
    st = estadisticas(inv, ventas)
    hoy = date.today().isoformat()
    ventas_hoy = sum(v["cantidad"] * inv[v["sku"]]["precio_venta"]
                     for v in ventas if v["fecha"] == hoy and v["sku"] in inv)
    valor = sum(p["stock"] * p["precio_coste"] for p in inv.values())
    agotados = sum(p["stock"] == 0 for p in inv.values())
    bajos = sum(0 < p["stock"] <= p["stock_minimo"] for p in inv.values())
    proveedores = sorted({p["proveedor"] for p in inv.values()})
    categorias = sorted({p["categoria"] for p in inv.values()})

    pendientes = sorted(VENTAS.glob("*.csv"))
    aviso = ""
    if pendientes:
        aviso = (f'<div class="aviso">📥 Hay {len(pendientes)} fichero(s) de ventas sin procesar en datos/ventas/'
                 f'<form method="post" action="/importar"><button class="btn ambar">Importar ventas</button></form></div>')

    opciones = "".join(
        f'<option value="{escape(p["sku"])}" {"disabled" if p["stock"] == 0 else ""}>'
        f'{escape(p["producto"])} · {p["precio_venta"]:.2f} € · quedan {p["stock"]}</option>'
        for p in sorted(inv.values(), key=lambda p: p["producto"]))

    def etiqueta(p):
        if p["stock"] == 0:
            return '<span class="tag t-rojo">Agotado</span>'
        if p["stock"] <= p["stock_minimo"]:
            return '<span class="tag t-ambar">Stock bajo</span>'
        return '<span class="tag t-verde">OK</span>'

    filas = ""
    for p in sorted(inv.values(), key=lambda p: (p["stock"] > p["stock_minimo"], p["producto"])):
        sku = escape(p["sku"])
        filas += (f'<tr><td>{sku}</td><td>{escape(p["producto"])}</td><td>{escape(p["categoria"])}</td>'
                  f'<td class="r"><b>{p["stock"]}</b></td><td class="r">{p["stock_minimo"]}</td>'
                  f'<td class="r">{p["precio_venta"]:.2f} €</td><td class="r">{st["unidades"].get(p["sku"], 0)}</td>'
                  f'<td>{etiqueta(p)}</td>'
                  f'<td><form class="mini" method="post" action="/reponer"><input type="hidden" name="sku" value="{sku}">'
                  f'<input type="number" name="cantidad" min="1" placeholder="+uds" required><button title="Reponer">➕</button></form></td>'
                  f'<td><form method="post" action="/borrar" onsubmit="return confirm(\'¿Eliminar {escape(p["producto"])}?\')">'
                  f'<input type="hidden" name="sku" value="{sku}"><button class="x" title="Eliminar">✕</button></form></td></tr>')

    cuerpo = f"""
<h1>🏪 Inventario de Tienda</h1>
<p class="sub">Registra ventas y reposiciones: el stock, las alertas y los pedidos se calculan solos.</p>
{aviso}
<div class="kpis">
 <div class="kpi">Ventas de hoy<b>{ventas_hoy:.2f} €</b></div>
 <div class="kpi">Beneficio total<b style="color:#059669">{st['beneficio']:.2f} €</b></div>
 <div class="kpi">Valor del stock<b>{valor:.2f} €</b></div>
 <div class="kpi">Alertas<b style="color:#dc2626">{agotados} agotado(s) · {bajos} bajo(s)</b></div>
</div>
<div class="dos">
 <div class="card"><h2>🛒 Registrar venta</h2>
  <form class="linea" method="post" action="/vender" style="grid-template-columns:1fr 90px 150px">
   <label>Producto<select name="sku" required>{opciones}</select></label>
   <label>Unidades<input type="number" name="cantidad" min="1" value="1" required></label>
   <label>Fecha<input type="date" name="fecha" value="{hoy}" required></label>
   <button class="btn" style="grid-column:1/-1">Registrar venta</button>
  </form></div>
 <div class="card"><h2>⚡ Acciones</h2>
  <p style="margin-top:0;color:#4b5563">Calcula cuánto pedir a cada proveedor según lo que se vende al día y genera el informe completo.</p>
  <div class="acciones">
   <form method="post" action="/pedidos"><button class="btn verde">📦 Generar pedidos</button></form>
   <a class="btn gris" href="/informe" target="_blank">📊 Ver informe</a>
  </div></div>
</div>
<div class="card"><h2>📋 Inventario</h2>
 <table><tr><th>SKU</th><th>Producto</th><th>Categoría</th><th class="r">Stock</th><th class="r">Mínimo</th>
 <th class="r">Precio</th><th class="r">Vendidas</th><th>Estado</th><th>Reponer</th><th></th></tr>{filas}</table></div>
<div class="card"><details><summary>➕ Añadir producto nuevo</summary>
 <form class="linea" method="post" action="/nuevo" style="grid-template-columns:repeat(4,1fr);margin-top:14px">
  <label>SKU (código)<input name="sku" placeholder="CAM-004" required maxlength="20"></label>
  <label>Producto<input name="producto" placeholder="Camiseta azul" required maxlength="60"></label>
  <label>Categoría<input name="categoria" list="cats" required maxlength="30"></label>
  <label>Proveedor<input name="proveedor" list="provs" required maxlength="40"></label>
  <label>Stock inicial<input type="number" name="stock" min="0" value="0" required></label>
  <label>Stock mínimo<input type="number" name="stock_minimo" min="0" value="5" required></label>
  <label>Precio coste (€)<input type="number" name="precio_coste" step="0.01" min="0" required></label>
  <label>Precio venta (€)<input type="number" name="precio_venta" step="0.01" min="0.01" required></label>
  <button class="btn" style="grid-column:1/-1">Añadir producto</button>
 </form>
 <datalist id="cats">{"".join(f'<option value="{escape(c)}">' for c in categorias)}</datalist>
 <datalist id="provs">{"".join(f'<option value="{escape(p)}">' for p in proveedores)}</datalist>
</details></div>"""
    return plantilla("Inventario de Tienda", cuerpo, ok, error)


def pagina_pedidos(pedidos: dict, rutas: list) -> str:
    bloques = ""
    for (prov, lineas), ruta in zip(pedidos.items(), rutas):
        total = sum(l["pedir"] * l["precio_coste"] for l in lineas)
        items = "".join(f'<tr><td>{escape(l["producto"])}</td><td class="r">{l["stock"]}</td>'
                        f'<td class="r">{l["media"]:.1f}</td><td class="r"><b>{l["pedir"]}</b></td>'
                        f'<td class="r">{l["pedir"] * l["precio_coste"]:.2f} €</td></tr>' for l in lineas)
        bloques += (f'<div class="pedido"><h2 style="margin-top:12px">🚚 {escape(prov)}</h2>'
                    f'<table><tr><th>Producto</th><th class="r">Stock</th><th class="r">Venta media/día</th>'
                    f'<th class="r">Pedir</th><th class="r">Subtotal</th></tr>{items}</table>'
                    f'<p><b>Total: {total:.2f} €</b> · <a href="/descargar?f={ruta.name}">⬇️ Descargar CSV</a></p></div>')
    bloques = bloques or "<p>✅ Todo el stock está por encima del mínimo. No hace falta pedir nada.</p>"
    cuerpo = (f'<p><a href="/">← Volver</a></p><h1>📦 Pedidos generados</h1>'
              f'<p class="sub">Cantidades calculadas para cubrir {DIAS_COBERTURA} días de ventas. '
              f'También se han guardado en la carpeta <code>salida/</code>.</p><div class="card">{bloques}</div>')
    return plantilla("Pedidos", cuerpo)


# ---------------------------------------------------------------- servidor

class App(BaseHTTPRequestHandler):

    def _enviar(self, cuerpo, codigo=200, tipo="text/html; charset=utf-8", extra=None):
        datos = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def _volver(self, **params):
        params = {k: v for k, v in params.items() if v}
        self.send_response(303)
        self.send_header("Location", "/" + (f"?{urlencode(params)}" if params else ""))
        self.end_headers()

    def _formulario(self) -> dict:
        largo = int(self.headers.get("Content-Length", 0))
        return {k: v[0].strip() for k, v in parse_qs(self.rfile.read(largo).decode("utf-8")).items()}

    # ---------- GET
    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            self._enviar(pagina_principal(q.get("ok", ""), q.get("error", "")))
        elif url.path == "/informe":
            inv = cargar_inventario()
            ventas, ficheros = historial()
            pedidos = calcular_pedidos(inv, media_diaria(ventas), DIAS_COBERTURA)
            self._enviar(generar_html(inv, estadisticas(inv, ventas), pedidos, ficheros))
        elif url.path == "/descargar":
            nombre = q.get("f", "")
            ruta = SALIDA / nombre
            if re.fullmatch(r"pedido_[\w\-]+\.csv", nombre) and ruta.exists():
                self._enviar(ruta.read_bytes(), tipo="text/csv; charset=utf-8",
                             extra={"Content-Disposition": f'attachment; filename="{nombre}"'})
            else:
                self._enviar("<h1>No encontrado</h1>", 404)
        else:
            self._enviar("<h1>404</h1>", 404)

    # ---------- POST
    def do_POST(self):
        f = self._formulario()
        inv = cargar_inventario()
        try:
            if self.path == "/vender":
                p = inv.get(f.get("sku", ""))
                cantidad = int(f.get("cantidad", 0))
                fecha = datetime.strptime(f.get("fecha", ""), "%Y-%m-%d").date().isoformat()
                if not p:
                    raise ValueError("Producto no encontrado")
                if cantidad < 1:
                    raise ValueError("Las unidades tienen que ser al menos 1")
                if cantidad > p["stock"]:
                    raise ValueError(f"Solo quedan {p['stock']} unidades de {p['producto']}")
                p["stock"] -= cantidad
                guardar_inventario(inv, copia_seguridad=False)
                registrar_venta(p["sku"], cantidad, fecha)
                extra = " ⚠️ ¡Stock bajo!" if p["stock"] <= p["stock_minimo"] else ""
                self._volver(ok=f"Venta registrada: {cantidad} x {p['producto']} "
                                f"({cantidad * p['precio_venta']:.2f} €). Quedan {p['stock']}.{extra}")

            elif self.path == "/reponer":
                p = inv.get(f.get("sku", ""))
                cantidad = int(f.get("cantidad", 0))
                if not p or cantidad < 1:
                    raise ValueError("Indica cuántas unidades han llegado")
                p["stock"] += cantidad
                guardar_inventario(inv, copia_seguridad=False)
                self._volver(ok=f"Reposición: +{cantidad} {p['producto']}. Stock actual: {p['stock']}.")

            elif self.path == "/nuevo":
                sku = f.get("sku", "").upper().replace(";", "")
                if not sku or sku in inv:
                    raise ValueError(f"El SKU '{sku}' ya existe o está vacío")
                nuevo = {"sku": sku,
                         "producto": f.get("producto", "").replace(";", ","),
                         "categoria": f.get("categoria", "").replace(";", ","),
                         "proveedor": f.get("proveedor", "").replace(";", ","),
                         "stock": int(f.get("stock", 0)),
                         "stock_minimo": int(f.get("stock_minimo", 0)),
                         "precio_coste": float(f.get("precio_coste", 0)),
                         "precio_venta": float(f.get("precio_venta", 0))}
                if not all(nuevo[k] for k in ("producto", "categoria", "proveedor")):
                    raise ValueError("Rellena producto, categoría y proveedor")
                if nuevo["stock"] < 0 or nuevo["stock_minimo"] < 0 or nuevo["precio_venta"] <= 0:
                    raise ValueError("Revisa el stock y los precios")
                inv[sku] = nuevo
                guardar_inventario(inv)
                self._volver(ok=f"Producto añadido: {nuevo['producto']} ({sku})")

            elif self.path == "/borrar":
                p = inv.pop(f.get("sku", ""), None)
                if not p:
                    raise ValueError("Producto no encontrado")
                guardar_inventario(inv)
                self._volver(ok=f"Producto eliminado: {p['producto']} (hay copia de seguridad en datos/copias)")

            elif self.path == "/importar":
                ventas, ficheros = leer_ventas(VENTAS)
                st = aplicar_ventas(inv, ventas)
                guardar_inventario(inv)
                PROCESADAS.mkdir(parents=True, exist_ok=True)
                for fichero in ficheros:
                    shutil.move(str(fichero), PROCESADAS / fichero.name)
                msg = f"Importados {len(ficheros)} fichero(s): {sum(st['unidades'].values())} unidades vendidas."
                self._volver(ok=msg, error=" · ".join(st["errores"]))

            elif self.path == "/pedidos":
                ventas, _ = historial()
                pedidos = calcular_pedidos(inv, media_diaria(ventas), DIAS_COBERTURA)
                self._enviar(pagina_pedidos(pedidos, exportar_pedidos(pedidos)))
            else:
                self._enviar("<h1>404</h1>", 404)

        except ValueError as e:
            texto = str(e)
            if "invalid literal" in texto or "could not convert" in texto or "does not match" in texto:
                texto = "Revisa los datos: hay algún número o fecha que no es válido"
            self._volver(error=texto)

    def log_message(self, *args):
        pass


def puerto_libre(inicio: int = 8000) -> int:
    for p in range(inicio, inicio + 50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("No hay puertos libres")


def main() -> None:
    puerto = puerto_libre()
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), App)
    url = f"http://localhost:{puerto}"
    print(f"🏪 Inventario de Tienda abierto en {url}")
    print("   Para cerrarlo pulsa Ctrl + C (o el botón ⏹ en VS Code)")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Cerrado")


if __name__ == "__main__":
    main()
