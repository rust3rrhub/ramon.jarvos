import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "JZOOM" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
old = "        await page.bring_to_front()\n        await asyncio.sleep(0.5)\n"
if t.count(old) != 1:
    sys.exit("No encontre el bloque de zoom_tab. No cambie nada.")
shutil.copyfile(P, P + ".bak8")
new = '''        await page.bring_to_front()
        await asyncio.sleep(0.3)
        # JZOOM: give the OS focus to THIS window, found by a temporary title mark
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
                u.ShowWindow(h, 9)
                u.keybd_event(0x12, 0, 0, 0)       # Alt press lets SetForegroundWindow through
                u.SetForegroundWindow(h)
                u.keybd_event(0x12, 0, 2, 0)
                return True

            ok = await asyncio.to_thread(_focus)
            await page.evaluate("t => { document.title = t; }", old_title)
            print(f"[Browser] zoom focus {'ok' if ok else 'window not found'}")
        except Exception as e:
            print(f"[Browser] zoom focus failed: {e}")
        await asyncio.sleep(0.4)
'''
t = t.replace(old, new, 1)
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak8", P)
    print("Error de sintaxis, restaure el original:", e)
