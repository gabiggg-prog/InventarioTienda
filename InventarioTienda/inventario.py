"""
Inventario de Tienda Automático
-------------------------------
Automatiza el control de stock de una tienda:

  1. Lee los ficheros de ventas nuevos de la carpeta datos/ventas/
  2. Descuenta las unidades vendidas del inventario (con copia de seguridad)
  3. Detecta los productos con stock bajo o agotados
  4. Genera automáticamente los pedidos de compra por proveedor (CSV)
  5. Crea un informe HTML con ventas, beneficio y productos más vendidos

Los ficheros de ventas procesados se mueven a datos/ventas/procesadas/
para no contarlos dos veces.

Uso:
    python inventario.py              # procesa las ventas y actualiza el stock
    python inventario.py --simular    # lo mismo pero sin modificar ningún fichero
    python inventario.py --dias 21    # pedidos para cubrir 21 días de ventas

Proyecto desarrollado con ayuda de IA.
"""

import argparse
import csv
import math
import shutil
from collections import defaultdict
from datetime import datetime
from html import escape
from pathlib import Path

BASE = Path(__file__).parent
INVENTARIO = BASE / "datos" / "inventario.csv"
VENTAS = BASE / "datos" / "ventas"
PROCESADAS = VENTAS / "procesadas"
COPIAS = BASE / "datos" / "copias"
SALIDA = BASE / "salida"
CAMPOS = ["sku", "producto", "categoria", "stock", "stock_minimo",
          "precio_coste", "precio_venta", "proveedor"]


# ---------------------------------------------------------------- ficheros

def cargar_inventario() -> dict[str, dict]:
    with open(INVENTARIO, encoding="utf-8") as f:
        inv = {}
        for fila in csv.DictReader(f, delimiter=";"):
            fila["stock"] = int(fila["stock"])
            fila["stock_minimo"] = int(fila["stock_minimo"])
            fila["precio_coste"] = float(fila["precio_coste"])
            fila["precio_venta"] = float(fila["precio_venta"])
            inv[fila["sku"]] = fila
        return inv


def guardar_inventario(inv: dict, copia_seguridad: bool = True) -> Path | None:
    """Guarda el inventario actualizado (antes hace una copia de seguridad con fecha)."""
    copia = None
    if copia_seguridad and INVENTARIO.exists():
        COPIAS.mkdir(parents=True, exist_ok=True)
        copia = COPIAS / f"inventario_{datetime.now():%Y%m%d_%H%M%S}.csv"
        shutil.copy(INVENTARIO, copia)
    with open(INVENTARIO, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, delimiter=";")
        w.writeheader()
        for p in inv.values():
            w.writerow({k: p[k] for k in CAMPOS})
    return copia


def leer_ventas(carpeta: Path) -> tuple[list[dict], list[Path]]:
    """Lee todos los CSV de una carpeta de ventas (fecha;sku;cantidad)."""
    ventas, ficheros = [], sorted(carpeta.glob("*.csv"))
    for fichero in ficheros:
        with open(fichero, encoding="utf-8") as f:
            for fila in csv.DictReader(f, delimiter=";"):
                ventas.append({"fecha": fila["fecha"], "sku": fila["sku"].strip(),
                               "cantidad": int(fila["cantidad"]), "origen": fichero.name})
    return ventas, ficheros


# ---------------------------------------------------------------- lógica

def aplicar_ventas(inv: dict, ventas: list[dict]) -> dict:
    """Descuenta stock y acumula estadísticas. Avisa de SKUs desconocidos o sin stock."""
    stats = {"unidades": defaultdict(int), "ingresos": 0.0, "beneficio": 0.0,
             "errores": [], "dias": set()}
    for v in ventas:
        p = inv.get(v["sku"])
        if p is None:
            stats["errores"].append(f"{v['origen']}: SKU desconocido '{v['sku']}'")
            continue
        vendidas = min(v["cantidad"], p["stock"])
        if vendidas < v["cantidad"]:
            stats["errores"].append(f"{v['origen']}: {p['producto']} sin stock suficiente "
                                    f"(pedidas {v['cantidad']}, había {p['stock']})")
        p["stock"] -= vendidas
        stats["unidades"][v["sku"]] += vendidas
        stats["ingresos"] += vendidas * p["precio_venta"]
        stats["beneficio"] += vendidas * (p["precio_venta"] - p["precio_coste"])
        stats["dias"].add(v["fecha"])
    return stats


def media_diaria(ventas: list[dict]) -> dict[str, float]:
    """Unidades vendidas al día de media por producto, usando todo el historial."""
    dias = {v["fecha"] for v in ventas} or {"-"}
    total = defaultdict(int)
    for v in ventas:
        total[v["sku"]] += v["cantidad"]
    return {sku: n / len(dias) for sku, n in total.items()}


def calcular_pedidos(inv: dict, medias: dict, dias_cobertura: int) -> dict[str, list]:
    """
    Para cada producto por debajo del mínimo calcula cuánto pedir:
    lo suficiente para cubrir 'dias_cobertura' días según la venta media diaria
    del historial, y como mínimo hasta el doble del stock mínimo.
    """
    pedidos = defaultdict(list)
    for sku, p in inv.items():
        if p["stock"] <= p["stock_minimo"]:
            media = medias.get(sku, 0)
            objetivo = max(math.ceil(media * dias_cobertura), p["stock_minimo"] * 2)
            cantidad = objetivo - p["stock"]
            if cantidad > 0:
                pedidos[p["proveedor"]].append({**p, "pedir": cantidad, "media": media})
    return pedidos


def exportar_pedidos(pedidos: dict) -> list[Path]:
    SALIDA.mkdir(exist_ok=True)
    rutas = []
    for proveedor, lineas in pedidos.items():
        ruta = SALIDA / f"pedido_{proveedor.replace(' ', '_')}_{datetime.now():%Y%m%d}.csv"
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["sku", "producto", "cantidad", "precio_coste", "subtotal"])
            for l in lineas:
                w.writerow([l["sku"], l["producto"], l["pedir"],
                            f"{l['precio_coste']:.2f}", f"{l['pedir'] * l['precio_coste']:.2f}"])
            w.writerow(["", "TOTAL", "", "", f"{sum(l['pedir'] * l['precio_coste'] for l in lineas):.2f}"])
        rutas.append(ruta)
    return rutas


# ---------------------------------------------------------------- informe

def generar_html(inv, stats, pedidos, ficheros) -> str:
    valor = sum(p["stock"] * p["precio_coste"] for p in inv.values())
    agotados = [p for p in inv.values() if p["stock"] == 0]
    bajos = [p for p in inv.values() if 0 < p["stock"] <= p["stock_minimo"]]

    top = sorted(stats["unidades"].items(), key=lambda x: -x[1])[:5]
    maximo = top[0][1] if top else 1
    barras = "".join(
        f'<div class="fila"><span class="cat">{escape(inv[s]["producto"])}</span>'
        f'<div class="barra"><div class="relleno" style="width:{u / maximo * 100:.0f}%"></div></div>'
        f'<span class="num">{u} uds</span></div>' for s, u in top) or "<p>Sin ventas nuevas.</p>"

    def estado(p):
        if p["stock"] == 0:
            return '<span class="tag rojo">Agotado</span>'
        if p["stock"] <= p["stock_minimo"]:
            return '<span class="tag ambar">Stock bajo</span>'
        return '<span class="tag verde">OK</span>'

    filas = "".join(
        f'<tr><td>{escape(p["sku"])}</td><td>{escape(p["producto"])}</td><td>{escape(p["categoria"])}</td>'
        f'<td class="r">{p["stock"]}</td><td class="r">{p["stock_minimo"]}</td>'
        f'<td class="r">{stats["unidades"].get(p["sku"], 0)}</td><td>{estado(p)}</td></tr>'
        for p in sorted(inv.values(), key=lambda p: (p["stock"] > p["stock_minimo"], p["stock"])))

    bloques_pedido = ""
    for prov, lineas in pedidos.items():
        total = sum(l["pedir"] * l["precio_coste"] for l in lineas)
        items = "".join(f'<li>{escape(l["producto"])}: <b>{l["pedir"]} uds</b></li>' for l in lineas)
        bloques_pedido += f'<div class="pedido"><h3>🚚 {escape(prov)}</h3><ul>{items}</ul><p>Total: <b>{total:.2f} €</b></p></div>'
    bloques_pedido = bloques_pedido or "<p>✅ No hace falta pedir nada.</p>"

    errores = "".join(f"<li>{escape(e)}</li>" for e in stats["errores"])
    errores = f'<div class="card"><h2>⚠️ Incidencias</h2><ul>{errores}</ul></div>' if errores else ""

    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Informe de inventario</title>
<style>
 body{{font-family:system-ui,sans-serif;max-width:1000px;margin:40px auto;padding:0 20px;color:#1f2937;background:#f9fafb}}
 h1{{margin-bottom:4px}} .sub{{color:#6b7280;margin-top:0}}
 .kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0}}
 .kpi{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:14px}} .kpi b{{display:block;font-size:22px;margin-top:4px}}
 .card{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px;margin-bottom:18px}}
 .dos{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
 .fila{{display:flex;align-items:center;gap:10px;margin:8px 0}} .cat{{width:170px;font-size:14px}}
 .num{{width:70px;text-align:right}} .barra{{flex:1;background:#ecfdf5;border-radius:6px;height:14px}}
 .relleno{{background:#10b981;height:100%;border-radius:6px}}
 .pedido{{border:1px solid #e5e7eb;border-radius:8px;padding:4px 14px;margin-bottom:10px}} .pedido h3{{margin:10px 0 4px}}
 table{{width:100%;border-collapse:collapse;font-size:14px}} td,th{{padding:7px 8px;border-bottom:1px solid #f3f4f6;text-align:left}}
 .r{{text-align:right}} .tag{{padding:2px 8px;border-radius:999px;font-size:12px;font-weight:600}}
 .rojo{{background:#fee2e2;color:#b91c1c}} .ambar{{background:#fef3c7;color:#92400e}} .verde{{background:#d1fae5;color:#065f46}}
</style></head><body>
<h1>🏪 Informe de inventario</h1>
<p class="sub">Generado el {datetime.now():%d/%m/%Y %H:%M} · {len(ficheros)} fichero(s) de ventas procesado(s)</p>
<div class="kpis">
 <div class="kpi">Ventas<b>{stats['ingresos']:.2f} €</b></div>
 <div class="kpi">Beneficio<b style="color:#059669">{stats['beneficio']:.2f} €</b></div>
 <div class="kpi">Valor del stock<b>{valor:.2f} €</b></div>
 <div class="kpi">Alertas<b style="color:#dc2626">{len(agotados)} agotados · {len(bajos)} bajos</b></div>
</div>
{errores}
<div class="dos">
 <div class="card"><h2>🔥 Más vendidos</h2>{barras}</div>
 <div class="card"><h2>📦 Pedidos generados</h2>{bloques_pedido}</div>
</div>
<div class="card"><h2>Inventario</h2>
<table><tr><th>SKU</th><th>Producto</th><th>Categoría</th><th class="r">Stock</th><th class="r">Mínimo</th><th class="r">Vendidas</th><th>Estado</th></tr>{filas}</table></div>
</body></html>"""


# ---------------------------------------------------------------- main

def main() -> None:
    p = argparse.ArgumentParser(description="Actualiza el stock con las ventas y genera pedidos.")
    p.add_argument("--simular", action="store_true", help="No modifica el inventario ni mueve ficheros")
    p.add_argument("--dias", type=int, default=14, help="Días de venta que debe cubrir cada pedido (14)")
    args = p.parse_args()

    inv = cargar_inventario()
    ventas, ficheros = leer_ventas(VENTAS)
    historial, _ = leer_ventas(PROCESADAS) if PROCESADAS.exists() else ([], [])
    stats = aplicar_ventas(inv, ventas)
    pedidos = calcular_pedidos(inv, media_diaria(historial + ventas), args.dias)

    SALIDA.mkdir(exist_ok=True)
    informe = SALIDA / "informe_inventario.html"
    informe.write_text(generar_html(inv, stats, pedidos, ficheros), encoding="utf-8")
    rutas = exportar_pedidos(pedidos)

    print(f"🧾 {len(ficheros)} fichero(s) de ventas · {sum(stats['unidades'].values())} unidades vendidas")
    print(f"💶 Ventas: {stats['ingresos']:.2f} €  |  Beneficio: {stats['beneficio']:.2f} €")
    for e in stats["errores"]:
        print(f"⚠️  {e}")
    for prov, lineas in pedidos.items():
        print(f"🚚 Pedido a {prov}: " + ", ".join(f"{l['producto']} x{l['pedir']}" for l in lineas))

    if args.simular:
        print("🔎 Modo simulación: no se ha modificado ningún fichero de datos")
    elif not ficheros:
        print("ℹ️  No hay ventas nuevas: el inventario no se ha modificado")
    else:
        copia = guardar_inventario(inv)
        PROCESADAS.mkdir(exist_ok=True)
        for f in ficheros:
            shutil.move(str(f), PROCESADAS / f.name)
        print(f"💾 Inventario actualizado (copia de seguridad: {copia.name})")

    print(f"📄 Informe: {informe}")
    for r in rutas:
        print(f"📦 Pedido:  {r}")


if __name__ == "__main__":
    main()
