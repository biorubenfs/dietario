#!/bin/sh
# Pasa las pruebas y crea dist/dietario_VERSION_all.deb. No necesita sudo.
set -eu
cd "$(dirname "$0")"
python3 -B -m unittest discover -s tests
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' dietario/__init__.py)
RAIZ=$(mktemp -d)
trap 'rm -rf "$RAIZ"' EXIT
chmod 755 "$RAIZ"
umask 022
install -Dm644 -t "$RAIZ/usr/share/dietario/dietario" dietario/*.py
install -Dm755 main.py "$RAIZ/usr/share/dietario/main.py"
install -Dm644 deb/dietario.desktop "$RAIZ/usr/share/applications/dietario.desktop"
install -Dm644 deb/dietario.png "$RAIZ/usr/share/icons/hicolor/64x64/apps/dietario.png"
mkdir -p "$RAIZ/usr/bin" "$RAIZ/DEBIAN"
ln -s ../share/dietario/main.py "$RAIZ/usr/bin/dietario"
cat > "$RAIZ/DEBIAN/control" <<FIN
Package: dietario
Version: $VERSION
Architecture: all
Maintainer: Dietario <dietario@localhost>
Section: utils
Priority: optional
Installed-Size: $(du -sk "$RAIZ/usr" | cut -f1)
Depends: python3 (>= 3.11), python3-pyqt5, libqt5svg5, breeze-icon-theme, qttranslations5-l10n
Description: Control de gastos domésticos
 Apunta ingresos y gastos por mes y categoría, con resumen anual.
 Exporta e importa los apuntes como hojas de Calc (.ods).
FIN
mkdir -p dist
dpkg-deb --root-owner-group --build "$RAIZ" "dist/dietario_${VERSION}_all.deb"
