"""Parche 6: cambio de idioma completo en vivo (titulos, barra de estado, pie).

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas_6.py

- Reescribe localization/i18n_helper.py (traduce titulos de paneles, barra de
  estado y pie de pagina, y vuelve a dibujar los widgets).
- Agrega a gui/window.py un repaso automatico cada 1.5 segundos para que los
  textos que la app vuelve a escribir en ingles queden en el idioma elegido.
Hace copia de seguridad (window.py.before_i18n_patch6) y restaura si hay error.
"""
import py_compile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent

HELPER = '''"""Traduccion simple para ventanas y cambio de idioma en vivo."""
import json
import re
import time
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QLabel, QLineEdit, QPushButton, QWidget

_DIR = Path(__file__).resolve().parent / "languages"
_LANGS = ("es", "pt_BR", "en")
_cache = {}
_lang_cache = [0.0, "es"]
_index_cache = {}

# Palabras de estado que la app usa en su logica interna: nunca se tocan
# cuando estan guardadas en atributos.
_STATE_WORDS = {"LISTENING", "SPEAKING", "THINKING", "PROCESSING", "MUTED"}
_ATTR_HINTS = ("title", "tag", "label", "text", "caption", "header", "sub")
_SEP = re.compile(r"(\\s+\\u00b7\\s+)")
_KEYPREFIX = re.compile(r"^((?:F\\d{1,2}|ESC)\\s+)(.*)$")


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


def _index():
    if "idx" not in _index_cache:
        items = []
        for key in _load("en"):
            for lang in _LANGS:
                v = _load(lang).get(key)
                if isinstance(v, str) and len(v) >= 3:
                    items.append((v, key))
        items.sort(key=lambda kv: -len(kv[0]))
        _index_cache["idx"] = items
    return _index_cache["idx"]


def _find(body):
    for v, key in _index():
        if body == v or body.startswith(v + ": ") or body.startswith(v + "  ["):
            return key, v
    return None


def _translate_one(raw):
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
        sub = _translate_one(rest[2:])
        rest = ": " + (sub if sub is not None else rest[2:])
    return prefix + tr(key) + rest


def _translate_part(part):
    m = _KEYPREFIX.match(part)
    pre, body = (m.group(1), m.group(2)) if m else ("", part)
    t = _translate_one(body)
    return None if t is None else pre + t


def _translate(text):
    raw = text.replace("&&", "&")
    one = _translate_one(raw)
    if one is not None:
        return one
    if "\\u00b7" in raw:
        out, changed = [], False
        for p in _SEP.split(raw):
            if _SEP.fullmatch(p):
                out.append(p)
                continue
            t = _translate_part(p)
            if t is not None:
                changed = True
                out.append(t)
            else:
                out.append(p)
        if changed:
            return "".join(out)
    return None


def _retranslate_attrs(w):
    for name, val in list(vars(w).items()):
        if not isinstance(val, str) or val in _STATE_WORDS:
            continue
        if not (3 <= len(val) <= 80):
            continue
        low = name.lower()
        if not any(h in low for h in _ATTR_HINTS):
            continue
        new = _translate(val)
        if new is not None and new != val:
            try:
                setattr(w, name, new)
            except Exception:
                pass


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
    for w in root.findChildren(QWidget):
        try:
            _retranslate_attrs(w)
            w.update()
        except Exception:
            pass
'''

OLD_LINE = "            retranslate_widget_tree(self)"


def main():
    helper = ROOT / "localization" / "i18n_helper.py"
    if not helper.parent.exists():
        print("No encuentro la carpeta localization. Ejecuta esto desde la carpeta del proyecto.")
        return
    helper.write_text(HELPER, encoding="utf-8")
    print("[OK] localization/i18n_helper.py actualizado")

    path = ROOT / "gui" / "window.py"
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"

    if "_i18n_timer" in text:
        print("[=] gui/window.py ya tenia el repaso automatico")
        return
    if text.count(OLD_LINE) != 1:
        print(f"[!] Esperaba 1 vez la linea de _retranslate_ui y encontre {text.count(OLD_LINE)}. No cambie nada.")
        return

    new_lines = nl.join([
        OLD_LINE,
        '            if getattr(self, "_i18n_timer", None) is None:',
        "                from PyQt6.QtCore import QTimer",
        "                self._i18n_timer = QTimer(self)",
        "                self._i18n_timer.timeout.connect(self._retranslate_ui)",
        "                self._i18n_timer.start(1500)",
    ])
    text = text.replace(OLD_LINE, new_lines, 1)

    backup = path.with_name(path.name + ".before_i18n_patch6")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))
    check = ROOT / "_check.pyc"
    try:
        py_compile.compile(str(path), doraise=True, cfile=str(check))
    except py_compile.PyCompileError as err:
        path.write_bytes(raw)
        print(f"[X] window.py quedo con error y lo restaure: {err}")
        return
    finally:
        if check.exists():
            check.unlink()
    print("[OK] gui/window.py: repaso automatico agregado")
    print("\nListo. Abre la app y cambia de idioma.")


if __name__ == "__main__":
    main()
