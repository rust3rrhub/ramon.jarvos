import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "ONLY use a percentage" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

o1 = "'description' = in | out | reset | a percentage (use it"
n1 = ("'description' = 'in' to zoom in / increase / enlarge, 'out' to zoom out / "
      "decrease, 'reset' to go back to normal; ONLY use a percentage when the user "
      "says an exact one (never send 100% to mean 'zoom in') (use it")
if t.count(o1) != 1 or t.count("new = cur + 0.1") != 1 or t.count("new = cur - 0.1") != 1:
    sys.exit("La estructura no coincide (se aplico patch_zoom?). No cambie nada.")
shutil.copyfile(P, P + ".bak6")
t = t.replace(o1, n1, 1)
t = t.replace("new = cur + 0.1", "new = cur + 0.25", 1)
t = t.replace("new = cur - 0.1", "new = cur - 0.25", 1)
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak6", P)
    print("Error de sintaxis, restaure el original:", e)
