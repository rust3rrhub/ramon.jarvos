"""Parche para Mark-LVII: la herramienta de visión deja de mirar siempre el primer monitor
y captura el monitor donde está el puntero del ratón.

Uso, desde la carpeta del proyecto con el entorno activo:
    python parche_monitor.py
Hace una copia de seguridad (screen_processor.py.antes_monitor) y comprueba que el archivo
sigue siendo Python válido; si no lo es, restaura la copia sola.
"""
import py_compile
import re
import shutil
import sys
from pathlib import Path

RUTA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("actions") / "screen_processor.py"

AYUDAS = '''def _posicion_raton():
    """(x, y) del puntero del ratón en Windows, o None si no se puede saber."""
    try:
        import ctypes
        from ctypes import wintypes
        punto = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(punto)):
            return punto.x, punto.y
    except Exception:
        pass
    return None


def _monitor_activo(monitors):
    """El monitor donde está el puntero del ratón; si no se sabe, el primero."""
    pantallas = monitors[1:] or monitors
    pos = _posicion_raton()
    if pos:
        x, y = pos
        for m in pantallas:
            if (m["left"] <= x < m["left"] + m["width"]
                    and m["top"] <= y < m["top"] + m["height"]):
                return m
    return pantallas[0]


'''

LINEA = re.compile(
    r"^([ \t]*)target\s*=\s*monitors\[1\]\s+if\s+len\(monitors\)\s*>\s*1\s+else\s+monitors\[0\]",
    re.MULTILINE)
DEF_CAPTURA = re.compile(r"^def _capture_screen\(", re.MULTILINE)


def main():
    if not RUTA.exists():
        print(f"No encuentro {RUTA}. Ejecuta este script desde la carpeta del proyecto.")
        return 1

    texto = RUTA.read_bytes().decode("utf-8")  # sin tocar saltos de línea ni caracteres
    if "_monitor_activo" in texto:
        print("El parche ya está aplicado. No cambio nada.")
        return 0

    nl = "\r\n" if "\r\n" in texto else "\n"
    if not LINEA.search(texto) or not DEF_CAPTURA.search(texto):
        print("No encuentro la línea que elige el monitor, así que no he cambiado nada.")
        print("Pásame las líneas 85 a 110 de actions/screen_processor.py.")
        return 1

    def reemplazo(m):
        sangria = m.group(1)
        return (f"{sangria}target   = _monitor_activo(monitors)" + nl +
                f"{sangria}print(f\"[Vision] Monitor: izquierda={{target['left']}} "
                f"arriba={{target['top']}} {{target['width']}}x{{target['height']}}\")")

    nuevo = LINEA.sub(reemplazo, texto, count=1)
    ayudas = AYUDAS.replace("\n", nl)
    nuevo = DEF_CAPTURA.sub(lambda m: ayudas + m.group(0), nuevo, count=1)

    copia = RUTA.with_name(RUTA.name + ".antes_monitor")
    shutil.copy2(RUTA, copia)
    RUTA.write_bytes(nuevo.encode("utf-8"))
    try:
        py_compile.compile(str(RUTA), doraise=True)
    except py_compile.PyCompileError as e:
        shutil.copy2(copia, RUTA)
        print("El resultado no era Python válido, he restaurado el archivo original.")
        print(e)
        return 1

    print("Parche aplicado. Copia de seguridad:", copia)
    return 0


if __name__ == "__main__":
    sys.exit(main())
