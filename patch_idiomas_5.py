"""Parche 5: titulos de paneles, estado del HUD, barra de estado y pie de pagina.

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas_5.py

Hace copia de seguridad de cada archivo (nombre + .before_i18n_patch5) y
restaura solo si un archivo queda con error de sintaxis.
"""
import json
import py_compile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMPORT_LINE = "from localization.i18n_helper import tr as _tr_ui"
T = "_tr_ui"

HELPER = '''"""Traduccion simple para ventanas y cambio de idioma en vivo."""
import json
import time
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QLabel, QLineEdit, QPushButton

_DIR = Path(__file__).resolve().parent / "languages"
_LANGS = ("es", "pt_BR", "en")
_cache = {}
_lang_cache = [0.0, "es"]


def _load(lang):
    if lang not in _cache:
        try:
            with (_DIR / f"{lang}.json").open("r", encoding="utf-8") as f:
                _cache[lang] = json.load(f)
        except (OSError, ValueError):
            _cache[lang] = {}
    return _cache[lang]


def refresh_language():
    _lang_cache[0] = 0.0


def _current_lang():
    now = time.monotonic()
    if now - _lang_cache[0] > 0.5:
        _lang_cache[1] = QSettings("MARK-LVII", "MARK-LVII").value(
            "interface_language", "es", type=str
        )
        _lang_cache[0] = now
    return _lang_cache[1]


def tr(key):
    value = _load(_current_lang()).get(key)
    if not isinstance(value, str):
        value = _load("en").get(key, key)
    return value if isinstance(value, str) else key


def _find(body):
    best = None
    for key in _load("en"):
        for lang in _LANGS:
            v = _load(lang).get(key)
            if not isinstance(v, str) or len(v) < 3:
                continue
            if body == v or body.startswith(v + ": ") or body.startswith(v + "  ["):
                if best is None or len(v) > len(best[1]):
                    best = (key, v)
    return best


def _translate(text):
    raw = text.replace("&&", "&")
    i = 0
    while i < len(raw) and not raw[i].isalnum():
        i += 1
    prefix, body = raw[:i], raw[i:]
    if not body:
        return None
    hit = _find(body)
    if hit is None:
        return None
    key, v = hit
    rest = body[len(v):]
    if rest.startswith(": "):
        sub = _translate(rest[2:])
        rest = ": " + (sub if sub is not None else rest[2:])
    return prefix + tr(key) + rest


def retranslate_widget_tree(root):
    refresh_language()
    for cls in (QPushButton, QLabel):
        for w in root.findChildren(cls):
            try:
                t = w.text()
                if not t:
                    continue
                new = _translate(t)
                if new is None:
                    continue
                if cls is QPushButton:
                    new = new.replace("&", "&&")
                if new != t:
                    w.setText(new)
            except Exception:
                pass
    for w in root.findChildren(QLineEdit):
        try:
            t = w.placeholderText()
            if not t:
                continue
            new = _translate(t)
            if new is not None and new != t:
                w.setPlaceholderText(new)
        except Exception:
            pass
'''

NEW_KEYS = {
    "en": {
        "live": "LIVE", "speaking": "SPEAKING", "thinking": "THINKING",
        "processing": "PROCESSING", "briefing": "BRIEFING", "quiz": "QUIZ",
        "or_click": "OR CLICK",
    },
    "es": {
        "live": "EN VIVO", "speaking": "HABLANDO", "thinking": "PENSANDO",
        "processing": "PROCESANDO", "briefing": "RESUMEN", "quiz": "QUIZ",
        "or_click": "O HAZ CLIC",
    },
    "pt_BR": {
        "live": "AO VIVO", "speaking": "FALANDO", "thinking": "PENSANDO",
        "processing": "PROCESSANDO", "briefing": "RESUMO", "quiz": "QUIZ",
        "or_click": "OU CLIQUE",
    },
}

PATCHES = {
    "gui/window.py": [
        ('HoloPanel("SYSTEMS", "LIVE")', f'HoloPanel({T}("systems"), {T}("live"))'),
        ('HoloPanel("NETWORK", "--")', f'HoloPanel({T}("network"), "--")'),
        ('HoloPanel("STATUS", "")', f'HoloPanel({T}("status"), "")'),
        ('HoloPanel("TASKS", "")', f'HoloPanel({T}("tasks"), "")'),
        ('HoloPanel("COMMUNICATIONS", "LOG")',
         f'HoloPanel({T}("communications"), {T}("log"))'),
        ('HoloPanel("COMMAND", "INPUT")', f'HoloPanel({T}("command"), {T}("input"))'),
        ('HoloPanel("BRIEFING", "")', f'HoloPanel({T}("briefing"), "")'),
        ('HoloPanel("QUIZ", "")', f'HoloPanel({T}("quiz"), "")'),
        ('DataRow("ENGINE", "--", "PRI")', f'DataRow({T}("engine"), "--", "PRI")'),
        ("f\"ENGINE · {getattr(self, '_engine_label', 'GEMINI LIVE')}\"",
         f"f\"{{{T}('engine')}} · {{getattr(self, '_engine_label', 'GEMINI LIVE')}}\""),
        ('f"PROTOCOL · {APP_PROTOCOL}"',
         f"f\"{{{T}('protocol')}} · {{APP_PROTOCOL}}\""),
        ('"F4 MUTE   ·   F11 FULLSCREEN   ·   ESC INTERRUPT   ·   BY FATIHMAKES"',
         f'"F4 " + {T}("mute") + "   ·   F11 " + {T}("fullscreen") + "   ·   ESC " + {T}("interrupt") + "   ·   BY FATIHMAKES"'),
    ],
    "gui/hud.py": [
        ('txt, col = "MUTED", qcol(C.MUTED_C)', f'txt, col = {T}("muted"), qcol(C.MUTED_C)'),
        ('txt, col = "SPEAKING", qcol(C.ACC)', f'txt, col = {T}("speaking"), qcol(C.ACC)'),
        ('txt, col = "LISTENING", qcol(C.GREEN)', f'txt, col = {T}("listening"), qcol(C.GREEN)'),
    ],
    "gui/widgets.py": [
        ('"DROP A FILE OR FOLDER  ·  OR CLICK"',
         f'{T}("drop_file") + "  ·  " + {T}("or_click")'),
    ],
}


def add_import(text):
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    if IMPORT_LINE in lines:
        return text
    last_future = -1
    first_import = None
    for i, line in enumerate(lines):
        if line.startswith("from __future__"):
            last_future = i
        elif first_import is None and line.startswith(("import ", "from ")):
            first_import = i
    if first_import is None:
        return text
    lines.insert(max(first_import, last_future + 1), IMPORT_LINE)
    return nl.join(lines)


def patch_json():
    for lang, new in NEW_KEYS.items():
        path = ROOT / "localization" / "languages" / f"{lang}.json"
        if not path.exists():
            print(f"[!] No encontre {path.name}")
            continue
        backup = path.with_name(path.name + ".before_patch5")
        if not backup.exists():
            shutil.copy2(path, backup)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        data.update(new)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
        )
        print(f"[OK] {path.name}: {len(new)} textos nuevos")


def patch_file(rel, pairs):
    path = ROOT / rel
    if not path.exists():
        print(f"[!] No encontre {rel}")
        return
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    done = missing = 0
    for old, new in pairs:
        n = text.count(old)
        if n:
            text = text.replace(old, new)
            done += n
        else:
            missing += 1
            print(f"    (no encontrado) {ascii(old)[:70]}")
    if done == 0:
        print(f"[=] {rel}: nada que cambiar")
        return
    text = add_import(text)
    backup = path.with_name(path.name + ".before_i18n_patch5")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))
    check = ROOT / "_check.pyc"
    try:
        py_compile.compile(str(path), doraise=True, cfile=str(check))
    except py_compile.PyCompileError as err:
        path.write_bytes(raw)
        print(f"[X] {rel}: quedo con error y lo restaure. Detalle: {err}")
        return
    finally:
        if check.exists():
            check.unlink()
    print(f"[OK] {rel}: {done} textos conectados, {missing} sin encontrar")


def main():
    helper = ROOT / "localization" / "i18n_helper.py"
    if not helper.parent.exists():
        print("No encuentro la carpeta localization. Ejecuta esto desde la carpeta del proyecto.")
        return
    helper.write_text(HELPER, encoding="utf-8")
    print("[OK] localization/i18n_helper.py actualizado")
    patch_json()
    for rel, pairs in PATCHES.items():
        patch_file(rel, pairs)
    print("\nListo. Cierra la app, abrela de nuevo y revisa los titulos de los paneles.")


if __name__ == "__main__":
    main()
