"""Ventanas para escribir un apunte y para traer los fijos del mes anterior."""
from PyQt5.QtCore import QDate, Qt
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QCompleter, QDateEdit, QDialog,
                             QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView,
                             QLineEdit, QRadioButton, QVBoxLayout)

from .datos import GASTO, INGRESO, MESES, leer_importe
from .widgets import ROJO, Tabla, eur, icono, legible, texto, tinta


def botones(dialogo, aceptar):
    b = QDialogButtonBox()
    ok = b.addButton(aceptar, QDialogButtonBox.AcceptRole)
    ok.setIcon(icono("document-save"))
    ok.setDefault(True)
    b.addButton("Cancelar", QDialogButtonBox.RejectRole).setIcon(icono("dialog-cancel"))
    b.accepted.connect(dialogo.accept)
    b.rejected.connect(dialogo.reject)
    return b


class DialogoApunte(QDialog):
    """Crea un apunte o edita el que se le pase. Guarda en el libro al aceptar."""
    def __init__(self, padre, libro, anio, mes, tipo=GASTO, apunte=None):
        super().__init__(padre)
        self.libro, self.anio = libro, anio
        self.id = apunte["id"] if apunte else None
        self.setWindowTitle("Editar apunte" if apunte else "Nuevo apunte")
        self.setMinimumWidth(460)

        self.gasto, self.ingreso = QRadioButton("Gasto"), QRadioButton("Ingreso")
        tipos = QHBoxLayout()
        tipos.addWidget(self.gasto)
        tipos.addWidget(self.ingreso)
        tipos.addStretch()
        self.concepto = QLineEdit()
        self.categoria = QComboBox()
        self.categoria.setMaxVisibleItems(25)
        self.importe = QLineEdit()
        self.importe.setPlaceholderText("Déjalo vacío si aún no lo sabes")
        self.mes = QComboBox()
        self.mes.addItems(f"{m} {anio}" for m in MESES)
        self.mes.setMaxVisibleItems(12)
        self.con_fecha = QCheckBox()
        self.con_fecha.setToolTip("Anotar la fecha")
        self.con_fecha.setAccessibleName("Anotar la fecha")
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")
        self.fecha.setEnabled(False)
        self.con_fecha.toggled.connect(self.fecha.setEnabled)
        fechas = QHBoxLayout()
        fechas.addWidget(self.con_fecha)
        fechas.addWidget(self.fecha)
        fechas.addWidget(texto("opcional", tenue=True))
        fechas.addStretch()
        self.fijo = QCheckBox("Es fijo: se repite cada mes")
        self.error = texto("")
        self.error.hide()
        tinta(self.error, legible(ROJO, self.palette()))

        f = QFormLayout(self)
        f.setContentsMargins(18, 16, 18, 14)
        f.setVerticalSpacing(10)
        for rotulo, w in (("Tipo:", tipos), ("Concepto:", self.concepto), ("Importe (€):", self.importe),
                          ("Categoría:", self.categoria), ("Mes:", self.mes), ("Fecha:", fechas),
                          ("", self.fijo), ("", self.error)):
            f.addRow(rotulo, w)
        b = botones(self, "Guardar")
        if not apunte:
            otro = b.addButton("Guardar y añadir otro", QDialogButtonBox.ActionRole)
            otro.setIcon(icono("list-add"))
            otro.clicked.connect(self.guardar_y_otro)
        f.addRow(b)

        a = apunte or dict(tipo=tipo, concepto="", categoria=None, importe=None, mes=mes, fecha=None, fijo=0)
        (self.ingreso if a["tipo"] == INGRESO else self.gasto).setChecked(True)
        self.cambiar_tipo()
        self.ingreso.toggled.connect(self.cambiar_tipo)
        self.concepto.setText(a["concepto"])
        self.importe.setText("" if a["importe"] is None else eur(a["importe"])[:-2])
        self.categoria.setCurrentIndex(max(0, self.categoria.findData(a["categoria"])))
        self.mes.setCurrentIndex(a["mes"] - 1)
        hoy = QDate.currentDate()
        self.fecha.setDate(hoy if (hoy.year(), hoy.month()) == (anio, a["mes"]) else QDate(anio, a["mes"], 1))
        if a["fecha"]:
            self.fecha.setDate(QDate.fromString(a["fecha"], Qt.ISODate))
            self.con_fecha.setChecked(True)
        self.fijo.setChecked(bool(a["fijo"]))
        self.concepto.editingFinished.connect(self.sugerir_categoria)
        self.concepto.setFocus()

    @property
    def tipo(self):
        return INGRESO if self.ingreso.isChecked() else GASTO

    def cambiar_tipo(self):
        self.categoria.clear()
        self.categoria.addItem("(sin categoría)", None)
        for c in self.libro.categorias(self.tipo):
            self.categoria.addItem(c["nombre"], c["id"])
        self.usados = self.libro.conceptos(self.tipo)
        c = QCompleter(sorted(self.usados, key=str.casefold), self)
        c.setCaseSensitivity(Qt.CaseInsensitive)
        c.setFilterMode(Qt.MatchContains)
        self.concepto.setCompleter(c)

    def sugerir_categoria(self):
        """Un concepto ya usado propone la categoría de la última vez."""
        if self.categoria.currentData() is None:
            i = self.categoria.findData(self.usados.get(self.concepto.text().strip()))
            self.categoria.setCurrentIndex(max(0, i))

    def fallo(self, campo, mensaje):
        self.error.setText(mensaje)
        self.error.show()
        campo.setFocus()
        campo.selectAll()
        return False

    def guardar(self):
        concepto = " ".join(self.concepto.text().split())
        if not concepto:
            return self.fallo(self.concepto, "Escribe un concepto.")
        try:
            importe = leer_importe(self.importe.text())
        except ValueError as e:
            return self.fallo(self.importe, str(e))
        self.error.hide()
        self.libro.guardar(dict(
            id=self.id, anio=self.anio, mes=self.mes.currentIndex() + 1, tipo=self.tipo,
            fecha=self.fecha.date().toString(Qt.ISODate) if self.con_fecha.isChecked() else None,
            concepto=concepto, categoria=self.categoria.currentData(), importe=importe,
            fijo=int(self.fijo.isChecked())))
        return True

    def accept(self):
        if self.guardar():
            super().accept()

    def guardar_y_otro(self):
        if self.guardar():
            self.cambiar_tipo()
            self.concepto.clear()
            self.importe.clear()
            self.fijo.setChecked(False)
            self.concepto.setFocus()
            self.parent().refrescar()


class DialogoFijos(QDialog):
    """Elige qué apuntes del mes anterior se repiten en el mes abierto."""
    def __init__(self, padre, libro, anio, mes):
        super().__init__(padre)
        self.libro, self.anio, self.mes = libro, anio, mes
        a0, m0 = (anio, mes - 1) if mes > 1 else (anio - 1, 12)
        self.filas = [f for t in (GASTO, INGRESO) for f in libro.apuntes(a0, m0, t)]
        ya = {(f["tipo"], f["concepto"].casefold()) for t in (GASTO, INGRESO) for f in libro.apuntes(anio, mes, t)}
        self.setWindowTitle("Traer apuntes fijos")
        self.resize(760, 560)
        v = QVBoxLayout(self)
        v.addWidget(texto(f"De {MESES[m0 - 1]} {a0} a {MESES[mes - 1]} {anio}", 1.2, True))
        ayuda = texto("Marca los que se repiten: quedarán recordados como fijos. Desmarca el importe si "
                      "cambia cada mes (la luz, por ejemplo) y se añadirá como pendiente.")
        ayuda.setWordWrap(True)
        v.addWidget(ayuda)
        self.t = Tabla(["Concepto", "Categoría", "Mismo importe"])
        self.t.setRowCount(len(self.filas))
        for i, f in enumerate(self.filas):
            repetido = (f["tipo"], f["concepto"].casefold()) in ya
            c = self.t.celda(i, 0, f["concepto"] + (" (ya está este mes)" if repetido else ""))
            c.setFlags(c.flags() | Qt.ItemIsUserCheckable)
            c.setCheckState(Qt.Checked if f["fijo"] and not repetido else Qt.Unchecked)
            self.t.celda(i, 1, f["nombre_categoria"] or "(sin categoría)")
            c = self.t.celda(i, 2, eur(f["importe"]))
            if f["importe"] is not None:
                c.setFlags(c.flags() | Qt.ItemIsUserCheckable)
                c.setCheckState(Qt.Checked)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t.setColumnWidth(1, 230)
        self.t.setColumnWidth(2, 140)
        v.addWidget(self.t)
        v.addWidget(botones(self, "Añadir marcados"))

    def accept(self):
        nuevos, recordar = [], []
        for i, f in enumerate(self.filas):
            if self.t.item(i, 0).checkState() != Qt.Checked:
                continue
            mismo = self.t.item(i, 2).checkState() == Qt.Checked
            nuevos.append({**dict(f), "id": None, "anio": self.anio, "mes": self.mes, "fecha": None,
                           "importe": f["importe"] if mismo else None, "fijo": 1})
            recordar.append({**dict(f), "fijo": 1})
        if nuevos:
            self.libro.guardar(*recordar, *nuevos)
        super().accept()
