"""Detección de monitores (Windows).

Se puede usar de dos formas:
  - como plugin de Hanna (copiándolo a plugins\\): responde a "¿cuántos monitores tengo?"
    y "captura del monitor 2";
  - como módulo suelto en cualquier otro proyecto: listar_monitores(), describir(),
    capturar(indice) y guardar_captura(indice).
"""
import ctypes
import re
import time
from ctypes import wintypes
from pathlib import Path


# ---------- Detección ----------

def _dpi_real():
    """Pide píxeles reales (sin escalado de Windows) para que las medidas sean las físicas."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass  # el programa ya lo había configurado


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _INFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", _RECT), ("rcWork", _RECT),
                ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]


def listar_monitores():
    """Lista de monitores, de izquierda a derecha. Cada uno es un diccionario con:
    indice (desde 1), x, y, ancho, alto, principal (True/False) y nombre."""
    _dpi_real()
    user32 = ctypes.windll.user32
    encontrados = []
    callback_t = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.POINTER(_RECT), ctypes.c_void_p)
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_INFO)]
    user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT),
                                           callback_t, ctypes.c_void_p]

    def callback(hmon, hdc, rect, lparam):
        info = _INFO()
        info.cbSize = ctypes.sizeof(_INFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            encontrados.append({
                "x": r.left, "y": r.top,
                "ancho": r.right - r.left, "alto": r.bottom - r.top,
                "principal": bool(info.dwFlags & 1),  # MONITORINFOF_PRIMARY
                "nombre": info.szDevice,
            })
        return 1

    user32.EnumDisplayMonitors(None, None, callback_t(callback), 0)
    encontrados.sort(key=lambda m: (m["x"], m["y"]))
    for i, m in enumerate(encontrados, 1):
        m["indice"] = i
    return encontrados


def _posicion(m, principal):
    """Dónde está el monitor m respecto al principal."""
    if m is principal:
        return "es el principal"
    if m["x"] >= principal["x"] + principal["ancho"] - 1:
        return "está a la derecha del principal"
    if m["x"] + m["ancho"] <= principal["x"] + 1:
        return "está a la izquierda del principal"
    if m["y"] >= principal["y"] + principal["alto"] - 1:
        return "está debajo del principal"
    if m["y"] + m["alto"] <= principal["y"] + 1:
        return "está encima del principal"
    return "está junto al principal"


def describir(monitores=None):
    """Frase para decir en voz alta."""
    ms = monitores if monitores is not None else listar_monitores()
    if not ms:
        return "No he podido detectar los monitores."
    if len(ms) == 1:
        return f"Tienes un monitor de {ms[0]['ancho']} por {ms[0]['alto']}."
    principal = next((m for m in ms if m["principal"]), ms[0])
    partes = [f"El {m['indice']}, de {m['ancho']} por {m['alto']}, {_posicion(m, principal)}"
              for m in ms]
    return f"Tienes {len(ms)} monitores. " + ". ".join(partes) + "."


# ---------- Captura ----------

def _region(ms, indice=None):
    """(izquierda, arriba, ancho, alto) de un monitor, o de todos juntos si indice es None."""
    if indice is None:
        izq = min(m["x"] for m in ms)
        arr = min(m["y"] for m in ms)
        der = max(m["x"] + m["ancho"] for m in ms)
        aba = max(m["y"] + m["alto"] for m in ms)
        return izq, arr, der - izq, aba - arr
    m = ms[indice - 1]
    return m["x"], m["y"], m["ancho"], m["alto"]


def capturar(indice=None):
    """Imagen (PIL) del monitor 'indice' (desde 1), o de todos juntos si es None."""
    ms = listar_monitores()
    if not ms:
        raise RuntimeError("No hay monitores detectados")
    if indice is not None and not 1 <= indice <= len(ms):
        raise IndexError(f"Solo hay {len(ms)} monitores")
    izq, arr, ancho, alto = _region(ms, indice)
    try:
        import mss
        from PIL import Image
        with mss.mss() as sct:
            crudo = sct.grab({"left": izq, "top": arr, "width": ancho, "height": alto})
            return Image.frombytes("RGB", crudo.size, crudo.bgra, "raw", "BGRX")
    except ImportError:
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=(izq, arr, izq + ancho, arr + alto), all_screens=True)


def _carpeta_imagenes():
    for base in (Path.home(), Path.home() / "OneDrive"):
        p = base / "Pictures"
        if p.is_dir():
            return p
    return Path.home()


def guardar_captura(indice=None):
    """Guarda la captura en Imágenes\\Jarvis y devuelve la ruta del archivo."""
    imagen = capturar(indice)
    carpeta = _carpeta_imagenes() / "Jarvis"
    carpeta.mkdir(exist_ok=True)
    sufijo = "todos" if indice is None else f"monitor{indice}"
    ruta = carpeta / f"captura_{time.strftime('%Y%m%d_%H%M%S')}_{sufijo}.png"
    imagen.save(str(ruta))
    return ruta


# ---------- Plugin de Hanna ----------

NUMEROS = {"uno": 1, "primer": 1, "primero": 1, "dos": 2, "segundo": 2, "tres": 3,
           "tercer": 3, "tercero": 3, "cuatro": 4, "cuarto": 4}


def _pedido(n, ms):
    """Qué monitor pide la frase: ('todos', None), ('uno', 2), ('principal', 1) o None."""
    if re.search(r"\b(?:todos|todas|completo|completa)\b", n):
        return ("todos", None)
    if re.search(r"\bprincipal\b", n):
        principal = next((m for m in ms if m["principal"]), ms[0])
        return ("uno", principal["indice"])
    m = re.search(r"\b(\d)\b", n)
    if m:
        return ("uno", int(m.group(1)))
    for palabra, valor in NUMEROS.items():
        if re.search(rf"\b{palabra}\b", n):
            return ("uno", valor)
    return None


def monitores_cmd(orden):
    from core.assistant import normalizar  # solo existe en Hanna
    n = normalizar(orden)
    tiene_monitor = re.search(r"\b(?:monitor|monitores)\b", n)
    tiene_pantalla = re.search(r"\b(?:pantalla|pantallas)\b", n)
    if not tiene_monitor and not tiene_pantalla:
        return None
    quiere_captura = re.search(r"\b(?:captura|pantallazo|capturar|captures)\b", n)

    if quiere_captura:
        ms = listar_monitores()
        if not ms:
            return "No he podido detectar los monitores."
        pedido = _pedido(n, ms)
        # "captura de pantalla" a secas la gestiona otro plugin
        if pedido is None and not tiene_monitor:
            return None
        if pedido is None:
            return "Dime qué monitor: por ejemplo, captura del monitor dos, o de todos los monitores."
        indice = pedido[1]
        if indice is not None and not 1 <= indice <= len(ms):
            return f"Solo tengo detectados {len(ms)} monitores."
        try:
            ruta = guardar_captura(indice)
        except Exception as e:
            print("  [monitores] error al capturar:", e)
            return "No he podido hacer la captura."
        donde = "de todos los monitores" if indice is None else f"del monitor {indice}"
        return f"Captura {donde} guardada en Imágenes, en la carpeta Jarvis."

    if tiene_monitor or re.search(r"\bpantallas\b", n):
        if re.search(r"\b(?:cuantos|cuantas|que|lista|detecta|dime|tengo|conectados|hay|detectados)\b", n):
            return describir()
    return None


def register(asistente):
    asistente.registrar(["monitor", "monitores", "pantalla", "pantallas"], monitores_cmd)
