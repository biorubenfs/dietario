# Dietario

Aplicación de escritorio para controlar los gastos de casa: apunta ingresos y gastos
mes a mes y por categoría, y consulta el resumen del año. Está hecha con Python y PyQt5,
y guarda los datos en un único archivo SQLite en tu equipo.

![Vista de un mes](docs/capturas/mes.png)

![Resumen anual](docs/capturas/resumen-anual.png)

*Las capturas usan datos inventados.*

## Qué hace

- **Vista mensual**: gastos e ingresos del mes, con el saldo del mes, el saldo acumulado
  desde enero y el reparto de los gastos por categoría.
- **Resumen anual**: tabla y gráfico de ingresos y gastos por mes, porcentaje de ahorro
  y un mapa de calor de los gastos por categoría y mes.
- **Apuntes fijos**: marca los que se repiten cada mes (nómina, hipoteca, suscripciones…)
  y tráelos del mes anterior con un clic.
- **Importes pendientes**: deja un apunte sin importe hasta conocerlo; aparece como
  *pendiente*.
- **Categorías** de gasto e ingreso propias, comunes a todos los años: añadir, renombrar,
  ordenar y eliminar.
- **Búsqueda** de apuntes en todos los años.
- **Deshacer y rehacer** (Ctrl+Z / Ctrl+Shift+Z) para cualquier cambio.
- **Hojas de Calc (.ods)**: exporta un año y vuelve a importarlo, también después de
  editarlo en LibreOffice Calc.
- **Copias de seguridad** del archivo de datos, y restauración desde ellas.

## Instalación (Debian, Ubuntu y derivadas)

### Descargar el paquete

**[⬇ Descargar la última versión (.deb)](https://github.com/biorubenfs/dietario/releases/latest/download/dietario_all.deb)**

Las versiones anteriores están en la página de
[Releases](https://github.com/biorubenfs/dietario/releases).

Instálalo con doble clic sobre el archivo, o desde una terminal en la carpeta de descarga:

```sh
sudo apt install ./dietario_all.deb
```

Para actualizar, descarga e instala de nuevo la última versión.

### Generar el paquete desde el código

Genera el paquete (pasa antes las pruebas; no necesita `sudo`):

```sh
./empaquetar.sh
```

e instálalo:

```sh
sudo apt install ./dist/dietario_*_all.deb
```

La aplicación aparece en el menú como **Dietario** y también se abre con el comando
`dietario`. Para actualizar, genera e instala de nuevo el paquete.

Dependencias (las instala `apt`): Python 3.11 o posterior, `python3-pyqt5`, `libqt5svg5`,
`breeze-icon-theme` y `qttranslations5-l10n`.

## Usarla sin instalar

```sh
python3 main.py
python3 main.py --datos /ruta/a/otro.db   # usar otro archivo de datos
```

## Dónde están los datos

Por defecto en `~/.local/share/dietario/dietario.db`. La ruta exacta aparece en
*Ayuda → Acerca de Dietario*. Los importes se guardan en céntimos enteros, así que no
hay errores de redondeo.

## Formato de las hojas .ods

Las hojas exportadas tienen dos pestañas:

- **Apuntes**: una fila por apunte con las columnas `Año`, `Mes`, `Tipo`, `Fecha`,
  `Concepto`, `Categoría`, `Importe` y `Fijo` (en cualquier orden).
- **Categorías** (opcional): `Tipo` y `Categoría`, en el orden de la aplicación.

Al importar una hoja con apuntes de un año que ya existe, se sustituyen todos los
apuntes de ese año (la aplicación lo pregunta antes, y se puede deshacer).

## Desarrollo

```sh
python3 -B -m unittest discover -s tests   # pruebas
python3 -B docs/capturas.py                # regenerar las capturas con datos ficticios
```

Estructura:

| Archivo | Contenido |
|---|---|
| `main.py` | Punto de entrada |
| `dietario/datos.py` | Base de datos SQLite, categorías, apuntes y deshacer |
| `dietario/ods.py` | Lectura y escritura de hojas .ods |
| `dietario/ui.py` | Ventana principal y vistas |
| `dietario/dialogos.py` | Ventanas para editar apuntes y traer fijos |
| `dietario/widgets.py` | Gráficos, tablas y otros componentes |
| `deb/` | Archivo `.desktop` e icono del paquete |
| `empaquetar.sh` | Pruebas y creación del paquete `.deb` |
| `.github/workflows/release.yml` | Publica la release con el `.deb` al subir una etiqueta `vX.Y.Z` |

## Publicar una versión

Las versiones se publican en
[Releases](https://github.com/biorubenfs/dietario/releases) de forma automática con
GitHub Actions (`.github/workflows/release.yml`). Los commits y pushes a `main` **no**
publican nada: puedes subir cambios con normalidad y publicar cuando quieras.

### Con un botón (recomendado)

1. Abre la pestaña [Actions](https://github.com/biorubenfs/dietario/actions) del
   repositorio y elige **Release** en la lista de la izquierda.
2. Pulsa **Run workflow**, deja la rama `main`, elige el tipo de cambio y confirma:
   - **parche** (`0.2.2` → `0.2.3`): correcciones;
   - **menor** (`0.2.2` → `0.3.0`): funciones nuevas;
   - **mayor** (`0.2.2` → `1.0.0`): cambios grandes.
3. En un par de minutos aparece la release.
4. En tu equipo, trae el commit de la versión antes de seguir trabajando:

   ```sh
   git pull
   ```

Si lo prefieres desde la terminal: `gh workflow run release.yml -f tipo=menor`.

### Con una etiqueta (a mano)

1. Cambia `VERSION` en `dietario/__init__.py` (por ejemplo, a `0.3.0`) y haz commit.
2. Crea la etiqueta con el mismo número, precedido de `v`, y súbela junto con `main`:

   ```sh
   git tag v0.3.0
   git push origin main v0.3.0
   ```

### Qué hace el workflow

1. Con el botón, calcula la versión nueva y cambia `VERSION`. Con una etiqueta, comprueba
   que coincide con `VERSION` (si no, por ejemplo etiqueta `v0.3.0` con
   `VERSION = "0.2.1"`, falla y no publica nada).
2. Ejecuta `empaquetar.sh`, que pasa las pruebas y genera el `.deb`. Si alguna prueba falla,
   no publica nada (y, con el botón, tampoco crea el commit ni la etiqueta).
3. Con el botón, hace el commit «Versión X.Y.Z», crea la etiqueta `vX.Y.Z` y los sube a
   `main`.
4. Crea la release con notas generadas a partir de los commits y adjunta dos archivos
   idénticos:
   - `dietario_X.Y.Z_all.deb`, con la versión en el nombre;
   - `dietario_all.deb`, con nombre fijo, para que el enlace
     <https://github.com/biorubenfs/dietario/releases/latest/download/dietario_all.deb>
     descargue siempre la última versión.

### Si algo falla

El progreso y los errores se ven en la pestaña Actions. Si falló antes de publicar
(pruebas, etiqueta repetida…), corrige el problema, haz commit y push, y vuelve a pulsar el
botón.

Si la etiqueta llegó a subirse pero la release no se creó, **no** vuelvas a pulsar el botón
(subiría otra vez el número). Vuelve a subir la misma etiqueta, y el workflow publicará esa
versión:

```sh
git pull                               # trae el commit y la etiqueta de la versión
git push origin :refs/tags/v0.3.0      # borra la etiqueta en GitHub
git push origin v0.3.0                 # y la vuelve a subir
```

Si la release llegó a crearse y quieres rehacerla, bórrala desde la página de Releases o con
`gh release delete v0.3.0`.

## Créditos

Icono de la aplicación: [Budget icons created by Ida Desi Mariana - Flaticon](https://www.flaticon.com/free-icons/budget "budget icons").
