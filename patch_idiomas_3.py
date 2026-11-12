"""Parche 3: selector igual a los botones, textos cortos y idioma al arrancar.

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas_3.py
"""
import json
import py_compile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent

OLD_COMBO_QSS = (
    "QComboBox{background:#0a1a2a;color:#9fe3ff;border:1px solid #1d5a80;padding:2px 8px;}"
    "QComboBox QAbstractItemView{background:#0a1a2a;color:#9fe3ff;"
    "selection-background-color:#12486b;selection-color:#ffffff;"
    "border:1px solid #1d5a80;outline:0;}"
    "QComboBox::drop-down{border:none;width:22px;}"
)
OLD_COMBO = (
    f'self._language_combo.setStyleSheet("{OLD_COMBO_QSS}"); '
    "lay.addWidget(self._language_combo)"
)
EXTRA_QSS = (
    "QComboBox QAbstractItemView{background:#0a1a2a;color:#9fe3ff;"
    "selection-background-color:#12486b;selection-color:#ffffff;"
    "border:1px solid #1d5a80;outline:0;}"
    "QComboBox::drop-down{border:none;width:22px;}"
)
NEW_COMBO = (
    'self._language_combo.setStyleSheet('
    'self._BTN_DIM.replace("QPushButton", "QComboBox") + '
    f'"{EXTRA_QSS}"); '
    "lay.addWidget(self._language_combo)"
)

OLD_CONNECT = "self.i18n.language_changed.connect(self._on_language_changed)"
NEW_CONNECT = (
    OLD_CONNECT
    + '; __import__("PyQt6.QtCore", fromlist=["QTimer"]).QTimer.singleShot(300, self._retranslate_ui)'
)

SHORT = {
    "es": {"mic_active": "MIC ACTIVO", "mic_muted": "MIC MUDO", "interrupt": "DETENER"},
    "pt_BR": {"mic_active": "MIC ATIVO", "mic_muted": "MIC MUDO", "interrupt": "PARAR"},
}


def patch_json():
    for lang, changes in SHORT.items():
        path = ROOT / "localization" / "languages" / f"{lang}.json"
        if not path.exists():
            print(f"[!] No encontre {path.name}")
            continue
        backup = path.with_name(path.name + ".before_patch3")
        if not backup.exists():
            shutil.copy2(path, backup)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        data.update(changes)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
        )
        print(f"[OK] {path.name}: textos cortos actualizados")


def patch_window():
    path = ROOT / "gui" / "window.py"
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    changed = False
    for old, new, label in (
        (OLD_COMBO, NEW_COMBO, "estilo del selector"),
        (OLD_CONNECT, NEW_CONNECT, "idioma al arrancar"),
    ):
        if new in text:
            print(f"[=] {label}: ya estaba aplicado")
        elif old in text:
            text = text.replace(old, new, 1)
            changed = True
            print(f"[OK] {label}")
        else:
            print(f"[!] {label}: no encontre el texto original")
    if not changed:
        return
    backup = path.with_name(path.name + ".before_i18n_patch3")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))
    check = ROOT / "_check.pyc"
    try:
        py_compile.compile(str(path), doraise=True, cfile=str(check))
    except py_compile.PyCompileError as err:
        path.write_bytes(raw)
        print(f"[X] window.py quedo con error y lo restaure: {err}")
    finally:
        if check.exists():
            check.unlink()


if __name__ == "__main__":
    patch_json()
    patch_window()
    print("\nListo. Abre la app y revisa el selector y los botones de MIC / DETENER.")
