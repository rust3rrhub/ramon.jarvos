import re, shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "native zoom" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
m = re.search(r"    async def zoom_tab\(.*?(?=\n    async def |\n    def )", t, re.S)
if not m:
    sys.exit("No encontre zoom_tab. No cambie nada.")
shutil.copyfile(P, P + ".bak7")
new = '''    async def zoom_tab(self, value: str = "") -> str:
        """Chrome's native zoom on the active tab: 'in', 'out', 'reset' or a percentage."""
        import asyncio
        import pyautogui
        page = self._page or await self._get_page()
        v = str(value or "in").strip().lower().replace("%", "")
        levels = [25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500]
        try:
            await page.evaluate("document.documentElement.style.zoom = ''")
        except Exception:
            pass
        await page.bring_to_front()
        await asyncio.sleep(0.5)
        if v in ("in", "+", "up", "more", "mas"):
            steps = [("ctrl", "equal")]
        elif v in ("out", "-", "down", "less", "menos"):
            steps = [("ctrl", "minus")]
        elif v in ("reset", "0", "normal"):
            steps = [("ctrl", "0")]
        else:
            try:
                target = float(v)
            except ValueError:
                return "Say in, out, reset or a percentage."
            goal = min(range(len(levels)), key=lambda i: abs(levels[i] - target))
            diff = goal - levels.index(100)
            steps = [("ctrl", "0")]
            steps += [("ctrl", "equal" if diff > 0 else "minus")] * abs(diff)
        for keys in steps:
            await asyncio.to_thread(pyautogui.hotkey, *keys)
            await asyncio.sleep(0.15)
        return f"Sent native zoom keys ({v}) to the active tab"
'''
t = t[:m.start()] + new + t[m.end():]
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak7", P)
    print("Error de sintaxis, restaure el original:", e)
