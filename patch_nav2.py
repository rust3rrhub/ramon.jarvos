import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
if "dead context" in raw:
    sys.exit("Ya estaba aplicado. No hago nada.")
shutil.copyfile(P, P + ".bak3")
t = raw.replace(nl, "\n")

old = "                sess.run(sess._launch())\n"
new = (
    "                # dead context: the window was closed, so relaunch it\n"
    "                try:\n"
    "                    if sess._context is not None and not sess._context.pages:\n"
    "                        sess._context = None\n"
    "                        sess._page = None\n"
    "                except Exception:\n"
    "                    sess._context = None\n"
    "                    sess._page = None\n"
    "                sess.run(sess._launch())\n"
)
if t.count(old) != 1:
    sys.exit("No encontre la linea de _launch. No cambie nada.")
t = t.replace(old, new, 1)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak3", P)
    print("Error de sintaxis, restaure el original:", e)
