import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "HIST17" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

anchor_def = "    async def new_tab("
disp = '        elif action == "zoom_tab":\n'
desc = "TO REOPEN A TAB THE USER CLOSED"
lst = '"reopen_tab", "history",'
sch = "| reopen_tab | history |"

if (t.count(anchor_def) != 1 or t.count(disp) != 1 or t.count(desc) != 1
        or t.count(lst) < 1 or t.count(sch) < 1):
    sys.exit("No encontre los bloques esperados (falta aplicar patch_tabs16.py?). No cambie nada.")

shutil.copyfile(P, P + ".bak22")

method = '''    # HIST17: open the browser's own history page on screen
    async def open_history(self) -> str:
        await self._get_page()
        ctx = self._context
        new = await ctx.new_page()
        self._page = new
        try:
            await new.goto("chrome://history", timeout=15_000)
        except Exception as e:
            print(f"[Browser] open_history goto: {e}")
        try:
            await new.bring_to_front()
        except Exception:
            pass
        url = new.url or ""
        if url.startswith("chrome://history"):
            return f"History page opened: {url}"
        return f"Could not open the history page (the new tab is at '{url or 'blank'}')."

'''
t = t.replace(anchor_def, method + anchor_def, 1)

t = t.replace(
    disp,
    '        elif action == "open_history":  # HIST17\n'
    '            result = sess.run(sess.open_history(), timeout=30)\n'
    + disp,
    1,
)

t = t.replace(lst, '"reopen_tab", "history", "open_history",')
t = t.replace(sch, "| reopen_tab | history | open_history |")
t = t.replace(
    desc,
    "TO OPEN THE HISTORY PAGE ON SCREEN (the user says 'open the history') use action='open_history'; "
    "use action='history' only to read or search the list aloud. " + desc,
    1,
)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak22", P)
    print("Error de sintaxis, restaure el original:", e)
