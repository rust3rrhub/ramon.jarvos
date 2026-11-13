import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "CDPKIND10" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
old = '            self.profile_kind = "separate"\n            print(f"[Browser] Attached via CDP'
if t.count(old) != 1:
    sys.exit("No encontre el bloque del CDP. No cambie nada.")
shutil.copyfile(P, P + ".bak14")
new = '            self.profile_kind = "cdp"  # CDPKIND10: Jarvis profile with sign-in, not a degraded fallback\n            print(f"[Browser] Attached via CDP'
t = t.replace(old, new, 1)
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak14", P)
    print("Error de sintaxis, restaure el original:", e)
