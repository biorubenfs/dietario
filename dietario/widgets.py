"""Piezas visuales: etiquetas, cifras, tablas y gráficos."""
from PyQt5.QtCore import QLocale, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen,
                         QPolygonF)
from PyQt5.QtWidgets import (QAbstractItemView, QFrame, QLabel, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from .datos import MESES, meses_con_datos

VERDE, ROJO, AMBAR, AZUL = (QColor(c) for c in ("#1f9e89", "#e0605e", "#f67400", "#3daee9"))
ES = QLocale(QLocale.Spanish, QLocale.Spain)


def eur(c, dec=2):
    return "pendiente" if c is None else ES.toString(c / 100, "f", dec) + " €"


def porcentaje(parte, total):
    return ES.toString(parte * 100 / total, "f", 1) + " %" if total else ""


def icono(nombre):
    return QIcon.fromTheme(nombre)


def es_oscuro(paleta):
    return paleta.color(QPalette.Base).lightness() < 128


def legible(color, paleta):
    """El mismo color, ajustado para leerse como texto sobre el tema activo."""
    return color.lighter(125) if es_oscuro(paleta) else color.darker(135)


def tinta(w, color):
    p = w.palette()
    for rol in (QPalette.WindowText, QPalette.Text):
        p.setColor(rol, color)
    w.setPalette(p)


def texto(t, escala=1.0, negrita=False, tenue=False):
    e = QLabel(t)
    e.setTextFormat(Qt.PlainText)
    f = e.font()
    f.setPointSizeF(f.pointSizeF() * escala)
    f.setBold(negrita)
    e.setFont(f)
    if tenue:
        tinta(e, QColor("#a1a9b1" if es_oscuro(e.palette()) else "#5c656d"))
    return e


class Panel(QFrame):
    """Superficie con el color de las vistas del tema activo."""
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.StyledPanel)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(QPalette.Base)


class Cifra(Panel):
    def __init__(self, titulo):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(2)
        self.valor, self.nota = texto("", 1.75, True), texto("", .92, tenue=True)
        for w in (texto(titulo), self.valor, self.nota):
            v.addWidget(w)

    def poner(self, c, nota, signo=False):
        self.valor.setText(("+" if signo and c > 0 else "") + eur(c))
        if signo:
            tinta(self.valor, legible(VERDE if c >= 0 else ROJO, self.palette()))
        self.nota.setText(nota)


class Barras(QWidget):
    """Gastos por categoría, de mayor a menor."""
    ALTO = 38

    def __init__(self):
        super().__init__()
        self.filas = []

    def poner(self, totales):
        self.filas = sorted(((v, c) for c, v in totales if v), reverse=True)
        self.setMinimumHeight(self.ALTO * max(1, len(self.filas)) + 4)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color, ancho = self.palette().color(QPalette.WindowText), self.width()
        p.setPen(color)
        if not self.filas:
            p.drawText(QRectF(0, 0, ancho, 30), Qt.AlignVCenter, "Todavía no hay gastos este mes.")
            return
        total = sum(v for v, _ in self.filas)
        pista = QColor(color)
        pista.setAlpha(22)
        for i, (v, c) in enumerate(self.filas):
            y = i * self.ALTO
            cifra = f"{eur(v)}   {v * 100 / total:.0f} %"
            w = p.fontMetrics().horizontalAdvance(cifra) + 4
            p.setPen(color)
            p.drawText(QRectF(0, y, ancho - w - 8, 22), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(c, Qt.ElideRight, int(ancho - w - 8)))
            p.drawText(QRectF(ancho - w, y, w, 22), Qt.AlignVCenter | Qt.AlignRight, cifra)
            p.setPen(Qt.NoPen)
            p.setBrush(pista)
            p.drawRoundedRect(QRectF(0, y + 24, ancho, 6), 3, 3)
            p.setBrush(AZUL)
            p.drawRoundedRect(QRectF(0, y + 24, max(6, ancho * max(v, 0) / self.filas[0][0]), 6), 3, 3)


def escala(maximo):
    """(tope, paso) en céntimos, con 3 a 6 divisiones redondas."""
    paso = 1000
    while True:
        for k in (1, 2, 5):
            if maximo <= paso * k * 5:
                return max(1, -(-maximo // (paso * k))) * paso * k, paso * k
        paso *= 10


class Grafico(QWidget):
    """Ingresos y gastos por mes, en barras o en líneas."""
    MODOS = ("barras", "lineas")

    def __init__(self):
        super().__init__()
        self.setMinimumSize(380, 240)
        self.setMouseTracking(True)
        self.ing = self.gas = [0] * 12
        self.modo = "barras"

    def poner(self, ing, gas):
        self.ing, self.gas = ing, gas
        self.update()

    def poner_modo(self, modo):
        self.modo = modo if modo in self.MODOS else "barras"
        self.update()

    def mouseMoveEvent(self, e):
        i = int((e.x() - 60) // max(1, (self.width() - 68) / 12))
        self.setToolTip(f"{MESES[i]}\nIngresos: {eur(self.ing[i])}\nGastos: {eur(self.gas[i])}\n"
                        f"Saldo: {eur(self.ing[i] - self.gas[i])}" if 0 <= i < 12 else "")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = self.palette().color(QPalette.WindowText)
        x0, y0, ancho, alto = 60, 34, self.width() - 68, self.height() - 60
        tope, div = escala(max(self.ing + self.gas))
        x = x0
        for nombre, col in (("Ingresos", VERDE), ("Gastos", ROJO)):
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(x, 7, 11, 11), 2, 2)
            p.setPen(color)
            p.drawText(QPointF(x + 17, 17), nombre)
            x += 17 + p.fontMetrics().horizontalAdvance(nombre) + 22
        for g in range(0, tope + 1, div):
            y = y0 + alto - alto * g / tope
            linea = QColor(color)
            linea.setAlpha(90 if g == 0 else 30)
            p.setPen(linea)
            p.drawLine(QPointF(x0, y), QPointF(x0 + ancho, y))
            p.setPen(color)
            p.drawText(QRectF(0, y - 10, x0 - 8, 20), Qt.AlignRight | Qt.AlignVCenter, ES.toString(g // 100))
        paso = ancho / 12
        if self.modo == "lineas":
            self._lineas(p, x0, y0, alto, paso, tope)
        b = min(15, paso * .36)
        for i in range(12):
            cx = x0 + paso * (i + .5)
            barras = () if self.modo == "lineas" else (
                (self.ing[i], cx - b - 1, VERDE), (self.gas[i], cx + 1, ROJO))
            for v, x, col in barras:
                h = alto * v / tope
                if h > 0:
                    r = min(3, h / 2)
                    c = QPainterPath()
                    c.setFillRule(Qt.WindingFill)
                    c.addRoundedRect(QRectF(x, y0 + alto - h, b, h), r, r)
                    c.addRect(QRectF(x, y0 + alto - h / 2, b, h / 2))
                    p.fillPath(c.simplified(), col)
            p.setPen(color)
            p.drawText(QRectF(cx - paso / 2, y0 + alto + 5, paso, 18), Qt.AlignCenter, MESES[i][:3])

    def _lineas(self, p, x0, y0, alto, paso, tope):
        # La línea va del primer al último mes con datos: los meses vacíos del principio
        # y del final no se dibujan; los intermedios sí, a cero.
        con_datos = meses_con_datos(self.ing, self.gas)
        meses = range(con_datos[0], con_datos[-1] + 1) if con_datos else ()
        for serie, col in ((self.ing, VERDE), (self.gas, ROJO)):
            puntos = [QPointF(x0 + paso * (i + .5), y0 + alto - alto * serie[i] / tope) for i in meses]
            p.setPen(QPen(col, 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            if len(puntos) > 1:
                p.drawPolyline(QPolygonF(puntos))
            p.setPen(QPen(self.palette().color(QPalette.Base), 1.5))
            p.setBrush(col)
            for q in puntos:
                p.drawEllipse(q, 4, 4)


class Tabla(QTableWidget):
    """Tabla de solo lectura. Cada fila puede llevar un identificador en su primera celda."""
    abrir = pyqtSignal(int)
    borrar = pyqtSignal(list)

    def __init__(self, columnas, derecha=(), alto=28):
        super().__init__(0, len(columnas))
        self.derecha = set(derecha)
        self.setHorizontalHeaderLabels(columnas)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.horizontalHeader().setHighlightSections(False)
        for c in self.derecha:
            self.horizontalHeaderItem(c).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.verticalHeader().hide()
        self.verticalHeader().setMinimumSectionSize(20)
        self.verticalHeader().setDefaultSectionSize(alto)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.doubleClicked.connect(lambda i: self._abrir(i.row()))

    def celda(self, f, c, t, color=None, negrita=False, id_=None):
        it = QTableWidgetItem(t)
        it.setTextAlignment((Qt.AlignRight if c in self.derecha else Qt.AlignLeft) | Qt.AlignVCenter)
        if color:
            it.setForeground(legible(color, self.palette()))
        if negrita:
            fuente = QFont(self.font())
            fuente.setBold(True)
            it.setFont(fuente)
        if id_ is not None:
            it.setData(Qt.UserRole, id_)
        self.setItem(f, c, it)
        return it

    def elegidos(self):
        return [self.item(i.row(), 0).data(Qt.UserRole) for i in self.selectionModel().selectedRows()]

    def _abrir(self, fila):
        id_ = self.item(fila, 0).data(Qt.UserRole) if fila >= 0 else None
        if id_ is not None:
            self.abrir.emit(id_)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._abrir(self.currentRow())
        elif e.key() == Qt.Key_Delete and self.elegidos():
            self.borrar.emit(self.elegidos())
        else:
            super().keyPressEvent(e)
