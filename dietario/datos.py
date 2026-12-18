"""Datos de la aplicación: un único archivo SQLite. Los importes son céntimos enteros."""
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
GASTO, INGRESO = "gasto", "ingreso"
CATEGORIAS = {
    INGRESO: ["Nómina", "Paga extra", "Trabajos extra", "Alquileres",
              "Intereses / inversiones", "Ayudas / subvenciones", "Regalos",
              "Otros ingresos"],
    GASTO: ["Vivienda (hipoteca/alquiler)", "Comunidad / IBI", "Luz", "Agua",
            "Gas", "Internet y teléfono", "Alimentación",
            "Transporte / combustible", "Coche (seguro, ITV, taller)",
            "Seguros", "Salud / farmacia", "Educación", "Ropa y calzado",
            "Ocio y restaurantes", "Suscripciones", "Hogar", "Regalos",
            "Ahorro / inversión", "Otros gastos"],
}
ESQUEMA = 1
MAX_DESHACER = 50
CREAR = """
CREATE TABLE categorias (
    id INTEGER PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('gasto', 'ingreso')),
    nombre TEXT NOT NULL CHECK (nombre <> ''),
    orden INTEGER NOT NULL,
    UNIQUE (tipo, nombre));
CREATE TABLE apuntes (
    id INTEGER PRIMARY KEY,
    anio INTEGER NOT NULL,
    mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    tipo TEXT NOT NULL CHECK (tipo IN ('gasto', 'ingreso')),
    fecha TEXT,                 -- AAAA-MM-DD; opcional
    concepto TEXT NOT NULL,
    categoria INTEGER REFERENCES categorias (id) ON DELETE SET NULL,
    importe INTEGER,            -- céntimos; NULL = pendiente de conocer
    fijo INTEGER NOT NULL DEFAULT 0);
CREATE INDEX apuntes_mes ON apuntes (anio, mes);
"""
CONSULTA = """SELECT a.*, c.nombre AS nombre_categoria
              FROM apuntes a LEFT JOIN categorias c ON c.id = a.categoria """


class ErrorDatos(Exception):
    """Error con un mensaje pensado para mostrarse tal cual."""


def leer_importe(texto):
    """Texto escrito por el usuario -> céntimos. Vacío -> None (pendiente).

    Admite coma o punto decimal: «1.456,20», «1456,20», «54.30». Un único punto
    seguido de tres cifras son miles: «1.456» es mil cuatrocientos cincuenta y seis.
    """
    t = re.sub(r"[\s€]", "", texto)
    if not t:
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{0,2})?", t) or re.fullmatch(r"\d+,\d{0,2}", t):
        t = t.replace(".", "").replace(",", ".")
    elif not re.fullmatch(r"\d+(\.\d{0,2})?", t):
        raise ValueError("Escribe un importe como 54,30 (sin signo menos).")
    try:
        c = int(Decimal(t) * 100)
    except InvalidOperation:
        raise ValueError("El importe no es válido.") from None
    if c > 10**11:
        raise ValueError("El importe es demasiado grande.")
    return c


def sin_acentos(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.casefold())
                   if not unicodedata.combining(c))


def meses_con_datos(ingresos, gastos):
    """Índices (0 a 11) de los meses que cuentan para la media: total de ingresos o de gastos distinto de cero."""
    return [i for i, (a, b) in enumerate(zip(ingresos, gastos)) if a or b]


class Libro:
    def __init__(self, ruta):
        self.con = sqlite3.connect(str(ruta))
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self._deshacer, self._rehacer = [], []
        version = self._comprobar(self.con)
        if version == 0:
            with self.con:
                self.con.executescript("BEGIN;" + CREAR + f"PRAGMA user_version = {ESQUEMA};")
                for tipo, nombres in CATEGORIAS.items():
                    self._nuevas_categorias(tipo, nombres)

    @staticmethod
    def _comprobar(con):
        """Versión del esquema (0 = archivo nuevo); ErrorDatos si no es utilizable."""
        try:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            sano = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        except sqlite3.DatabaseError as e:
            raise ErrorDatos(f"El archivo de datos no se puede leer: {e}") from e
        if version > ESQUEMA:
            raise ErrorDatos("Los datos son de una versión más nueva de la aplicación.")
        if not sano or (version == 0 and tablas) or (version and not {"categorias", "apuntes"} <= tablas):
            raise ErrorDatos("El archivo está dañado o no es de esta aplicación.")
        return version

    def cerrar(self):
        self.con.close()

    # ---------------------------------------------------------- cambios y deshacer
    @contextmanager
    def cambio(self):
        """Agrupa escrituras: se guardan todas o ninguna, y se deshacen juntas."""
        antes = self.con.serialize()
        with self.con:
            yield self.con
        self._deshacer = (self._deshacer + [antes])[-MAX_DESHACER:]
        self._rehacer.clear()

    def _volcar(self, imagen):
        aux = sqlite3.connect(":memory:")
        try:
            aux.deserialize(imagen)
            aux.backup(self.con)
        finally:
            aux.close()

    def _mover(self, origen, destino):
        if origen:
            actual = self.con.serialize()
            self._volcar(origen[-1])
            origen.pop()
            destino.append(actual)

    def deshacer(self):
        self._mover(self._deshacer, self._rehacer)

    def rehacer(self):
        self._mover(self._rehacer, self._deshacer)

    puede_deshacer = property(lambda self: bool(self._deshacer))
    puede_rehacer = property(lambda self: bool(self._rehacer))

    # ---------------------------------------------------------- copias
    def copia(self, ruta):
        dest = sqlite3.connect(str(ruta))
        try:
            self.con.backup(dest)
        except sqlite3.DatabaseError as e:
            raise ErrorDatos(f"No se ha podido guardar la copia: {e}") from e
        finally:
            dest.close()

    def restaurar(self, ruta):
        with open(ruta, "rb") as f:
            if f.read(16) != b"SQLite format 3\0":
                raise ErrorDatos("El archivo elegido no es una copia de seguridad.")
        origen = sqlite3.connect(str(ruta))
        try:
            if self._comprobar(origen) == 0:
                raise ErrorDatos("El archivo elegido no es una copia de seguridad.")
            antes = self.con.serialize()
            origen.backup(self.con)
        finally:
            origen.close()
        self._deshacer.append(antes)
        self._rehacer.clear()

    # ---------------------------------------------------------- categorías
    def categorias(self, tipo):
        return self.con.execute(
            """SELECT c.id, c.nombre, (SELECT COUNT(*) FROM apuntes WHERE categoria = c.id) AS usos
               FROM categorias c WHERE tipo = ? ORDER BY orden, id""", (tipo,)).fetchall()

    def _nuevas_categorias(self, tipo, nombres):
        for n in nombres:
            self.con.execute(
                """INSERT OR IGNORE INTO categorias (tipo, nombre, orden) VALUES (:tipo, :nombre,
                   (SELECT COALESCE(MAX(orden), 0) + 1 FROM categorias WHERE tipo = :tipo))""",
                {"tipo": tipo, "nombre": n})

    def _nombre_libre(self, tipo, nombre, propia=None):
        nombre = " ".join(nombre.split())
        if not nombre:
            raise ErrorDatos("El nombre no puede estar vacío.")
        for c in self.categorias(tipo):
            if c["id"] != propia and c["nombre"].casefold() == nombre.casefold():
                raise ErrorDatos(f"Ya existe la categoría «{c['nombre']}».")
        return nombre

    def anadir_categoria(self, tipo, nombre):
        nombre = self._nombre_libre(tipo, nombre)
        with self.cambio():
            self._nuevas_categorias(tipo, [nombre])

    def renombrar_categoria(self, tipo, id_, nombre):
        nombre = self._nombre_libre(tipo, nombre, id_)
        with self.cambio() as con:
            con.execute("UPDATE categorias SET nombre = ? WHERE id = ?", (nombre, id_))

    def borrar_categoria(self, id_, pasar_a=None):
        with self.cambio() as con:
            con.execute("UPDATE apuntes SET categoria = ? WHERE categoria = ?", (pasar_a, id_))
            con.execute("DELETE FROM categorias WHERE id = ?", (id_,))

    def ordenar_categorias(self, ids):
        with self.cambio() as con:
            con.executemany("UPDATE categorias SET orden = ? WHERE id = ?", list(enumerate(ids, 1)))

    # ---------------------------------------------------------- apuntes
    def anios(self):
        return [f[0] for f in self.con.execute("SELECT DISTINCT anio FROM apuntes ORDER BY anio")]

    def apuntes(self, anio, mes, tipo):
        """Primero los que tienen fecha, en orden; después los demás, según se añadieron."""
        return self.con.execute(CONSULTA + """WHERE anio = ? AND mes = ? AND a.tipo = ?
            ORDER BY fecha IS NULL, fecha, a.id""", (anio, mes, tipo)).fetchall()

    def apunte(self, id_):
        return self.con.execute(CONSULTA + "WHERE a.id = ?", (id_,)).fetchone()

    def guardar(self, *apuntes):
        """Añade los apuntes sin «id» y actualiza los que lo tienen."""
        campos = ("anio", "mes", "tipo", "fecha", "concepto", "categoria", "importe", "fijo")
        with self.cambio() as con:
            for a in apuntes:
                valores = [a[c] for c in campos]
                if a.get("id"):
                    con.execute(f"UPDATE apuntes SET {', '.join(c + ' = ?' for c in campos)} WHERE id = ?",
                                valores + [a["id"]])
                else:
                    con.execute(f"INSERT INTO apuntes ({', '.join(campos)}) VALUES (?,?,?,?,?,?,?,?)", valores)

    def borrar(self, ids):
        with self.cambio() as con:
            con.executemany("DELETE FROM apuntes WHERE id = ?", [(i,) for i in ids])

    def buscar(self, texto):
        palabras = sin_acentos(texto).split()
        filas = self.con.execute(CONSULTA + "ORDER BY anio DESC, mes DESC, a.id").fetchall()
        return [f for f in filas if all(
            p in sin_acentos(f"{f['concepto']} {f['nombre_categoria'] or ''}") for p in palabras)]

    def conceptos(self, tipo):
        """{concepto: última categoría usada}, para autocompletar."""
        return {f[0]: f[1] for f in self.con.execute(
            "SELECT concepto, categoria FROM apuntes WHERE tipo = ? AND concepto <> '' ORDER BY id", (tipo,))}

    # ---------------------------------------------------------- totales
    def totales(self, anio):
        """{tipo: [doce totales mensuales]}"""
        r = {GASTO: [0] * 12, INGRESO: [0] * 12}
        for f in self.con.execute("""SELECT tipo, mes, SUM(importe) FROM apuntes
                                     WHERE anio = ? AND importe IS NOT NULL GROUP BY tipo, mes""", (anio,)):
            r[f[0]][f[1] - 1] = f[2]
        return r

    def gastos_por_categoria(self, anio):
        """[(nombre, [doce totales])] en el orden del usuario; al final, los gastos sin categoría."""
        r = {c["id"]: (c["nombre"], [0] * 12) for c in self.categorias(GASTO)}
        r[None] = ("(sin categoría)", [0] * 12)
        for f in self.con.execute("""SELECT categoria, mes, SUM(importe) FROM apuntes
                WHERE anio = ? AND tipo = 'gasto' AND importe IS NOT NULL GROUP BY categoria, mes""", (anio,)):
            r[f[0]][1][f[1] - 1] = f[2]
        if not any(r[None][1]):
            del r[None]
        return list(r.values())

    # ---------------------------------------------------------- exportar e importar
    def todos(self, anio):
        """Los apuntes de un año, por mes y tipo, en el mismo orden en que se muestran."""
        return self.con.execute(CONSULTA + """WHERE anio = ?
            ORDER BY mes, a.tipo, fecha IS NULL, fecha, a.id""", (anio,)).fetchall()

    def importar(self, hoja):
        """Carga una hoja de ods.leer(), sustituyendo los apuntes que hubiera de los años que trae."""
        with self.cambio() as con:
            con.executemany("DELETE FROM apuntes WHERE anio = ?", [(a,) for a in hoja.anios])
            for tipo, nombres in hoja.categorias.items():
                self._nuevas_categorias(tipo, nombres)
            for a in hoja.apuntes:
                cat = None
                if a["categoria"]:
                    nombre = next((c["nombre"] for c in self.categorias(a["tipo"])
                                   if c["nombre"].casefold() == a["categoria"].casefold()), a["categoria"])
                    self._nuevas_categorias(a["tipo"], [nombre])
                    cat = con.execute("SELECT id FROM categorias WHERE tipo = ? AND nombre = ?",
                                      (a["tipo"], nombre)).fetchone()[0]
                con.execute("""INSERT INTO apuntes (anio, mes, tipo, fecha, concepto, categoria, importe, fijo)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (a["anio"], a["mes"], a["tipo"], a["fecha"], a["concepto"], cat, a["importe"],
                             a["fijo"]))
