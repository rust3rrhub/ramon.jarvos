"""Parche 7: indicador de estado, codigos de paneles y noticias en tu idioma.

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas_7.py

Hace copia de seguridad de cada archivo (nombre + .before_i18n_patch7) y
restaura solo si un archivo queda con error de sintaxis.
"""
import json
import py_compile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMPORT_LINE = "from localization.i18n_helper import tr as _tr_ui"
STATE_IMPORT = "from localization.i18n_helper import tr_state as _tr_state"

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
_ATTR_HINTS = ("title", "tag", "label", "text", "caption", "header", "sub", "code")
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


def current_language():
    return _current_lang()


def tr(key):
    value = _load(_current_lang()).get(key)
    if not isinstance(value, str):
        value = _load("en").get(key, key)
    return value if isinstance(value, str) else key


def tr_state(state):
    """Texto para MOSTRAR de un estado (el estado interno no cambia)."""
    key = str(state).lower()
    if key in _load("en"):
        return tr(key)
    return state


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

NEW_KEYS = {
    "en": {"initialising": "INITIALISING", "news": "NEWS",
           "top_news": "top world news today"},
    "es": {"initialising": "INICIANDO", "news": "NOTICIAS",
           "top_news": "noticias del mundo hoy"},
    "pt_BR": {"initialising": "INICIANDO", "news": "NOTÍCIAS",
              "top_news": "notícias do mundo hoje"},
}

WEB_HELPERS = '''def _pick(es: str, pt: str, en: str) -> str:
    """Text in the interface language chosen in the app (English if unknown)."""
    try:
        from localization.i18n_helper import current_language
        lang = current_language()
    except Exception:
        return en
    return {"es": es, "pt_BR": pt}.get(lang, en)


def _news_region() -> str:
    try:
        from localization.i18n_helper import current_language
        return {"es": "xl-es", "pt_BR": "br-pt", "en": "us-en"}.get(
            current_language(), "wt-wt")
    except Exception:
        return "wt-wt"


'''

DEFAULT_NEWS = '_pick("noticias del mundo hoy", "notícias do mundo hoje", "world news today")'

PATCHES = {
    "gui/widgets.py": {
        "pairs": [
            ("elidedText(self._state, Qt.TextElideMode.ElideRight, int(W - 44))",
             "elidedText(_tr_state(self._state), Qt.TextElideMode.ElideRight, int(W - 44))"),
        ],
        "extra_import": STATE_IMPORT,
    },
    "actions/web_search.py": {
        "pairs": [
            ("def _ddg_news(query: str, max_results: int = 8) -> list[dict]:",
             WEB_HELPERS + "def _ddg_news(query: str, max_results: int = 8) -> list[dict]:"),
            ("for r in ddgs.news(query, max_results=max_results):",
             "for r in ddgs.news(query, region=_news_region(), max_results=max_results):"),
            ('lines = [f"Latest news: {query}\\n"]',
             'lines = [f"{_pick(\'Últimas noticias\', \'Últimas notícias\', \'Latest news\')}: {query}\\n"]'),
            ('gemini_query = f"latest news today: {query}" if query else "top world news today"',
             'gemini_query = (f"latest news today: {query}" if (query and query != "top world news today") '
             f'else {DEFAULT_NEWS})'),
            ('ddg_query    = query if query else "world news today"',
             'ddg_query    = (query if (query and query != "top world news today") '
             f'else {DEFAULT_NEWS})'),
        ],
        "extra_import": None,
        "no_import": True,
    },
    "main.py": {
        "pairs": [
            ('"NEWS — top world news today" if default_topic else "NEWS"',
             '(_tr_ui("news") + " — " + _tr_ui("top_news")) if default_topic else _tr_ui("news")'),
        ],
        "extra_import": None,
    },
}


def add_import(text, line):
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    if line in lines:
        return text
    if IMPORT_LINE in lines and line != IMPORT_LINE:
        lines.insert(lines.index(IMPORT_LINE) + 1, line)
        return nl.join(lines)
    last_future = -1
    first_import = None
    for i, l in enumerate(lines):
        if l.startswith("from __future__"):
            last_future = i
        elif first_import is None and l.startswith(("import ", "from ")):
            first_import = i
    if first_import is None:
        return text
    lines.insert(max(first_import, last_future + 1), line)
    return nl.join(lines)


def patch_json():
    for lang, new in NEW_KEYS.items():
        path = ROOT / "localization" / "languages" / f"{lang}.json"
        if not path.exists():
            print(f"[!] No encontre {path.name}")
            continue
        backup = path.with_name(path.name + ".before_patch7")
        if not backup.exists():
            shutil.copy2(path, backup)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        data.update(new)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
        )
        print(f"[OK] {path.name}: {len(new)} textos nuevos")


def patch_file(rel, spec):
    path = ROOT / rel
    if not path.exists():
        print(f"[!] No encontre {rel}")
        return
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    done = missing = 0
    for old, new in spec["pairs"]:
        if new in text:
            continue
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
    if not spec.get("no_import"):
        text = add_import(text, IMPORT_LINE)
        if spec.get("extra_import"):
            text = add_import(text, spec["extra_import"])
    backup = path.with_name(path.name + ".before_i18n_patch7")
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
    print(f"[OK] {rel}: {done} cambios, {missing} sin encontrar")


def main():
    helper = ROOT / "localization" / "i18n_helper.py"
    if not helper.parent.exists():
        print("No encuentro la carpeta localization. Ejecuta esto desde la carpeta del proyecto.")
        return
    helper.write_text(HELPER, encoding="utf-8")
    print("[OK] localization/i18n_helper.py actualizado")
    patch_json()
    for rel, spec in PATCHES.items():
        patch_file(rel, spec)
    print("\nListo. Cierra la app, abrela de nuevo y pide las noticias.")


if __name__ == "__main__":
    main()
