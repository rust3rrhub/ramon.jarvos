"""Conecta los textos fijos de la interfaz con los archivos de idioma.

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas.py

- Hace copia de seguridad de cada archivo (nombre + .before_i18n_patch).
- Solo cambia textos que encuentra EXACTAMENTE como estan.
- Si un archivo queda con error de sintaxis, lo restaura solo.
"""
import py_compile
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

HELPER = '''"""Traduccion simple para ventanas que no tienen self.i18n."""
import json
from pathlib import Path

from PyQt6.QtCore import QSettings

_DIR = Path(__file__).resolve().parent / "languages"
_cache = {}


def _load(lang):
    if lang not in _cache:
        try:
            with (_DIR / f"{lang}.json").open("r", encoding="utf-8") as f:
                _cache[lang] = json.load(f)
        except (OSError, ValueError):
            _cache[lang] = {}
    return _cache[lang]


def tr(key):
    lang = QSettings("MARK-LVII", "MARK-LVII").value(
        "interface_language", "es", type=str
    )
    value = _load(lang).get(key)
    if not isinstance(value, str):
        value = _load("en").get(key, key)
    return value if isinstance(value, str) else key
'''

IMPORT_LINE = "from localization.i18n_helper import tr as _tr_ui"

T = "_tr_ui"

PATCHES = {
    "gui/window.py": [
        ('_btn("◉  REMOTE CONTROL", ', f'_btn("◉  " + {T}("remote_control"), '),
        ('_btn("⊞  CREATE DESKTOP SHORTCUT", ', f'_btn("⊞  " + {T}("desktop_shortcut"), '),
        ('_btn("◉  AUTO-START: OFF", ', f'_btn("◉  " + {T}("autostart") + ": OFF", '),
        ('_btn("⚙  CUSTOMISE ASSISTANT", ', f'_btn("⚙  " + {T}("customize_assistant"), '),
        ('_btn("🎧  AUDIO DEVICES", ', f'_btn("🎧  " + {T}("audio_devices"), '),
        ('_btn("🧠  MEMORY", ', f'_btn("🧠  " + {T}("memory"), '),
        ('_btn("🧩  PLUGINS", ', f'_btn("🧩  " + {T}("plugins"), '),
        ('_btn("⚙  PLUGIN SETTINGS", ', f'_btn("⚙  " + {T}("plugin_settings"), '),
        ('_btn("🔌  ENGINE && PROVIDERS", ',
         f'_btn("🔌  " + {T}("engine_providers").replace("&", "&&"), '),
        ('HoloPanel("CONTROLS", "", ', f'HoloPanel({T}("controls"), "", '),
        ('QPushButton("⛶  FULLSCREEN  [F11]")',
         f'QPushButton("⛶  " + {T}("fullscreen") + "  [F11]")'),
        ('self._wake_btn.setText("🎙  WAKE WORD")',
         f'self._wake_btn.setText("🎙  " + {T}("wake_word"))'),
        ('"◉  AUTO-START: ON" if enabled else "◉  AUTO-START: OFF"',
         f'("◉  " + {T}("autostart") + ": ON") if enabled else ("◉  " + {T}("autostart") + ": OFF")'),
        ('"⬇  WAKE WORD: DOWNLOAD"',
         f'"⬇  " + {T}("wake_word") + ": " + {T}("wake_download")'),
        ('"🎙  WAKE WORD: ON"', f'"🎙  " + {T}("wake_word") + ": ON"'),
        ('"🎙  WAKE WORD: OFF"', f'"🎙  " + {T}("wake_word") + ": OFF"'),
        ('"😴  SLEEP NOW" if st["awake"] else "👂  WAKE NOW"',
         f'("😴  " + {T}("sleep_now")) if st["awake"] else ("👂  " + {T}("wake_now"))'),
        ('"⬇  DOWNLOADING… (one-time)"', f'"⬇  " + {T}("downloading_once")'),
        ('"☀  MORNING BRIEF: ON" if enabled else "☀  MORNING BRIEF: OFF"',
         f'("☀  " + {T}("morning_brief") + ": ON") if enabled else ("☀  " + {T}("morning_brief") + ": OFF")'),
        ('"🔇  SOUND OFF" if muted else "🔊  SOUND ON"',
         f'("🔇  " + {T}("sound_off")) if muted else ("🔊  " + {T}("sound_on"))'),
        ('QLabel("◈  CAMERA FEED")', f'QLabel("◈  " + {T}("camera_feed"))'),
        ('QPushButton("✕  CLOSE")', f'QPushButton("✕  " + {T}("close"))'),
        ('QLabel("▶  VIDEO")', f'QLabel("▶  " + {T}("video"))'),
        ('QLabel("No background tasks yet.")', f'QLabel({T}("no_tasks"))'),
        ('QPushButton("ROUTINES")', f'QPushButton({T}("routines"))'),
        ('"TASKS" if to_routines else "ROUTINES"',
         f'{T}("tasks") if to_routines else {T}("routines")'),
        ('QLabel("No file loaded")', f'QLabel({T}("no_file"))'),
        ('setPlaceholderText("Type a command or question…")',
         f'setPlaceholderText({T}("type_command"))'),
        ('setPlaceholderText("your answer")', f'setPlaceholderText({T}("your_answer"))'),
        ('"FINISH  →" if last else "NEXT  →"',
         f'({T}("finish") + "  →") if last else ({T}("next") + "  →")'),
    ],
    "gui/overlays.py": [
        ('setPlaceholderText("#00d4ff   (custom hex colour)")',
         f'setPlaceholderText({T}("hex_placeholder"))'),
        ('setPlaceholderText("e.g.  Tony   (leave blank for auto)")',
         f'setPlaceholderText({T}("user_name_placeholder"))'),
        ('QPushButton("▸  INITIALISE SYSTEMS")',
         f'QPushButton("▸  " + {T}("initialise_systems"))'),
        ('QPushButton("NO KEY — USE A LOCAL MODEL")', f'QPushButton({T}("no_key_local"))'),
        ('QPushButton("DEFAULT")', f'QPushButton({T}("default"))'),
        ('QPushButton("▸  APPLY CHANGES")', f'QPushButton("▸  " + {T}("apply_changes"))'),
        ('QPushButton("CANCEL")', f'QPushButton({T}("cancel"))'),
        ('QPushButton("CLOSE")', f'QPushButton({T}("close"))'),
        ('QLabel("🧩  PLUGIN MANAGER")', f'QLabel("🧩  " + {T}("plugin_manager"))'),
        ('QLabel("No plugins found in /plugins.")', f'QLabel({T}("no_plugins"))'),
        ('btn.setText("BROKEN")', f'btn.setText({T}("broken"))'),
        ('QLabel("⚠  CONFIRM")', f'QLabel("⚠  " + {T}("confirm"))'),
        ('QPushButton("▸  CONFIRM")', f'QPushButton("▸  " + {T}("confirm"))'),
        ('QLabel("🎧  AUDIO DEVICES")', f'QLabel("🎧  " + {T}("audio_devices"))'),
        ('QPushButton("TEST")', f'QPushButton({T}("test"))'),
        ('QLabel("OUTPUT VOLUME")', f'QLabel({T}("output_volume"))'),
        ('QLabel("Applying reconnects the session. Your conversation is kept.")',
         f'QLabel({T}("apply_note"))'),
        ('QPushButton("▸  APPLY")', f'QPushButton("▸  " + {T}("apply"))'),
        ('"Speak now…" if kind == "input" else "Playing a tone…"',
         f'{T}("speak_now") if kind == "input" else {T}("playing_tone")'),
        ('QLabel("🧠  WHAT JARVIS REMEMBERS")',
         f'QLabel("🧠  " + {T}("what_jarvis_remembers"))'),
        ('QLabel("Nothing stored yet.")', f'QLabel({T}("nothing_stored"))'),
        ('QLabel("◈  CLIPBOARD DETECTED")', f'QLabel("◈  " + {T}("clipboard_detected"))'),
        ('QPushButton("▸  SAVE")', f'QPushButton("▸  " + {T}("save"))'),
        ('lbl.setText("Saved ✓")', f'lbl.setText({T}("saved"))'),
        ('lbl.setText("Testing…")', f'lbl.setText({T}("testing"))'),
        ('QPushButton("NEW KEY")', f'QPushButton({T}("new_key"))'),
        ('QPushButton("DISMISS")', f'QPushButton({T}("dismiss"))'),
        ('setText("CONNECTED")', f'setText({T}("connected"))'),
        ('setText("Phone connected — JARVIS ready")', f'setText({T}("phone_connected"))'),
    ],
    "gui/providers_panel.py": [
        ('QLabel("🔌  ENGINE  &  PROVIDERS")',
         f'QLabel("🔌  " + {T}("engine_providers"))'),
        ('QPushButton("▸  SAVE  &&  APPLY")',
         f'QPushButton("▸  " + {T}("save_apply").replace("&", "&&"))'),
        ('QPushButton("CLOSE")', f'QPushButton({T}("close"))'),
    ],
    "gui/widgets.py": [
        ('QLabel("◈  VISUAL INPUT")', f'QLabel("◈  " + {T}("visual_input"))'),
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
    pos = max(first_import, last_future + 1)
    lines.insert(pos, IMPORT_LINE)
    return nl.join(lines)


def patch_file(rel, pairs):
    path = ROOT / rel
    if not path.exists():
        print(f"[!] No encontre {rel}")
        return
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    original = raw.decode("utf-8-sig")
    text = original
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
    backup = path.with_name(path.name + ".before_i18n_patch")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))
    try:
        py_compile.compile(str(path), doraise=True, cfile=str(ROOT / "_check.pyc"))
    except py_compile.PyCompileError as err:
        path.write_bytes(raw)
        print(f"[X] {rel}: quedo con error y lo restaure. Detalle: {err}")
        return
    print(f"[OK] {rel}: {done} textos conectados, {missing} sin encontrar")


def main():
    helper_path = ROOT / "localization" / "i18n_helper.py"
    if not (ROOT / "localization").exists():
        print("No encuentro la carpeta localization. Ejecuta esto desde la carpeta del proyecto.")
        sys.exit(1)
    helper_path.write_text(HELPER, encoding="utf-8")
    print("[OK] localization/i18n_helper.py creado")
    for rel, pairs in PATCHES.items():
        patch_file(rel, pairs)
    check = ROOT / "_check.pyc"
    if check.exists():
        check.unlink()
    print("\nListo. Abre la app desde el codigo y elige un idioma para probar.")


if __name__ == "__main__":
    main()
