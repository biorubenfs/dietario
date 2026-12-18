"""Ventana principal."""
import argparse
import sqlite3
import sys
import traceback
import unicodedata
from pathlib import Path

from PyQt5.QtCore import (QDate, QLibraryInfo, QLocale, QLockFile, QSettings, QSize,
                          QStandardPaths, Qt, QTranslator)
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPalette
from PyQt5.QtWidgets import (
    QAction, QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget,
    QToolBar, QVBoxLayout, QWidget)

from . import VERSION, ods
from .datos import GASTO, INGRESO, MESES, ErrorDatos, Libro, meses_con_datos
from .dialogos import DialogoApunte, DialogoFijos
from .widgets import (AMBAR, ES, ROJO, VERDE, Barras, Cifra, Grafico, Panel, Tabla,
                      es_oscuro, eur, icono, porcentaje, texto)

RESUMEN, CATEGORIAS = 0, 13         # filas del panel lateral; 1 a 12 son los meses


def boton(ic, t, accion):
    b = QPushButton(icono(ic), t)
    b.clicked.connect(lambda: accion())
    return b


def pagina(w):
    v = QVBoxLayout(w)
    v.setContentsMargins(16, 12, 16, 12)
    v.setSpacing(12)
    return v


def con_signo(c):
    return VERDE if c >= 0 else ROJO


def enumerar(anios):
    """[2025, 2026, 2027] -> «2025, 2026 y 2027»."""
    t = [str(a) for a in sorted(anios)]
    return " y ".join(filter(None, [", ".join(t[:-1]), t[-1]]))


def fecha_corta(f):
    return "/".join(reversed(f.split("-"))) if f else ""


class Apuntes(QWidget):
    """Lista de gastos o de ingresos de un mes."""
    def __init__(self, v, tipo, titulo):
        super().__init__()
        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        h = QHBoxLayout()
        self.total = texto("", 1.1, True)
        h.addWidget(texto(titulo, 1.1, True))
        h.addWidget(self.total)
        h.addStretch()
        h.addWidget(boton("list-add", "Añadir", lambda: v.nuevo(tipo)))
        caja.addLayout(h)
        self.t = v.tabla_apuntes(["Concepto", "Categoría", "Fecha", "Importe"])
        cab = self.t.horizontalHeader()
        for c, modo in enumerate((QHeaderView.Stretch, QHeaderView.Stretch,
                                  QHeaderView.ResizeToContents, QHeaderView.ResizeToContents)):
            cab.setSectionResizeMode(c, modo)
        cab.setSectionsClickable(True)
        cab.setSortIndicatorShown(True)
        cab.setSortIndicator(-1, Qt.AscendingOrder)
        cab.sectionClicked.connect(self._ordenar)
        caja.addWidget(self.t)
        self.filas, self.orden = [], None          # orden: (columna, descendente) o None

    def _ordenar(self, col):
        """Cada clic en una columna ordenable alterna: ascendente → descendente → sin ordenar."""
        if col in self.ORDENABLES:
            if not self.orden or self.orden[0] != col:
                self.orden = (col, False)
            elif not self.orden[1]:
                self.orden = (col, True)
            else:
                self.orden = None
        self.poner(self.filas)

    @staticmethod
    def _clave_texto(t):
        t = unicodedata.normalize("NFD", t or "").casefold()
        return "".join(ch for ch in t if not unicodedata.combining(ch))

    ORDENABLES = {0: "concepto", 1: "nombre_categoria", 2: "fecha", 3: "importe"}

    def _ordenadas(self, filas):
        if not self.orden:
            return list(filas)
        col, desc = self.orden
        campo = self.ORDENABLES[col]
        vacias = [f for f in filas if f[campo] in (None, "")]   # sin categoría / fecha / importe: al final
        llenas = [f for f in filas if f[campo] not in (None, "")]
        clave = (lambda f: f[campo]) if campo == "importe" else (lambda f: self._clave_texto(f[campo]))
        return sorted(llenas, key=clave, reverse=desc) + vacias

    def poner(self, filas):
        self.filas = filas
        cab = self.t.horizontalHeader()
        if self.orden:
            cab.setSortIndicator(self.orden[0], Qt.DescendingOrder if self.orden[1] else Qt.AscendingOrder)
        else:
            cab.setSortIndicator(-1, Qt.AscendingOrder)
        filas = self._ordenadas(filas)
        self.total.setText(eur(sum(f["importe"] or 0 for f in filas)))
        self.t.setRowCount(0)
        self.t.setRowCount(len(filas))
        for i, f in enumerate(filas):
            self.t.celda(i, 0, f["concepto"], id_=f["id"])
            self.t.celda(i, 1, f["nombre_categoria"] or "(sin categoría)",
                         None if f["nombre_categoria"] else AMBAR)
            self.t.celda(i, 2, fecha_corta(f["fecha"]))
            self.t.celda(i, 3, eur(f["importe"]), AMBAR if f["importe"] is None else None)


class VistaMes(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        v = pagina(self)
        h = QHBoxLayout()
        self.titulo = texto("", 1.7, True)
        h.addWidget(self.titulo)
        h.addStretch()
        h.addWidget(boton("edit-copy", "Traer fijos del mes anterior", ventana.traer_fijos))
        v.addLayout(h)
        fila = QHBoxLayout()
        self.cifras = [Cifra(t) for t in ("Ingresos", "Gastos", "Saldo del mes", "Saldo acumulado")]
        for c in self.cifras:
            fila.addWidget(c)
        v.addLayout(fila)
        self.gas, self.ing = Apuntes(ventana, GASTO, "Gastos"), Apuntes(ventana, INGRESO, "Ingresos")
        der = Panel()
        d = QVBoxLayout(der)
        d.setContentsMargins(12, 12, 4, 12)
        der.setMinimumWidth(200)
        d.addWidget(texto("Gastos por categoría", 1.1, True))
        self.barras = Barras()
        marco = QWidget()
        m = QVBoxLayout(marco)
        m.setContentsMargins(0, 0, 10, 0)
        m.addWidget(self.barras)
        m.addStretch()
        rollo = QScrollArea()
        rollo.setWidgetResizable(True)
        rollo.setFrameShape(QFrame.NoFrame)
        rollo.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rollo.setBackgroundRole(QPalette.Base)
        rollo.setWidget(marco)
        marco.setAutoFillBackground(False)
        d.addWidget(rollo)
        sp = QSplitter()
        for w in (self.gas, self.ing, der):
            sp.addWidget(w)
        sp.setStretchFactor(0, 3)
        sp.setStretchFactor(1, 2)
        sp.setSizes([560, 400, 250])
        sp.setChildrenCollapsible(False)
        v.addWidget(sp, 1)

    def poner(self, anio, mes):
        libro = self.v.libro
        gas, ing = libro.apuntes(anio, mes, GASTO), libro.apuntes(anio, mes, INGRESO)
        tot = libro.totales(anio)
        saldos = [a - b for a, b in zip(tot[INGRESO], tot[GASTO])]
        self.titulo.setText(f"{MESES[mes - 1]} {anio}")
        for cifra, tipo, filas in ((self.cifras[0], INGRESO, ing), (self.cifras[1], GASTO, gas)):
            pend = sum(f["importe"] is None for f in filas)
            cifra.poner(tot[tipo][mes - 1], f"{len(filas)} apunte{'s' * (len(filas) != 1)}" +
                        (f", {pend} sin importe" if pend else ""))
        s, i = saldos[mes - 1], tot[INGRESO][mes - 1]
        self.cifras[2].poner(s, f"Ahorro del {porcentaje(s, i)}" if i and s >= 0 else
                             "Has gastado más de lo ingresado" if s < 0 else "", True)
        self.cifras[3].poner(sum(saldos[:mes]), "Suma de saldos desde enero", True)
        self.gas.poner(gas)
        self.ing.poner(ing)
        self.barras.poner([(n, v[mes - 1]) for n, v in libro.gastos_por_categoria(anio)])


class VistaAnual(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        v = pagina(self)
        self.titulo = texto("", 1.7, True)
        v.addWidget(self.titulo)
        h = QHBoxLayout()
        self.t = t = Tabla(["Mes", "Ingresos", "Gastos", "Saldo", "Acumulado", "% ahorro"], range(1, 6), 25)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.setFixedHeight(14 * 25 + t.horizontalHeader().sizeHint().height() + 4)
        t.setMinimumWidth(560)
        t.abrir.connect(ventana.ir)
        h.addWidget(t, 6)
        pan = Panel()
        pv = QVBoxLayout(pan)
        cab = QHBoxLayout()
        cab.addWidget(texto("Ingresos y gastos por mes (€)", 1.1, True))
        cab.addStretch(1)
        self.grafico = Grafico()
        self.grafico.poner_modo(QSettings().value("grafico_anual", "barras"))
        for modo, t in (("barras", "Barras"), ("lineas", "Líneas")):
            b = QPushButton(t)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setChecked(modo == self.grafico.modo)
            b.setToolTip(f"Ver el gráfico en {t.lower()}")
            b.toggled.connect(lambda activo, m=modo: activo and self.cambiar_modo(m))
            cab.addWidget(b)
        pv.addLayout(cab)
        pv.addWidget(self.grafico, 1)
        h.addWidget(pan, 5)
        v.addLayout(h)
        v.addWidget(texto("Gastos por categoría y mes (€, sin céntimos)", 1.1, True))
        self.g = g = Tabla(["Categoría"] + [m[:3] for m in MESES] + ["Total"], range(1, 14), 25)
        g.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        g.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        g.setColumnWidth(0, 215)
        v.addWidget(g, 1)

    def cambiar_modo(self, modo):
        self.grafico.poner_modo(modo)
        QSettings().setValue("grafico_anual", modo)

    def poner(self, anio):
        libro = self.v.libro
        self.titulo.setText(f"Resumen anual {anio}")
        tot = libro.totales(anio)
        ing, gas = tot[INGRESO], tot[GASTO]
        saldo = [a - b for a, b in zip(ing, gas)]
        self.t.setRowCount(14)
        filas = [(MESES[i], ing[i], gas[i], saldo[i], sum(saldo[:i + 1])) for i in range(12)]
        filas.append(("Total", sum(ing), sum(gas), sum(saldo), None))
        con_datos = meses_con_datos(ing, gas)
        n_meses = len(con_datos) or 1       # sin datos, la media es cero
        filas.append(("Media", *(round(sum(s) / n_meses) for s in (ing, gas, saldo)), None))
        for f, (n, a, b, s, ac) in enumerate(filas):
            neg = f > 11
            self.t.celda(f, 0, n, negrita=neg, id_=None if neg else f + 1)
            self.t.celda(f, 1, eur(a), negrita=neg)
            self.t.celda(f, 2, eur(b), negrita=neg)
            self.t.celda(f, 3, eur(s), con_signo(s) if s else None, neg)
            self.t.celda(f, 4, "" if ac is None else eur(ac), con_signo(ac) if ac else None)
            self.t.celda(f, 5, "" if f == 13 else porcentaje(s, a), negrita=neg)
        self.t.item(13, 0).setToolTip(
            "Media mensual de los 12 meses del año" if len(con_datos) == 12 else
            "Media de los meses con ingresos o gastos: " +
            (", ".join(MESES[i].lower() for i in con_datos) or "ninguno"))
        self.grafico.poner(ing, gas)

        cats = libro.gastos_por_categoria(anio)
        tope = max([1] + [x for _, v in cats for x in v])
        self.g.setRowCount(0)
        self.g.setRowCount(len(cats))
        for f, (n, v) in enumerate(cats):
            self.g.celda(f, 0, n)
            for m, c in enumerate(v):
                it = self.g.celda(f, m + 1, ES.toString(round(c / 100)) if c else "–")
                if c > 0:
                    tono = QColor(self.palette().color(QPalette.Highlight))
                    tono.setAlpha(int(20 + 130 * (c / tope) ** .6))
                    it.setBackground(tono)
                    it.setToolTip(f"{n}, {MESES[m].lower()}: {eur(c)}")
            self.g.celda(f, 13, ES.toString(round(sum(v) / 100)), negrita=True).setToolTip(eur(sum(v)))


class ListaCategorias(QWidget):
    def __init__(self, ventana, tipo, titulo):
        super().__init__()
        self.v, self.tipo = ventana, tipo
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.addWidget(texto(titulo, 1.1, True))
        self.t = Tabla(["Nombre", "Apuntes"], [1])
        self.t.setSelectionMode(Tabla.SingleSelection)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t.setColumnWidth(1, 90)
        self.t.abrir.connect(lambda _: self.renombrar())
        self.t.borrar.connect(lambda _: self.eliminar())
        c.addWidget(self.t)
        b = QHBoxLayout()
        for ic, n, f in (("list-add", "Añadir", self.anadir), ("edit-rename", "Renombrar", self.renombrar),
                         ("edit-delete", "Eliminar", self.eliminar), ("go-up", "Subir", lambda: self.mover(-1)),
                         ("go-down", "Bajar", lambda: self.mover(1))):
            b.addWidget(boton(ic, n, f))
        b.addStretch()
        c.addLayout(b)

    def poner(self):
        fila = self.t.currentRow()
        self.filas = self.v.libro.categorias(self.tipo)
        self.t.setRowCount(0)
        self.t.setRowCount(len(self.filas))
        for i, c in enumerate(self.filas):
            self.t.celda(i, 0, c["nombre"], id_=c["id"])
            self.t.celda(i, 1, str(c["usos"]))
        if 0 <= fila:
            self.t.selectRow(min(fila, len(self.filas) - 1))

    def actual(self):
        i = self.t.currentRow()
        if 0 <= i < len(self.filas):
            return self.filas[i]
        self.v.statusBar().showMessage("Elige antes una categoría de la lista.", 5000)

    def anadir(self):
        n, ok = QInputDialog.getText(self, "Añadir categoría", f"Nombre de la nueva categoría de {self.tipo}:")
        if ok:
            self.v.hacer(lambda: self.v.libro.anadir_categoria(self.tipo, n))

    def renombrar(self):
        c = self.actual()
        if c:
            n, ok = QInputDialog.getText(self, "Renombrar categoría",
                                         "Nuevo nombre (cambiará en todos sus apuntes):", text=c["nombre"])
            if ok:
                self.v.hacer(lambda: self.v.libro.renombrar_categoria(self.tipo, c["id"], n))

    def eliminar(self):
        c = self.actual()
        if not c:
            return
        destino = None
        if c["usos"]:
            otras = {"(dejarlos sin categoría)": None, **{o["nombre"]: o["id"] for o in self.filas if o["id"] != c["id"]}}
            n, ok = QInputDialog.getItem(self, "Eliminar categoría",
                                         f"«{c['nombre']}» tiene {c['usos']} apunte(s). Pasarlos a:",
                                         list(otras), 0, False)
            if not ok:
                return
            destino = otras[n]
        self.v.hacer(lambda: self.v.libro.borrar_categoria(c["id"], destino),
                     f"Categoría «{c['nombre']}» eliminada. Ctrl+Z para deshacer.")

    def mover(self, d):
        c, i = self.actual(), self.t.currentRow()
        if c and 0 <= i + d < len(self.filas):
            ids = [f["id"] for f in self.filas]
            ids[i], ids[i + d] = ids[i + d], ids[i]
            self.t.setCurrentCell(i + d, 0)
            self.v.hacer(lambda: self.v.libro.ordenar_categorias(ids))


class VistaCategorias(QWidget):
    def __init__(self, ventana):
        super().__init__()
        v = pagina(self)
        v.addWidget(texto("Categorías", 1.7, True))
        v.addWidget(texto("Son comunes a todos los años."))
        h = QHBoxLayout()
        h.setSpacing(16)
        self.listas = [ListaCategorias(ventana, GASTO, "Gastos"), ListaCategorias(ventana, INGRESO, "Ingresos")]
        for x in self.listas:
            h.addWidget(x)
        v.addLayout(h, 1)

    def poner(self):
        for x in self.listas:
            x.poner()


class VistaBusqueda(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        v = pagina(self)
        self.titulo, self.nota = texto("", 1.7, True), texto("")
        v.addWidget(self.titulo)
        v.addWidget(self.nota)
        self.t = ventana.tabla_apuntes(["Concepto", "Mes", "Tipo", "Categoría", "Importe"])
        for c, w in ((1, 140), (2, 80), (3, 220), (4, 110)):
            self.t.setColumnWidth(c, w)
        v.addWidget(self.t)

    def poner(self, busca):
        filas = self.v.libro.buscar(busca)
        self.titulo.setText(f"Resultados de «{busca}»")
        g, i = (sum(f["importe"] or 0 for f in filas if f["tipo"] == t) for t in (GASTO, INGRESO))
        self.nota.setText(f"{len(filas)} apunte(s). Gastos: {eur(g)}. Ingresos: {eur(i)}." if filas else
                          "No hay ningún apunte con ese concepto o categoría.")
        self.t.setRowCount(0)
        self.t.setRowCount(len(filas))
        for n, f in enumerate(filas):
            self.t.celda(n, 0, f["concepto"], id_=f["id"])
            self.t.celda(n, 1, f"{MESES[f['mes'] - 1]} {f['anio']}")
            self.t.celda(n, 2, f["tipo"].capitalize())
            self.t.celda(n, 3, f["nombre_categoria"] or "(sin categoría)")
            self.t.celda(n, 4, eur(f["importe"]), AMBAR if f["importe"] is None else None)


class Ventana(QMainWindow):
    def __init__(self, libro, ruta):
        super().__init__()
        self.libro, self.ruta = libro, ruta
        hoy = QDate.currentDate()
        self.anio = hoy.year()
        self.setWindowTitle("Dietario")
        self.resize(1320, 860)

        self.nav = QListWidget()
        self.nav.setFixedWidth(190)
        self.nav.setFrameShape(QFrame.NoFrame)
        for ic, n in [("office-chart-bar", "Resumen anual")] + \
                     [("view-calendar-month", m) for m in MESES] + [("tag", "Categorías")]:
            it = QListWidgetItem(icono(ic), n)
            it.setSizeHint(QSize(0, 34))
            self.nav.addItem(it)
        self.pila = QStackedWidget()
        self.anual, self.mensual = VistaAnual(self), VistaMes(self)
        self.cats, self.busqueda = VistaCategorias(self), VistaBusqueda(self)
        for w in (self.anual, self.mensual, self.cats, self.busqueda):
            self.pila.addWidget(w)
        c = QWidget()
        h = QHBoxLayout(c)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self.nav)
        h.addWidget(self.pila, 1)
        self.setCentralWidget(c)
        self.barra()
        self.statusBar()
        self.nav.setCurrentRow(hoy.month())
        self.nav.currentRowChanged.connect(lambda _: self.buscador.clear())
        self.nav.currentRowChanged.connect(lambda _: self.refrescar())
        self.nav.itemClicked.connect(lambda _: self.buscador.clear())
        self.refrescar()
        geo = QSettings().value("geometria")
        if geo:
            self.restoreGeometry(geo)

    def barra(self):
        def accion(menu, ic, t, f, atajo=None):
            a = QAction(icono(ic), t, self)
            a.triggered.connect(lambda: f())
            if atajo:
                a.setShortcut(QKeySequence(atajo))
            menu.addAction(a)
            return a
        archivo, editar, ayuda = (self.menuBar().addMenu(n) for n in ("&Archivo", "&Editar", "A&yuda"))
        importar = accion(archivo, "document-import", "Importar .ods…", self.importar)
        exportar = accion(archivo, "document-export", "Exportar año a .ods…", self.exportar, "Ctrl+E")
        archivo.addSeparator()
        accion(archivo, "document-save-as", "Guardar copia de seguridad…", self.copia, "Ctrl+S")
        accion(archivo, "document-revert", "Restaurar copia de seguridad…", self.restaurar)
        archivo.addSeparator()
        accion(archivo, "application-exit", "Salir", self.close, "Ctrl+Q")
        nuevo = accion(editar, "list-add", "Nuevo apunte", self.nuevo, "Ctrl+N")
        self.a_des = accion(editar, "edit-undo", "Deshacer", lambda: self.hacer(self.libro.deshacer), "Ctrl+Z")
        self.a_reh = accion(editar, "edit-redo", "Rehacer", lambda: self.hacer(self.libro.rehacer), "Ctrl+Shift+Z")
        accion(editar, "edit-find", "Buscar", lambda: (self.buscador.setFocus(), self.buscador.selectAll()), "Ctrl+F")
        accion(ayuda, "help-about", "Acerca de Dietario", self.acerca)

        tb = QToolBar("Principal")
        tb.setMovable(False)
        tb.setContextMenuPolicy(Qt.PreventContextMenu)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        tb.addWidget(QLabel("  Año: "))
        self.c_anio = QComboBox()
        self.c_anio.activated[str].connect(lambda a: self.poner_anio(int(a)))
        tb.addWidget(self.c_anio)
        tb.addSeparator()
        for a in (nuevo, self.a_des, importar, exportar):
            tb.addAction(a)
        hueco = QWidget()
        hueco.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(hueco)
        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText("Buscar en todos los años")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.setFixedWidth(250)
        self.buscador.textChanged.connect(lambda _: self.refrescar())
        tb.addWidget(self.buscador)

    def tabla_apuntes(self, columnas):
        t = Tabla(columnas, [len(columnas) - 1])
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        t.abrir.connect(self.editar)
        t.borrar.connect(self.borrar)
        t.setContextMenuPolicy(Qt.CustomContextMenu)

        def menu(pos):
            ids = t.elegidos()
            if ids:
                m = QMenu(t)
                if len(ids) == 1:
                    m.addAction(icono("document-edit"), "Editar…", lambda: self.editar(ids[0]))
                m.addAction(icono("edit-delete"), "Eliminar", lambda: self.borrar(ids))
                m.exec_(t.viewport().mapToGlobal(pos))
        t.customContextMenuRequested.connect(menu)
        return t

    # ---------------------------------------------------------- navegación
    @property
    def mes(self):
        f = self.nav.currentRow()
        return f if 1 <= f <= 12 else None

    def ir(self, fila):
        self.nav.setCurrentRow(fila)

    def poner_anio(self, anio):
        self.anio = anio
        self.refrescar()

    def refrescar(self):
        anios = set(self.libro.anios()) | {self.anio, QDate.currentDate().year()}
        self.c_anio.clear()
        self.c_anio.addItems(str(a) for a in range(max(anios) + 1, min(anios) - 2, -1))
        self.c_anio.setCurrentText(str(self.anio))
        self.a_des.setEnabled(self.libro.puede_deshacer)
        self.a_reh.setEnabled(self.libro.puede_rehacer)
        fila, busca = self.nav.currentRow(), self.buscador.text().strip()
        if busca:
            self.busqueda.poner(busca)
            self.pila.setCurrentWidget(self.busqueda)
        elif fila == RESUMEN:
            self.anual.poner(self.anio)
            self.pila.setCurrentWidget(self.anual)
        elif fila == CATEGORIAS:
            self.cats.poner()
            self.pila.setCurrentWidget(self.cats)
        else:
            self.mensual.poner(self.anio, fila)
            self.pila.setCurrentWidget(self.mensual)

    # ---------------------------------------------------------- acciones
    def hacer(self, f, mensaje=None):
        """Ejecuta un cambio, muestra el error si lo hay y refresca. Devuelve si ha ido bien."""
        try:
            f()
        except (ErrorDatos, OSError, sqlite3.Error) as e:
            QMessageBox.warning(self, "No se ha podido completar", str(e))
            return False
        finally:
            self.refrescar()
        if mensaje:
            self.statusBar().showMessage(mensaje, 8000)
        return True

    def nuevo(self, tipo=GASTO):
        DialogoApunte(self, self.libro, self.anio, self.mes or QDate.currentDate().month(), tipo).exec_()
        self.refrescar()

    def editar(self, id_):
        a = self.libro.apunte(id_)
        if a and DialogoApunte(self, self.libro, a["anio"], a["mes"], apunte=a).exec_():
            self.refrescar()

    def borrar(self, ids):
        self.hacer(lambda: self.libro.borrar(ids),
                   f"{len(ids)} apunte(s) eliminado(s). Ctrl+Z para deshacer.")

    def traer_fijos(self):
        d = DialogoFijos(self, self.libro, self.anio, self.mes)
        if not d.filas:
            QMessageBox.information(self, "Traer apuntes fijos", "El mes anterior no tiene apuntes.")
        elif d.exec_():
            self.refrescar()

    def importar(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Importar hojas de Dietario", str(Path.home()),
                                                "Hojas de Calc (*.ods)")
        for r in rutas:
            self.importar_hoja(r)

    def importar_hoja(self, ruta):
        nombre = Path(ruta).name
        try:
            hoja = ods.leer(ruta)
        except ErrorDatos as e:
            QMessageBox.warning(self, nombre, str(e))
            return
        if not hoja.apuntes:
            QMessageBox.information(self, nombre, "La hoja no tiene apuntes: no se importa nada.")
            return
        anios = enumerar(hoja.anios)
        ya = set(hoja.anios) & set(self.libro.anios())
        if ya:
            m = QMessageBox(QMessageBox.Question, nombre,
                            f"Ya hay apuntes de {enumerar(ya)}. "
                            f"Al importar se sustituirán todos los apuntes de {anios} por los "
                            f"{len(hoja.apuntes)} de la hoja.", parent=self)
            si = m.addButton("Sustituir", QMessageBox.AcceptRole)
            m.setDefaultButton(m.addButton("Cancelar", QMessageBox.RejectRole))
            m.exec_()
            if m.clickedButton() is not si:
                return
        if self.hacer(lambda: self.libro.importar(hoja)):
            self.poner_anio(hoja.anios[-1])
            m = QMessageBox(QMessageBox.Warning if hoja.avisos else QMessageBox.Information, nombre,
                            f"Importados {len(hoja.apuntes)} apuntes de {anios}." +
                            ("" if not hoja.avisos else f"\n\nHay {len(hoja.avisos)} aviso(s) que conviene revisar."),
                            QMessageBox.Ok, self)
            m.setDetailedText("\n".join(hoja.avisos))
            m.exec_()

    def exportar(self):
        apuntes = self.libro.todos(self.anio)
        if not apuntes:
            QMessageBox.information(self, "Exportar", f"No hay apuntes de {self.anio} que exportar.")
            return
        propuesta = Path.home() / f"gastos-{self.anio}.ods"
        r, _ = QFileDialog.getSaveFileName(self, f"Exportar {self.anio}", str(propuesta), "Hojas de Calc (*.ods)")
        if r:
            r = r if r.lower().endswith(".ods") else r + ".ods"
            cats = {t: [c["nombre"] for c in self.libro.categorias(t)] for t in (GASTO, INGRESO)}
            self.hacer(lambda: ods.exportar(r, apuntes, cats), f"{len(apuntes)} apuntes de {self.anio} exportados a {r}")

    def copia(self):
        propuesta = Path.home() / f"dietario-{QDate.currentDate().toString(Qt.ISODate)}.db"
        r, _ = QFileDialog.getSaveFileName(self, "Guardar copia de seguridad", str(propuesta),
                                           "Copia de Dietario (*.db)")
        if r and Path(r).resolve() == self.ruta.resolve():
            QMessageBox.warning(self, "Copia de seguridad", "Elige otro lugar: ese es el archivo en uso.")
        elif r:
            self.hacer(lambda: self.libro.copia(r), f"Copia guardada en {r}")

    def restaurar(self):
        r, _ = QFileDialog.getOpenFileName(self, "Restaurar copia de seguridad", str(Path.home()),
                                           "Copia de Dietario (*.db)")
        if r:
            self.hacer(lambda: self.libro.restaurar(r), "Copia restaurada. Ctrl+Z para deshacer.")

    def acerca(self):
        QMessageBox.about(self, "Acerca de Dietario",
                          f"Dietario {VERSION}\n\nTus datos están en:\n{self.ruta}")

    def closeEvent(self, e):
        QSettings().setValue("geometria", self.saveGeometry())
        super().closeEvent(e)


def preparar(app):
    """Nombre, idioma, estilo e iconos; válido también fuera de KDE."""
    app.setOrganizationName("dietario")
    app.setApplicationName("dietario")
    app.setApplicationDisplayName("Dietario")
    app.setDesktopFileName("dietario")
    QLocale.setDefault(ES)
    app.traductor = QTranslator()
    if app.traductor.load("qtbase_es", QLibraryInfo.location(QLibraryInfo.TranslationsPath)):
        app.installTranslator(app.traductor)
    iconos = "breeze-dark" if es_oscuro(app.palette()) else "breeze"
    QIcon.setFallbackThemeName(iconos)
    if QIcon.themeName().startswith("breeze"):      # que contrasten con el tema activo
        QIcon.setThemeName(iconos)
    sin_instalar = Path(__file__).resolve().parents[1] / "deb" / "dietario.png"
    app.setWindowIcon(QIcon(str(sin_instalar)) if sin_instalar.exists() else QIcon.fromTheme("dietario"))


def mostrar_fallo(tipo, valor, traza):
    """Sin esto, PyQt5 cierra la aplicación ante cualquier error no previsto."""
    traceback.print_exception(tipo, valor, traza)
    m = QMessageBox(QMessageBox.Critical, "Error inesperado",
                    "Ha ocurrido un error. Los cambios ya guardados no se han perdido.")
    m.setDetailedText("".join(traceback.format_exception(tipo, valor, traza)))
    m.exec_()


def main():
    p = argparse.ArgumentParser(prog="dietario", description="Control de gastos domésticos")
    p.add_argument("--datos", type=Path, metavar="ARCHIVO", help="usar otro archivo de datos")
    p.add_argument("--version", action="version", version=VERSION)
    args = p.parse_args()
    app = QApplication(sys.argv[:1])
    preparar(app)
    sys.excepthook = mostrar_fallo
    ruta = args.datos or Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) \
        / "dietario" / "dietario.db"
    try:
        ruta.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        cerrojo = QLockFile(str(ruta) + ".lock")
        cerrojo.setStaleLockTime(0)
        if not cerrojo.tryLock(100):
            QMessageBox.information(None, "Dietario", "La aplicación ya está abierta.")
            return
        libro = Libro(ruta)
    except (ErrorDatos, OSError, sqlite3.Error) as e:
        QMessageBox.critical(None, "Dietario", f"No se pueden abrir los datos.\n\n{e}\n\n{ruta}")
        sys.exit(1)
    v = Ventana(libro, ruta)
    v.show()
    if not libro.anios():
        m = QMessageBox(QMessageBox.Question, "Bienvenida",
                        "Todavía no hay apuntes. Puedes importar hojas exportadas desde Dietario "
                        "o empezar de cero.", parent=v)
        si = m.addButton("Importar hojas…", QMessageBox.AcceptRole)
        m.addButton("Empezar de cero", QMessageBox.RejectRole)
        m.exec_()
        if m.clickedButton() is si:
            v.importar()
    codigo = app.exec_()
    libro.cerrar()
    cerrojo.unlock()
    sys.exit(codigo)
