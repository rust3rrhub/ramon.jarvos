import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
if "async def list_tabs" in raw:
    sys.exit("Ya estaba aplicado. No hago nada.")
shutil.copyfile(P, P + ".bak")
L = raw.split(nl)

def indent(s):
    return s[:len(s) - len(s.lstrip())]

def find(pred):
    for i, s in enumerate(L):
        if pred(s):
            return i
    return -1

# 1) Metodos nuevos, antes de screenshot()
i = find(lambda s: s.strip().startswith("async def screenshot("))
if i < 0:
    sys.exit("No encontre async def screenshot. No cambie nada.")
ind = indent(L[i])
meth = '''async def list_tabs(self) -> str:
    """Numbered list of the open tabs (title and URL)."""
    ctx = self._context
    pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed()]
    if not pages:
        return "No open tabs."
    lines = []
    for n, p in enumerate(pages, 1):
        try:
            title = await p.title()
        except Exception:
            title = ""
        mark = "  (active)" if p is self._page else ""
        lines.append(f"{n}. {title or '(no title)'} - {p.url}{mark}")
    return "\\n".join(lines)

async def switch_tab(self, target: str = "") -> str:
    """Go to a tab by number (1 = leftmost) or by text in its title or URL."""
    ctx = self._context
    pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed()]
    if not pages:
        return "No open tabs."
    target = str(target or "").strip()
    if not target:
        return "Say which tab: a number, or a word from its title or address."
    page = None
    if target.isdigit():
        n = int(target)
        if not 1 <= n <= len(pages):
            return f"There is no tab {n}; there are {len(pages)} open."
        page = pages[n - 1]
    else:
        t = target.lower()
        for p in pages:
            try:
                title = await p.title()
            except Exception:
                title = ""
            if t in title.lower() or t in p.url.lower():
                page = p
                break
        if page is None:
            return f"No open tab matches '{target}'."
    await page.bring_to_front()
    self._page = page
    try:
        title = await page.title()
    except Exception:
        title = ""
    return f"Switched to tab {pages.index(page) + 1}: {title or page.url}"
'''.split("\n")
L[i:i] = [(ind + m if m else "") for m in meth]

# 2) Despacho, antes de la rama close_tab
i = find(lambda s: s.strip() == 'elif action == "close_tab":')
if i < 0:
    sys.exit("No encontre la rama close_tab. No cambie nada.")
ind = indent(L[i])
L[i:i] = [
    ind + 'elif action == "list_tabs":',
    ind + '    result = sess.run(sess.list_tabs())',
    ind + 'elif action == "switch_tab":',
    ind + '    result = sess.run(sess.switch_tab(params.get("description") or params.get("text") or ""))',
]

txt = nl.join(L)

# 3) Lista de acciones y descripcion para el modelo
a = '"go_to", "search", "new_tab", "close_tab",'
if a not in txt:
    sys.exit("No encontre _ACTIONS. No cambie nada.")
txt = txt.replace(a, '"go_to", "search", "new_tab", "close_tab", "list_tabs", "switch_tab",', 1)

b = "press | new_tab | close_tab |"
if b not in txt:
    sys.exit("No encontre la descripcion de acciones. No cambie nada.")
txt = txt.replace(b, "press | new_tab | close_tab | list_tabs | switch_tab |", 1)

c = "action='smart_click' or "
if c in txt:
    txt = txt.replace(
        c,
        "action='list_tabs' lists the open tabs; action='switch_tab' goes to one, "
        "with 'description' holding its number (1 = leftmost) or a word from its "
        "title or address. " + c, 1)

open(P, "w", encoding="utf-8", newline="").write(txt)
try:
    py_compile.compile(P, doraise=True)
    print("Listo: list_tabs y switch_tab anadidos y el archivo compila.")
except Exception as e:
    shutil.copyfile(P + ".bak", P)
    print("Error de sintaxis, restaure el original:", e)
