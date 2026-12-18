"""Exportar e importar los apuntes como hoja de Calc (.ods).

El archivo tiene dos pestañas:
  «Apuntes»: una fila por apunte, con las columnas de COLUMNAS (en cualquier orden).
  «Categorías»: Tipo y Categoría, en el orden que tienen en la aplicación (opcional).
Lo que escribe exportar() lo lee leer() sin pérdidas, también después de editarlo en Calc.
"""
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from xml.sax.saxutils import escape

from .datos import GASTO, INGRESO, MESES, ErrorDatos, leer_importe, sin_acentos

TABLA = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
OFICINA = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
TEXTO = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
APUNTES, CATEGORIAS = "Apuntes", "Categorías"
COLUMNAS = ["Año", "Mes", "Tipo", "Fecha", "Concepto", "Categoría", "Importe", "Fijo"]
COLUMNAS_CAT = ["Tipo", "Categoría"]
TIPOS = {"gasto": GASTO, "ingreso": INGRESO}
SI = {"si", "x", "1", "true", "verdadero"}


@dataclass
class Hoja:
    categorias: dict = field(default_factory=lambda: {INGRESO: [], GASTO: []})
    apuntes: list = field(default_factory=list)
    avisos: list = field(default_factory=list)

    @property
    def anios(self):
        return sorted({a["anio"] for a in self.apuntes})


# ---------------------------------------------------------------- lectura
def _celda(c):
    """(texto, valor) de una celda; valor es el número como Decimal, la fecha ISO, un booleano o None."""
    texto = " ".join("".join(p.itertext()) for p in c.findall(TEXTO + "p")).strip()
    tipo = c.get(OFICINA + "value-type")
    if tipo in ("float", "currency", "percentage"):
        return texto, Decimal(c.get(OFICINA + "value"))
    if tipo == "date":
        return texto, c.get(OFICINA + "date-value", "")[:10]
    if tipo == "boolean":
        return texto, c.get(OFICINA + "boolean-value") == "true"
    return texto, None


def _filas(tabla, ancho):
    """Filas con contenido: (número, [celdas]). Calc agrupa las iguales seguidas: aquí se expanden."""
    n = 1
    for fila in tabla.iter(TABLA + "table-row"):
        veces, celdas = int(fila.get(TABLA + "number-rows-repeated", 1)), []
        for c in fila:
            if c.tag in (TABLA + "table-cell", TABLA + "covered-table-cell") and len(celdas) < ancho:
                rep = int(c.get(TABLA + "number-columns-repeated", 1))
                celdas += [_celda(c)] * min(rep, ancho - len(celdas))
        celdas += [("", None)] * (ancho - len(celdas))
        if any(t or v is not None for t, v in celdas):
            for i in range(veces):
                yield n + i, celdas
        n += veces


def _columnas(tabla, nombres, pestana):
    """Filas de datos como diccionarios {columna: (texto, valor)}, localizando las columnas por su título."""
    filas = _filas(tabla, 64)
    cab = next(filas, None)
    titulos = [sin_acentos(t) for t, _ in cab[1]] if cab else []
    pos = {}
    for n in nombres:
        if sin_acentos(n) not in titulos:
            raise ErrorDatos(f"En la pestaña «{pestana}» falta la columna «{n}» en la primera fila.")
        pos[n] = titulos.index(sin_acentos(n))
    for numero, celdas in filas:
        yield numero, {n: celdas[i] for n, i in pos.items()}


def _entero(t, v):
    if isinstance(v, Decimal) and v == v.to_integral_value():
        return int(v)
    return int(t) if re.fullmatch(r"\d+", t) else None


def leer(ruta):
    try:
        with zipfile.ZipFile(ruta) as z:
            raiz = ET.fromstring(z.read("content.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError) as e:
        raise ErrorDatos("No se puede leer el archivo: no parece una hoja de Calc (.ods).") from e
    tablas = {t.get(TABLA + "name"): t for t in raiz.iter(TABLA + "table")}
    if APUNTES not in tablas:
        raise ErrorDatos(f"No es una hoja exportada por Dietario: falta la pestaña «{APUNTES}».")
    hoja = Hoja()
    if CATEGORIAS in tablas:
        for n, c in _columnas(tablas[CATEGORIAS], COLUMNAS_CAT, CATEGORIAS):
            tipo, nombre = TIPOS.get(sin_acentos(c["Tipo"][0])), " ".join(c["Categoría"][0].split())
            if tipo is None:
                raise ErrorDatos(f"{CATEGORIAS}, fila {n}: el tipo tiene que ser Gasto o Ingreso.")
            if nombre and nombre not in hoja.categorias[tipo]:
                hoja.categorias[tipo].append(nombre)
    try:
        for n, c in _columnas(tablas[APUNTES], COLUMNAS, APUNTES):
            hoja.apuntes.append(_apunte(hoja, n, c))
    except InvalidOperation as e:
        raise ErrorDatos("El archivo tiene un número que no se puede leer.") from e
    return hoja


def _apunte(hoja, n, c):
    concepto = " ".join(c["Concepto"][0].split())
    donde = f"{APUNTES}, fila {n} ({concepto or 'sin concepto'})"
    anio = _entero(*c["Año"])
    if anio is None or not 1900 <= anio <= 2999:
        raise ErrorDatos(f"{donde}: el año «{c['Año'][0]}» no es válido.")
    t_mes, v_mes = c["Mes"]
    mes = _entero(t_mes, v_mes) or next((i for i, m in enumerate(MESES, 1)
                                         if sin_acentos(m) == sin_acentos(t_mes)), None)
    if mes is None or not 1 <= mes <= 12:
        raise ErrorDatos(f"{donde}: el mes «{t_mes}» no es válido (escribe de 1 a 12 o su nombre).")
    tipo = TIPOS.get(sin_acentos(c["Tipo"][0]))
    if tipo is None:
        raise ErrorDatos(f"{donde}: el tipo tiene que ser Gasto o Ingreso.")

    t_imp, v_imp = c["Importe"]
    importe = None
    if isinstance(v_imp, Decimal):
        importe = int((v_imp * 100).quantize(Decimal(1), ROUND_HALF_UP))
    elif t_imp:
        try:
            importe = leer_importe(t_imp)
        except ValueError:
            hoja.avisos.append(f"{donde}: no se entiende el importe «{t_imp}»; queda pendiente.")
    if importe is not None and importe < 0:
        hoja.avisos.append(f"{donde}: el importe es negativo; queda pendiente.")
        importe = None

    t_fecha, fecha = c["Fecha"]
    if t_fecha and not isinstance(fecha, str):
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", t_fecha)
        fecha = f"{m[3]}-{int(m[2]):02}-{int(m[1]):02}" if m else None
        try:
            fecha = date.fromisoformat(fecha).isoformat() if fecha else None
        except ValueError:
            fecha = None
        if not fecha:
            hoja.avisos.append(f"{donde}: no se entiende la fecha «{t_fecha}»; queda sin fecha.")
    if fecha and fecha[:7] != f"{anio}-{mes:02}":
        hoja.avisos.append(f"{donde}: la fecha {fecha} no es de {MESES[mes - 1].lower()} de {anio}.")

    t_fijo, v_fijo = c["Fijo"]
    fijo = v_fijo if isinstance(v_fijo, bool) else sin_acentos(t_fijo) in SI
    categoria = " ".join(c["Categoría"][0].split()) or None
    if categoria and sin_acentos(categoria) == sin_acentos("(sin categoría)"):
        categoria = None
    return dict(anio=anio, mes=mes, tipo=tipo, fecha=fecha or None, concepto=concepto,
                categoria=categoria, importe=importe, fijo=int(fijo))


# ---------------------------------------------------------------- escritura
MANIFIESTO = """<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">
 <manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>
 <manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
</manifest:manifest>"""
CABECERA = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0"
 xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" office:version="1.2">
<office:automatic-styles>
 <number:number-style style:name="N2"><number:number number:decimal-places="2"
  number:min-decimal-places="2" number:min-integer-digits="1" number:grouping="true"/></number:number-style>
 <number:date-style style:name="D1"><number:day number:style="long"/><number:text>/</number:text>
  <number:month number:style="long"/><number:text>/</number:text><number:year number:style="long"/></number:date-style>
 <style:style style:name="euros" style:family="table-cell" style:data-style-name="N2"/>
 <style:style style:name="fecha" style:family="table-cell" style:data-style-name="D1"/>
 <style:style style:name="titulo" style:family="table-cell"><style:text-properties fo:font-weight="bold"/></style:style>
 {anchos}
</office:automatic-styles>
<office:body><office:spreadsheet>
"""
PIE = "</office:spreadsheet></office:body></office:document-content>"


def _texto(t, estilo=None):
    if not t:
        return "<table:table-cell/>"
    e = f' table:style-name="{estilo}"' if estilo else ""
    return f'<table:table-cell office:value-type="string"{e}><text:p>{escape(t)}</text:p></table:table-cell>'


def _numero(v, estilo=None, mostrar=None):
    e = f' table:style-name="{estilo}"' if estilo else ""
    return (f'<table:table-cell office:value-type="float" office:value="{v}"{e}>'
            f'<text:p>{mostrar or v}</text:p></table:table-cell>')


def _tabla(nombre, anchos, filas):
    cols = "".join(f'<table:table-column table:style-name="c{nombre[:3]}{i}"/>' for i in range(len(anchos)))
    return (f'<table:table table:name="{escape(nombre)}">{cols}' +
            "".join(f"<table:table-row>{''.join(f)}</table:table-row>" for f in filas) + "</table:table>")


def _anchos(nombre, anchos):
    return "".join(f'<style:style style:name="c{nombre[:3]}{i}" style:family="table-column">'
                   f'<style:table-column-properties style:column-width="{a}cm"/></style:style>'
                   for i, a in enumerate(anchos))


def exportar(ruta, apuntes, categorias):
    """Escribe los apuntes (filas de Libro.todos) y las categorías ({tipo: [nombres]})."""
    anchos_a, anchos_c = [1.6, 1.3, 2.0, 2.4, 7.0, 5.5, 2.6, 1.3], [2.0, 6.0]
    filas = [[_texto(c, "titulo") for c in COLUMNAS]]
    for a in apuntes:
        if a["fecha"]:
            fecha = (f'<table:table-cell office:value-type="date" office:date-value="{a["fecha"]}" '
                     f'table:style-name="fecha"><text:p>{"/".join(reversed(a["fecha"].split("-")))}'
                     '</text:p></table:table-cell>')
        else:
            fecha = "<table:table-cell/>"
        importe = ("<table:table-cell/>" if a["importe"] is None else
                   _numero(f"{Decimal(a['importe']) / 100:.2f}", "euros",
                           f"{Decimal(a['importe']) / 100:.2f}".replace(".", ",")))
        filas.append([_numero(a["anio"]), _numero(a["mes"]), _texto(a["tipo"].capitalize()), fecha,
                      _texto(a["concepto"]), _texto(a["nombre_categoria"] or ""), importe,
                      _texto("Sí" if a["fijo"] else "")])
    cats = [[_texto(c, "titulo") for c in COLUMNAS_CAT]] + \
           [[_texto(t.capitalize()), _texto(n)] for t in (GASTO, INGRESO) for n in categorias[t]]
    contenido = (CABECERA.replace("{anchos}", _anchos(APUNTES, anchos_a) + _anchos(CATEGORIAS, anchos_c)) +
                 _tabla(APUNTES, anchos_a, filas) + _tabla(CATEGORIAS, anchos_c, cats) + PIE)
    try:
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.spreadsheet",
                       zipfile.ZIP_STORED)
            z.writestr("META-INF/manifest.xml", MANIFIESTO)
            z.writestr("content.xml", contenido)
    except OSError as e:
        raise ErrorDatos(f"No se ha podido guardar el archivo: {e}") from e
