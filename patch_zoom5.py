import re, shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "ZOOMFIX5" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
m = re.search(r"    async def zoom_tab\(.*?(?=\n    async def |\n    def )", t, re.S)
if not m:
    sys.exit("No encontre zoom_tab. No cambie nada.")
shutil.copyfile(P, P + ".bak9")
new = '''    async def zoom_tab(self, value: str = "") -> str:
        """ZOOMFIX5: Chrome native zoom on the active tab: 'in', 'out', 'reset' or a percentage."""
        import asyncio
        import pyautogui
        page = self._page or await self._get_page()
        v = str(value or "in").strip().lower().replace("%", "")
        levels = [25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500]

        if v in ("in", "+", "up", "more", "mas"):
            steps = [("ctrl", "add")]
        elif v in ("out", "-", "down", "less", "menos"):
            steps = [("ctrl", "subtract")]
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
            steps += [("ctrl", "add" if diff > 0 else "subtract")] * abs(diff)

        async def _dpr():
            try:
                return float(await page.evaluate("window.devicePixelRatio"))
            except Exception:
                return 0.0

        try:
            await page.evaluate("document.documentElement.style.zoom = ''")
        except Exception:
            pass
        await page.bring_to_front()
        await asyncio.sleep(0.3)
        try:
            old_title = await page.title()
            await page.evaluate("t => { document.title = 'JZOOM ' + t; }", old_title)
            await asyncio.sleep(0.3)

            def _focus():
                import ctypes
                u = ctypes.windll.user32
                found = []
                EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                def cb(h, _):
                    if u.IsWindowVisible(h):
                        buf = ctypes.create_unicode_buffer(512)
                        u.GetWindowTextW(h, buf, 512)
                        if buf.value.startswith("JZOOM "):
                            found.append(h)
                    return True
                u.EnumWindows(EnumProc(cb), 0)
                if not found:
                    return False
                h = found[0]
                if u.IsIconic(h):
                    u.ShowWindow(h, 9)  # only restore if minimized, never un-maximize
                u.keybd_event(0x87, 0, 0, 0)  # harmless F24 tap lets SetForegroundWindow through
                u.keybd_event(0x87, 0, 2, 0)
                u.SetForegroundWindow(h)
                return True

            ok = await asyncio.to_thread(_focus)
            await page.evaluate("t => { document.title = t; }", old_title)
            print(f"[Browser] zoom focus {'ok' if ok else 'window not found'}")
        except Exception as e:
            print(f"[Browser] zoom focus failed: {e}")
        await asyncio.sleep(0.4)

        before = await _dpr()
        for keys in steps:
            await asyncio.to_thread(pyautogui.hotkey, *keys)
            await asyncio.sleep(0.2)
        await asyncio.sleep(0.3)
        after = await _dpr()
        if before and after and abs(after - before) > 0.001:
            return f"Zoom changed (ratio {before:.2f} -> {after:.2f})"
        return "Zoom did NOT change. The keys may not have reached the Chrome window, or it was already at that level."
'''
t = t[:m.start()] + new + t[m.end():]
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak9", P)
    print("Error de sintaxis, restaure el original:", e)
