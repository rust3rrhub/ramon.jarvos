import re, shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "ZOOMCSS6" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
m = re.search(r"    async def zoom_tab\(.*?(?=\n    async def |\n    def )", t, re.S)
if not m:
    sys.exit("No encontre zoom_tab. No cambie nada.")
shutil.copyfile(P, P + ".bak10")
new = '''    async def zoom_tab(self, value: str = "") -> str:
        """ZOOMCSS6: page zoom via CSS. 'in', 'out', 'reset' or a percentage."""
        page = self._page or await self._get_page()
        v = str(value or "in").strip().lower().replace("%", "")
        levels = [25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500]

        async def _read():
            try:
                z = await page.evaluate("parseFloat(document.documentElement.style.zoom) || 1")
                return round(float(z) * 100)
            except Exception:
                return None

        cur = await _read()
        if cur is None:
            return "Could not read the page zoom (page not ready)."

        if v in ("in", "+", "up", "more", "mas"):
            target = next((l for l in levels if l > cur + 1), levels[-1])
        elif v in ("out", "-", "down", "less", "menos"):
            target = next((l for l in reversed(levels) if l < cur - 1), levels[0])
        elif v in ("reset", "0", "normal"):
            target = 100
        else:
            try:
                want = float(v)
            except ValueError:
                return "Say in, out, reset or a percentage."
            target = min(levels, key=lambda l: abs(l - want))

        await page.evaluate(
            "z => { document.documentElement.style.zoom = z;"
            " try { sessionStorage.setItem('__jzoom', z); } catch (e) {} }",
            str(target / 100),
        )

        if not getattr(self, "_zoom_hooked", False):
            try:
                await page.add_init_script(
                    "try { var z = sessionStorage.getItem('__jzoom');"
                    " if (z) { var f = function () { document.documentElement.style.zoom = z; };"
                    " f(); document.addEventListener('DOMContentLoaded', f); } } catch (e) {}"
                )
                self._zoom_hooked = True
            except Exception:
                pass

        after = await _read()
        if after == target:
            return f"Zoom {cur}% -> {after}%"
        return f"Zoom did NOT change (asked {target}%, page reports {after}%)."
'''
t = t[:m.start()] + new + t[m.end():]
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak10", P)
    print("Error de sintaxis, restaure el original:", e)
