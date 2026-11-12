"""Parche 4: la IA responde en el idioma en que le hablas.

Uso (desde la carpeta del proyecto):
    .\\.venv\\Scripts\\python.exe patch_idiomas_4.py

Agrega un bloque [LANGUAGE] a las instrucciones que main.py envia a Gemini.
Hace copia de seguridad (main.py.before_i18n_patch4) y restaura solo si
el archivo queda con error de sintaxis.
"""
import py_compile
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "main.py"

ANCHOR = "        parts.append(sys_prompt)"

BLOCK = [
    "        parts.append(sys_prompt)",
    "",
    "        # Language: follow the language the user speaks; the interface language",
    "        # is only the fallback. Placed last so it wins over anything in prompt.txt.",
    "        try:",
    "            from PyQt6.QtCore import QSettings as _QS",
    '            _ui = _QS("MARK-LVII", "MARK-LVII").value("interface_language", "es", type=str)',
    "        except Exception:",
    '            _ui = "es"',
    '        _ui_name = {"es": "Spanish", "pt_BR": "Brazilian Portuguese", "en": "English"}.get(_ui, "Spanish")',
    "        lang_ctx = (",
    '            "[LANGUAGE]\\n"',
    '            "Always reply in the language the user is speaking: Spanish, "',
    '            "Brazilian Portuguese or English. Detect it from their latest message. "',
    '            f"If it is unclear or the message is too short to tell, reply in {_ui_name}. "',
    '            "Never switch to another language on your own, and never answer in "',
    '            "English to someone speaking Spanish or Portuguese. Keep that same "',
    '            "language when you summarize tool results, news or web pages, even "',
    '            "if their content is in English.\\n\\n"',
    "        )",
    "        parts.append(lang_ctx)",
]


def main():
    raw = PATH.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"

    if "[LANGUAGE]" in text:
        print("[=] main.py ya tenia este parche")
        return
    n = text.count(ANCHOR)
    if n != 1:
        print(f"[!] Esperaba encontrar 1 vez 'parts.append(sys_prompt)' y la encontre {n}. No cambie nada.")
        return

    text = text.replace(ANCHOR, nl.join(BLOCK), 1)
    backup = PATH.with_name(PATH.name + ".before_i18n_patch4")
    if not backup.exists():
        shutil.copy2(PATH, backup)
    PATH.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))

    check = ROOT / "_check.pyc"
    try:
        py_compile.compile(str(PATH), doraise=True, cfile=str(check))
    except py_compile.PyCompileError as err:
        PATH.write_bytes(raw)
        print(f"[X] main.py quedo con error y lo restaure: {err}")
        return
    finally:
        if check.exists():
            check.unlink()
    print("[OK] main.py: bloque de idioma agregado")
    print("\nListo. Cierra la app, abrela de nuevo y habla en espanol o portugues.")


if __name__ == "__main__":
    main()
