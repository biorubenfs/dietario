"""Crea un libro con datos ficticios y guarda capturas de la ventana principal.

Uso, desde la carpeta del proyecto (necesita escritorio gráfico):
    python3 -B docs/capturas.py
No toca tus datos ni tu configuración: todo se crea en una carpeta temporal.
"""
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
SALIDA = APP / "docs" / "capturas"
TMP = Path(tempfile.mkdtemp(prefix="dietario-capturas-"))
sys.path.insert(0, str(APP))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QPalette  # noqa: E402
from PyQt5.QtWidgets import QAbstractItemView, QApplication  # noqa: E402
from dietario.datos import GASTO, INGRESO, Libro  # noqa: E402
from dietario import ui  # noqa: E402

ANIO = 2026
rnd = random.Random(7)
db = TMP / "mock.db"
db.unlink(missing_ok=True)
libro = Libro(db)
cat = {(t, c["nombre"]): c["id"] for t in (GASTO, INGRESO) for c in libro.categorias(t)}


def ap(mes, tipo, dia, concepto, categoria, euros, fijo=0):
    return {"anio": ANIO, "mes": mes, "tipo": tipo,
            "fecha": f"{ANIO}-{mes:02d}-{dia:02d}" if dia else None,
            "concepto": concepto, "categoria": cat[(tipo, categoria)],
            "importe": None if euros is None else round(euros * 100), "fijo": fijo}


apuntes = []
for m in range(1, 13):
    apuntes += [
        ap(m, INGRESO, 28 if m != 12 else 22, "Nómina Ana", "Nómina", 1980, 1),
        ap(m, INGRESO, 30 if m != 2 else 27, "Nómina Luis", "Nómina", 1645.50, 1),
        ap(m, GASTO, 1, "Hipoteca", "Vivienda (hipoteca/alquiler)", 742.18, 1),
        ap(m, GASTO, 5, "Comunidad", "Comunidad / IBI", 65, 1),
        ap(m, GASTO, 8, "Fibra y móviles", "Internet y teléfono", 58.90, 1),
        ap(m, GASTO, 12, "Netflix + Spotify", "Suscripciones", 28.98, 1),
        ap(m, GASTO, 3, "Aportación plan de ahorro", "Ahorro / inversión", 300, 1),
        ap(m, GASTO, 15, "Compra semanal", "Alimentación", rnd.uniform(380, 520)),
        ap(m, GASTO, 22, "Mercado y fruta", "Alimentación", rnd.uniform(60, 110)),
        ap(m, GASTO, 18, "Gasolina", "Transporte / combustible", rnd.uniform(90, 150)),
        ap(m, GASTO, 20, "Cena / salidas", "Ocio y restaurantes", rnd.uniform(60, 190)),
    ]
    if m % 2 == 0:
        apuntes += [ap(m, GASTO, 10, "Factura luz", "Luz", rnd.uniform(70, 130)),
                    ap(m, GASTO, 14, "Factura agua", "Agua", rnd.uniform(30, 45))]
    if m in (1, 2, 3, 11, 12):
        apuntes.append(ap(m, GASTO, 9, "Gas natural", "Gas", rnd.uniform(60, 120)))
    if m in (6, 12):
        apuntes.append(ap(m, INGRESO, 20, "Paga extra", "Paga extra", 1650))
    if m in (3, 9):
        apuntes.append(ap(m, GASTO, 7, "Ropa temporada", "Ropa y calzado", rnd.uniform(120, 260)))
apuntes += [
    ap(3, GASTO, 25, "Seguro coche", "Coche (seguro, ITV, taller)", 412.60),
    ap(5, GASTO, 11, "Dentista", "Salud / farmacia", 180),
    ap(7, GASTO, 2, "Vacaciones: apartamento", "Ocio y restaurantes", 950),
    ap(8, GASTO, 6, "Vacaciones: viaje", "Transporte / combustible", 320),
    ap(9, GASTO, 4, "Libros y material escolar", "Educación", 236.45),
    ap(10, GASTO, 16, "IBI", "Comunidad / IBI", 389.70),
    ap(10, INGRESO, 21, "Clases particulares", "Trabajos extra", 240),
    ap(11, GASTO, 13, "Lavadora nueva", "Hogar", 479),
    ap(12, GASTO, 19, "Regalos de Navidad", "Regalos", 420),
    ap(12, GASTO, 23, "Cena de Nochebuena", "Alimentación", 145.30),
    ap(12, GASTO, 0, "Lotería de Navidad", "Otros gastos", 60),
    ap(12, GASTO, 0, "Revisión caldera", "Hogar", None),
    ap(12, INGRESO, 0, "Intereses cuenta remunerada", "Intereses / inversiones", 34.12),
]
libro.guardar(*apuntes)

app = QApplication(sys.argv[:1])
ui.preparar(app)
app.setOrganizationName("dietario-capturas")   # no leer la geometría guardada del usuario
pal = app.palette()
for rol in range(QPalette.NColorRoles):
    pal.setColor(QPalette.Inactive, QPalette.ColorRole(rol), pal.color(QPalette.Active, QPalette.ColorRole(rol)))
app.setPalette(pal)
v = ui.Ventana(libro, db)
v.anio = ANIO
v.resize(1320, 860)
v.show()
for vista in v.findChildren(QAbstractItemView):
    vista.viewport().setAttribute(Qt.WA_Hover, False)


def captura(fila, nombre):
    v.nav.setCurrentRow(fila)
    v.refrescar()
    fin = time.time() + 0.5
    while time.time() < fin:
        app.processEvents()
    v.grab().save(str(SALIDA / nombre))
    print("ok", nombre)


SALIDA.mkdir(parents=True, exist_ok=True)
captura(12, "mes.png")
captura(ui.RESUMEN, "resumen-anual.png")
libro.cerrar()
shutil.rmtree(TMP)
