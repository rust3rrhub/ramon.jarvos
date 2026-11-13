import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
a = t.find("    async def smart_click")
b = t.find("    async def smart_type")
if a < 0 or b < a:
    sys.exit("No encontre smart_click. No cambie nada.")
seg = t[a:b]
if "click(timeout=1_500)," in seg:
    sys.exit("Ya estaba aplicado. No hago nada.")
if seg.count("click(timeout=5_000),") != 3:
    sys.exit("La estructura no coincide. No cambie nada.")
shutil.copyfile(P, P + ".bak4")
seg = seg.replace("click(timeout=5_000),", "click(timeout=1_500),")
t = t[:a] + seg + t[b:]
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak4", P)
    print("Error de sintaxis, restaure el original:", e)
