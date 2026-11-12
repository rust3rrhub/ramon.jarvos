"""Parche 2: selector de idioma legible + cambio de idioma en vivo.

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas_2.py

Hace copia de seguridad (nombre + .before_i18n_patch2) y restaura solo
si el archivo queda con error de sintaxis.
"""
import py_compile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent

HELPER = '''"""Traduccion simple para ventanas y cambio de idioma en vivo."""
import json
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QLabel, QLineEdit, QPushButton

_DIR = Path(__file__).resolve().parent / "languages"
_LANGS = ("es", "pt_BR", "en")
_cache = {}


def _load(lang):
    if lang not in _cache:
        try:
            with (_DIR / f"{lang}.json").open("r", encoding="utf-8") as f:
                _cache[lang] = json.load(f)
        except (OSError, ValueError):
            _cache[lang] = {}
    return _cache[lang]


def _current_lang():
    return QSettings("MARK-LVII", "MARK-LVII").value(
        "interface_language", "es", type=str
    )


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

COMBO_QSS = (
    "QComboBox{background:#0a1a2a;color:#9fe3ff;border:1px solid #1d5a80;padding:2px 8px;}"
    "QComboBox QAbstractItemView{background:#0a1a2a;color:#9fe3ff;"
    "selection-background-color:#12486b;selection-color:#ffffff;"
    "border:1px solid #1d5a80;outline:0;}"
    "QComboBox::drop-down{border:none;width:22px;}"
)
LABEL_QSS = "color:#4fb3ff;background:transparent;"

SIMPLE = [
    (
        "lay.addWidget(self._language_label)",
        f'self._language_label.setStyleSheet("{LABEL_QSS}"); lay.addWidget(self._language_label)',
    ),
    (
        "lay.addWidget(self._language_combo)",
        f'self._language_combo.setStyleSheet("{COMBO_QSS}"); lay.addWidget(self._language_combo)',
    ),
    (
        'self._quick_drawer.set_title(self.i18n.tr("setup"))',
        'self._quick_drawer.set_title(self.i18n.tr("setup")); self._retranslate_ui()',
    ),
]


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

    if "_retranslate_ui" in text:
        print("[=] gui/window.py ya tenia este parche")
        return

    for old, new in SIMPLE:
        n = text.count(old)
        if n:
            text = text.replace(old, new)
            print(f"    cambiado x{n}: {ascii(old)[:60]}")
        else:
            print(f"    (no encontrado) {ascii(old)[:60]}")

    marker = "    def _on_language_changed(self, language: str):"
    if marker in text:
        method = nl.join([
            "    def _retranslate_ui(self):",
            "        try:",
            "            from localization.i18n_helper import retranslate_widget_tree",
            "            retranslate_widget_tree(self)",
            "        except Exception:",
            "            pass",
            "",
            marker,
        ])
        text = text.replace(marker, method, 1)
        print("    metodo _retranslate_ui agregado")
    else:
        print("    (no encontrado) _on_language_changed")
        return

    backup = path.with_name(path.name + ".before_i18n_patch2")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))
    try:
        py_compile.compile(str(path), doraise=True, cfile=str(ROOT / "_check.pyc"))
    except py_compile.PyCompileError as err:
        path.write_bytes(raw)
        print(f"[X] gui/window.py quedo con error y lo restaure. Detalle: {err}")
        return
    finally:
        check = ROOT / "_check.pyc"
        if check.exists():
            check.unlink()
    print("[OK] gui/window.py actualizado")
    print("\nListo. Abre la app y prueba el selector de idioma.")


if __name__ == "__main__":
    main()
