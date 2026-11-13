import re, shutil, py_compile, sys

B = "actions/browser_control.py"
Y = "actions/youtube_video.py"


def load(path):
    raw = open(path, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace(nl, "\n"), nl


def save(path, text, nl):
    open(path, "w", encoding="utf-8", newline="").write(text.replace("\n", nl))


b, bnl = load(B)
y, ynl = load(Y)

if "CLOSETAB15" in b or "JOPEN15" in y:
    sys.exit("Ya estaba aplicado. No hago nada.")

m = re.search(r"    async def close_tab\(.*?(?=\n    async def |\n    def )", b, re.S)
desc_anchor = "FOR ANY REQUEST TO PLAY MUSIC"
y_old = '                print(f"[YouTube] Opened in the Jarvis Chrome profile: {prof.name}")\n                return\n'

if not m or b.count("async def close_tab") != 1 or b.count(desc_anchor) != 1 or y.count(y_old) != 1:
    sys.exit("No encontre los bloques esperados. No cambie nada.")

shutil.copyfile(B, B + ".bak19")
shutil.copyfile(Y, Y + ".bak20")

new_close = '''    async def close_tab(self) -> str:
        """CLOSETAB15: close the tab the user is looking at; never close the last tab (that would quit Chrome)."""
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed()]
        if not pages:
            return "No active tab to close."
        target = None
        visible = []
        for p in pages:
            try:
                vis, foc = await p.evaluate("[document.visibilityState, document.hasFocus()]")
            except Exception:
                continue
            if vis == "visible":
                visible.append(p)
                if foc:
                    target = p
                    break
        if target is None and visible:
            target = visible[0]
        if target is None:
            target = self._page if (self._page and not self._page.is_closed()) else pages[-1]
        if len(pages) <= 1:
            try:
                await target.goto("about:blank")
            except Exception:
                pass
            self._page = target
            return "That was the only tab, so I left it open (blank) so the browser does not close."
        try:
            title = await target.title()
        except Exception:
            title = ""
        await target.close()
        rest = [p for p in ctx.pages if not p.is_closed()]
        self._page = rest[-1] if rest else None
        return f"Tab closed: {title or '(no title)'}"
'''
b = b[:m.start()] + new_close + b[m.end():]

b = b.replace(
    desc_anchor,
    "TO CLOSE ONE TAB use action='close_tab'. Use 'close' or 'close_all' ONLY when the user "
    "explicitly says to close the whole browser or all browsers. " + desc_anchor,
    1,
)

y_new = '''                # JOPEN15: wait for the debug port so the session attaches to this Chrome
                # instead of launching a second one (which opened the video twice)
                try:
                    import time as _t
                    import urllib.request as _ur
                    for _ in range(40):
                        try:
                            _ur.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=0.7).read()
                            break
                        except Exception:
                            _t.sleep(0.25)
                except Exception:
                    pass
                print(f"[YouTube] Opened in the Jarvis Chrome profile: {prof.name}")
                return
'''
y = y.replace(y_old, y_new, 1)

save(B, b, bnl)
save(Y, y, ynl)

ok = True
for path, bak in ((B, B + ".bak19"), (Y, Y + ".bak20")):
    try:
        py_compile.compile(path, doraise=True)
    except Exception as e:
        ok = False
        print("Error de sintaxis en", path, ":", e)
if ok:
    print("Listo y compila.")
else:
    shutil.copyfile(B + ".bak19", B)
    shutil.copyfile(Y + ".bak20", Y)
    print("Restaure los dos originales.")
