import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dietario import ods
from dietario.datos import GASTO, INGRESO, ErrorDatos, Libro, leer_importe, meses_con_datos


def apunte(**k):
    return {"anio": 2026, "mes": 1, "tipo": GASTO, "fecha": None, "concepto": "X",
            "categoria": None, "importe": 100, "fijo": 0, **k}


def hoja_ods(ruta, filas, columnas=None):
    """Hoja como la que guardaría Calc: textos y números escritos a mano."""
    def celda(v):
        if v is None or v == "":
            return "<table:table-cell/>"
        if isinstance(v, (int, float)):
            return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
    filas = [columnas or ods.COLUMNAS] + filas
    xml = ('<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
           'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><table:table table:name="Apuntes">' +
           "".join("<table:table-row>" + "".join(map(celda, f)) + "</table:table-row>" for f in filas) +
           '<table:table-row table:number-rows-repeated="1000"><table:table-cell '
           'table:number-columns-repeated="1024"/></table:table-row></table:table></office:document-content>')
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("content.xml", xml)


class Importes(unittest.TestCase):
    def test_validos(self):
        for t, c in {"54,30": 5430, "54.30": 5430, "54.3": 5430, "1.456,20 €": 145620, "1456,2": 145620,
                     "1.456": 145600, "1.234.567,89": 123456789, "0": 0, "12": 1200, "": None, "  ": None}.items():
            self.assertEqual(leer_importe(t), c, t)

    def test_no_validos(self):
        for t in ("-5", "abc", "1,234", "1,2,3", "12.3456", "5+5", "1.45,2", ",", "1e5"):
            with self.assertRaises(ValueError, msg=t):
                leer_importe(t)


class Media(unittest.TestCase):
    def test_meses_con_datos(self):
        self.assertEqual(meses_con_datos([0] * 12, [0] * 12), [])
        self.assertEqual(meses_con_datos([100] * 12, [0] * 12), list(range(12)))
        # solo ingresos, solo gastos, ambos iguales (saldo cero) y un hueco entre medias
        self.assertEqual(meses_con_datos([5, 0, 0, 7] + [0] * 8, [0, 3, 0, 7] + [0] * 8), [0, 1, 3])


class ConLibro(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ruta = Path(self.dir.name) / "p.db"
        self.l = Libro(self.ruta)

    def tearDown(self):
        self.l.cerrar()
        self.dir.cleanup()

    def test_guardar_editar_y_persistir(self):
        self.l.guardar(apunte(importe=None), apunte(tipo=INGRESO, importe=500))
        a = dict(self.l.apuntes(2026, 1, GASTO)[0])
        self.l.guardar({**a, "importe": 250, "mes": 2})
        self.l.cerrar()
        self.l = Libro(self.ruta)
        self.assertEqual(self.l.totales(2026)[GASTO][:3], [0, 250, 0])
        self.assertEqual(self.l.totales(2026)[INGRESO][0], 500)

    def test_deshacer_y_rehacer(self):
        self.l.guardar(apunte())
        self.l.borrar([self.l.apuntes(2026, 1, GASTO)[0]["id"]])
        self.l.deshacer()
        self.assertEqual(len(self.l.apuntes(2026, 1, GASTO)), 1)
        self.l.rehacer()
        self.assertEqual(len(self.l.apuntes(2026, 1, GASTO)), 0)
        self.l.deshacer()
        self.l.deshacer()
        self.assertFalse(self.l.puede_deshacer)
        self.l.deshacer()
        self.assertEqual(self.l.anios(), [])

    def test_un_fallo_no_deja_cambios_a_medias(self):
        with self.assertRaises(Exception):
            self.l.guardar(apunte(), apunte(mes=13))
        self.assertEqual(self.l.anios(), [])
        self.assertFalse(self.l.puede_deshacer)

    def test_categorias(self):
        luz, agua = [c["id"] for c in self.l.categorias(GASTO) if c["nombre"] in ("Luz", "Agua")]
        self.l.guardar(apunte(categoria=luz), apunte())
        self.assertEqual(self.l.gastos_por_categoria(2026)[-1][0], "(sin categoría)")
        with self.assertRaises(ErrorDatos):
            self.l.renombrar_categoria(GASTO, luz, " agua ")
        self.l.renombrar_categoria(GASTO, luz, "Electricidad")
        self.assertEqual(self.l.buscar("electric")[0]["importe"], 100)
        self.l.borrar_categoria(luz, agua)
        self.assertEqual(dict(self.l.gastos_por_categoria(2026))["Agua"][0], 100)

    def test_buscar_sin_acentos(self):
        self.l.guardar(apunte(concepto="Devolución Zapatería"))
        self.assertEqual(len(self.l.buscar("zapateria DEVOLUCION")), 1)
        self.assertEqual(len(self.l.buscar("otro")), 0)

    def test_copia_y_restaurar(self):
        self.l.guardar(apunte())
        copia = Path(self.dir.name) / "copia.db"
        self.l.copia(copia)
        self.l.guardar(apunte())
        self.l.restaurar(copia)
        self.assertEqual(len(self.l.apuntes(2026, 1, GASTO)), 1)
        malo = Path(self.dir.name) / "malo.db"
        malo.write_text("esto no es una copia")
        with self.assertRaises(ErrorDatos):
            self.l.restaurar(malo)
        self.assertEqual(len(self.l.apuntes(2026, 1, GASTO)), 1)

    def exportar(self, anio=2026):
        f = Path(self.dir.name) / "h.ods"
        cats = {t: [c["nombre"] for c in self.l.categorias(t)] for t in (GASTO, INGRESO)}
        ods.exportar(f, self.l.todos(anio), cats)
        return f

    def test_exportar_e_importar(self):
        luz = next(c["id"] for c in self.l.categorias(GASTO) if c["nombre"] == "Luz")
        self.l.anadir_categoria(GASTO, "Mascotas & <otros>")
        self.l.guardar(apunte(concepto="Luz", categoria=luz, importe=None, fijo=1),
                       apunte(concepto="Alquiler «piso»", importe=123456789, fecha="2026-01-31", fijo=1),
                       apunte(tipo=INGRESO, concepto="Nómina", importe=5, mes=12),
                       apunte(anio=2025, concepto="Otro año"))
        campos = ("anio", "mes", "tipo", "fecha", "concepto", "nombre_categoria", "importe", "fijo")
        antes = [tuple(a[c] for c in campos) for a in self.l.todos(2026)]
        f = self.exportar()
        with zipfile.ZipFile(f) as z:
            self.assertEqual(z.namelist()[0], "mimetype")
        h = ods.leer(f)
        self.assertEqual((h.anios, h.avisos), ([2026], []))
        self.assertIn("Mascotas & <otros>", h.categorias[GASTO])
        self.l.borrar_categoria(luz)
        self.l.importar(h)
        self.l.importar(h)      # repetir no duplica
        self.assertEqual([tuple(a[c] for c in campos) for a in self.l.todos(2026)], antes)
        self.assertEqual(len(self.l.todos(2025)), 1)        # los otros años no se tocan

    def test_importar_editado_a_mano(self):
        f = Path(self.dir.name) / "h.ods"
        cols = ["fijo", "Importe", "Categoria", "Concepto", "Fecha", "Tipo", "MES", "Año"]
        hoja_ods(f, [["x", "1.456,20", "luz", "Luz", "05/02/2027", "gasto", "Febrero", 2027],
                     ["", 54.3, "", "Paga", "", "Ingreso", 3, 2027],
                     ["", "mucho", "", "Raro", "31/02/2027", "Gasto", 4, 2027]], cols)
        h = ods.leer(f)
        self.assertEqual(len(h.avisos), 2)
        self.l.importar(h)
        a, b, c = self.l.todos(2027)
        self.assertEqual((a["mes"], a["fecha"], a["importe"], a["fijo"], a["nombre_categoria"]),
                         (2, "2027-02-05", 145620, 1, "Luz"))
        self.assertEqual((b["tipo"], b["importe"], b["fijo"]), (INGRESO, 5430, 0))
        self.assertEqual((c["importe"], c["fecha"]), (None, None))
        hoja_ods(f, [["", 1, "", "X", "", "Gasto", 13, 2027]])
        with self.assertRaises(ErrorDatos):
            ods.leer(f)
        hoja_ods(f, [], ["Año", "Mes"])
        with self.assertRaises(ErrorDatos):
            ods.leer(f)

    def test_importar_archivo_ajeno(self):
        f = Path(self.dir.name) / "x.ods"
        f.write_text("no")
        with self.assertRaises(ErrorDatos):
            ods.leer(f)


if __name__ == "__main__":
    unittest.main()
