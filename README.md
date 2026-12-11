# 🏪 Inventario de Tienda Automático

> 🤖 **Proyecto desarrollado con IA.** Lo he creado con ayuda de inteligencia artificial, inspirándome en mi experiencia trabajando en tienda, para practicar la automatización de procesos con Python.

Script en **Python** que **automatiza el control de stock de una tienda**. Procesa los ficheros de ventas de cada día, **actualiza el inventario**, detecta los productos con **stock bajo o agotados**, **genera los pedidos de compra** a cada proveedor y crea un **informe HTML** con ventas, beneficio y productos más vendidos.

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![HTML](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![IA](https://img.shields.io/badge/Hecho%20con-IA-8A2BE2?style=for-the-badge)

---

## ✨ Qué hace

**Aplicación con pantalla (se abre en el navegador):**
- 🛒 **Registra ventas** y descuenta el stock al momento. No deja vender más unidades de las que hay.
- ➕ **Repone stock** cuando llega mercancía.
- 🆕 **Da de alta y de baja productos.**
- 🚨 **Muestra alertas** de stock bajo y agotado con colores.
- 📦 **Genera los pedidos** a proveedores con un botón, y se pueden descargar en CSV.
- 📊 **Abre el informe completo** con un clic.

**Proceso automático (también desde la propia app):**

1. 📥 **Lee las ventas nuevas** de la carpeta `datos/ventas/`, con un CSV por día.
2. ➖ **Descuenta las unidades vendidas** del inventario y guarda antes una **copia de seguridad** con fecha.
3. 🚨 **Detecta** los productos **agotados** o por debajo del **stock mínimo**.
4. 🚚 **Genera los pedidos de compra** agrupados por proveedor (un CSV por proveedor). La cantidad se calcula según la **venta media diaria** para cubrir los próximos 14 días.
5. 📊 **Crea un informe HTML** con ventas, beneficio, valor del stock, productos más vendidos e incidencias.
6. 📁 **Mueve las ventas procesadas** a `datos/ventas/procesadas/` para no contarlas dos veces.
7. ⚠️ **Detecta errores** en los datos: productos desconocidos o ventas de más unidades de las que hay en stock.

## 🖼️ Capturas

**Aplicación**

![Aplicación de inventario](InventarioTienda/captura_app.png)

**Informe generado**

![Informe de inventario](InventarioTienda/captura_informe.png)

## 📂 Estructura

```
InventarioTienda/
├── app_inventario.py          # Aplicación con pantalla (se abre en el navegador)
├── inventario.py              # Lógica: ventas, stock, pedidos e informe
├── datos/
│   ├── inventario.csv         # Productos, stock, mínimos, precios y proveedor
│   ├── ventas/                # Aquí van los CSV de ventas de cada día
│   │   └── procesadas/        # Se crea al ejecutar
│   └── copias/                # Copias de seguridad automáticas
└── salida/                    # Informe HTML y pedidos generados
```

## ▶️ Cómo usarlo

**Requisitos:** Python 3.10 o superior. No hace falta instalar nada más.

> 📁 Los ficheros del proyecto están en la carpeta [`InventarioTienda/`](InventarioTienda). Los comandos de abajo se ejecutan desde dentro de ella (`cd InventarioTienda`).

### Opción 1: con la aplicación (recomendado)

```bash
python app_inventario.py
```

Se abre sola en el navegador. Si hay ficheros de ventas sin procesar, aparece un aviso con el botón **Importar ventas**. Todo lo que haces se guarda automáticamente en los CSV de la carpeta `datos/`. Para cerrar la aplicación, pulsa `Ctrl + C` en la terminal.

### Opción 2: desde la terminal

```bash
# Probar sin modificar ningún fichero (recomendado la primera vez)
python inventario.py --simular

# Procesar las ventas y actualizar el inventario
python inventario.py

# Pedidos para cubrir 21 días de ventas en lugar de 14
python inventario.py --dias 21
```

Salida en la terminal:

```
🧾 3 fichero(s) de ventas · 87 unidades vendidas
💶 Ventas: 1662.65 €  |  Beneficio: 1087.25 €
⚠️  ventas_2026-12-10.csv: Chaqueta acolchada sin stock suficiente (pedidas 3, había 2)
⚠️  ventas_2026-12-10.csv: SKU desconocido 'GOR-999'
🚚 Pedido a Textiles Norte: Camiseta básica negra x67, Sudadera cuello redondo x22
🚚 Pedido a Denim Sur: Pantalón chino beige x20
💾 Inventario actualizado (copia de seguridad: inventario_20261210_191351.csv)
📄 Informe: salida/informe_inventario.html
```

Al día siguiente, solo tienes que dejar el nuevo CSV de ventas en `datos/ventas/` y volver a ejecutar el script.

## ⚙️ Formato de los ficheros

**`datos/inventario.csv`**
```
sku;producto;categoria;stock;stock_minimo;precio_coste;precio_venta;proveedor
CAM-001;Camiseta básica blanca;Camisetas;40;15;4.50;12.95;Textiles Norte
```

**`datos/ventas/ventas_AAAA-MM-DD.csv`**
```
fecha;sku;cantidad
2026-12-08;CAM-001;6
```

## 🧠 Lo que he aprendido

- Automatizar un **proceso de negocio real** de principio a fin
- Crear una **aplicación web local** con `http.server`: rutas GET y POST, formularios, validación y descarga de ficheros
- Leer y escribir **CSV** y gestionar ficheros y carpetas (`pathlib`, `shutil`)
- Hacer **copias de seguridad** antes de modificar datos y ofrecer un **modo simulación**
- Calcular **reposición de stock** a partir de la venta media
- Usar la **IA como apoyo** para diseñar, programar y documentar

---

👤 **Autor:** Gabriel González-Chamarro · [GitHub](https://github.com/gabiggg-prog)
