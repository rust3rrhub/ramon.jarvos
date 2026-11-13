import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
if "async def zoom_tab" in raw:
    sys.exit("Ya estaba aplicado. No hago nada.")
shutil.copyfile(P, P + ".bak5")
L = raw.split(nl)

def indent(s):
    return s[:len(s) - len(s.lstrip())]

def find(pred):
    for i, s in enumerate(L):
        if pred(s):
            return i
    return -1

# 1) metodo nuevo, antes de screenshot()
i = find(lambda s: s.strip().startswith("async def screenshot("))
if i < 0:
    sys.exit("No encontre async def screenshot. No cambie nada.")
ind = indent(L[i])
meth = '''async def zoom_tab(self, value: str = "") -> str:
    """Zoom the active tab: 'in', 'out', 'reset' or a percentage like 150."""
    page = self._page or await self._get_page()
    v = str(value or "in").strip().lower().replace("%", "")
    try:
        cur = await page.evaluate("parseFloat(document.documentElement.style.zoom) || 1")
    except Exception as e:
        return f"Could not zoom this tab: {e}"
    if v in ("in", "+", "up", "more", "mas"):
        new = cur + 0.1
    elif v in ("out", "-", "down", "less", "menos"):
        new = cur - 0.1
    elif v in ("reset", "0", "normal", "100"):
        new = 1.0
    else:
        try:
            n = float(v)
            new = n / 100.0 if n > 5 else n
        except ValueError:
            return "Say in, out, reset or a percentage."
    new = max(0.25, min(5.0, new))
    await page.evaluate("z => { document.documentElement.style.zoom = z; }", new)
    return f"Zoom set to {round(new * 100)}%"
'''.split("\n")
L[i:i] = [(ind + m if m else "") for m in meth]

# 2) despacho, antes de la rama list_tabs
i = find(lambda s: s.strip() == 'elif action == "list_tabs":')
if i < 0:
    sys.exit("No encontre la rama list_tabs (se aplico patch_tabs?). No cambie nada.")
ind = indent(L[i])
L[i:i] = [
    ind + 'elif action == "zoom_tab":',
    ind + '    result = sess.run(sess.zoom_tab(params.get("description") or params.get("text") or "in"))',
]

txt = nl.join(L)

# 3) lista de acciones y descripcion para el modelo
a = '"list_tabs", "switch_tab",'
b = "list_tabs | switch_tab |"
if a not in txt or b not in txt:
    sys.exit("No encontre las listas de acciones. No cambie nada.")
txt = txt.replace(a, '"list_tabs", "switch_tab", "zoom_tab",', 1)
txt = txt.replace(b, "list_tabs | switch_tab | zoom_tab |", 1)
c = "action='list_tabs' lists the open tabs;"
if c in txt:
    txt = txt.replace(
        c,
        "action='zoom_tab' zooms the active tab of the assistant's own browser, with "
        "'description' = in | out | reset | a percentage (use it instead of "
        "computer_settings zoom for pages it opened); " + c, 1)

open(P, "w", encoding="utf-8", newline="").write(txt)
try:
    py_compile.compile(P, doraise=True)
    print("Listo: zoom_tab anadido y el archivo compila.")
except Exception as e:
    shutil.copyfile(P + ".bak5", P)
    print("Error de sintaxis, restaure el original:", e)
