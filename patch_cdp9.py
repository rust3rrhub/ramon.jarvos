import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "CDP9" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

anchor = "        profile = _real_profile_dir(self.browser_name)\n"
close_old = ("    async def _async_close(self):\n"
             "        if self._context:\n"
             "            try:\n"
             "                await self._context.close()")
if t.count(anchor) != 1 or t.count(close_old) != 1:
    sys.exit("No encontre los bloques esperados. No cambie nada.")

shutil.copyfile(P, P + ".bak13")

block = '''        # CDP9: open the browser like a normal program and attach to it over CDP
        try:
            import urllib.request
            _name = self.browser_name
            _port = 9222 + (sum(ord(c) for c in str(_name)) % 50)
            _url = f"http://127.0.0.1:{_port}"

            def _alive():
                try:
                    urllib.request.urlopen(_url + "/json/version", timeout=0.7).read()
                    return True
                except Exception:
                    return False

            if not await asyncio.to_thread(_alive):
                _exe = exe
                if not _exe:
                    try:
                        _exe = _find_exe_windows(_WIN_EXE_HINTS.get(_name, _name))
                    except Exception:
                        _exe = None
                if not _exe and _OS == "Windows" and "chrome" in str(_name).lower():
                    for _env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                        _base = os.environ.get(_env)
                        if not _base:
                            continue
                        _c = os.path.join(_base, "Google", "Chrome", "Application", "chrome.exe")
                        if os.path.exists(_c):
                            _exe = _c
                            break
                if not _exe:
                    raise RuntimeError("browser executable not found")
                _prof = Path.home() / ".jarvis_profiles" / f"{_name}_cdp"
                _prof.mkdir(parents=True, exist_ok=True)
                _flags = (0x00000008 | 0x00000200) if _OS == "Windows" else 0
                subprocess.Popen(
                    [_exe,
                     f"--remote-debugging-port={_port}",
                     f"--user-data-dir={_prof}",
                     "--no-first-run",
                     "--no-default-browser-check",
                     "--start-maximized"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, creationflags=_flags, close_fds=True,
                )
                for _ in range(40):
                    await asyncio.sleep(0.4)
                    if await asyncio.to_thread(_alive):
                        break
                else:
                    raise RuntimeError("debug port did not respond")

            _browser = await engine_obj.connect_over_cdp(_url)
            self._context = _browser.contexts[0] if _browser.contexts else await _browser.new_context()
            self._page = await self._adopt_page()
            self._cdp = True
            self.profile_kind = "separate"
            print(f"[Browser] Attached via CDP on port {_port} (Chrome stays open when Jarvis closes)")
            return
        except Exception as e:
            print(f"[Browser] CDP attach failed ({e}), using the normal launch")
            self._context = None
            self._cdp = False

'''
t = t.replace(anchor, block + anchor, 1)

close_new = ("    async def _async_close(self):\n"
             "        if self._context and not getattr(self, \"_cdp\", False):  # CDP9: leave attached Chrome open\n"
             "            try:\n"
             "                await self._context.close()")
t = t.replace(close_old, close_new, 1)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak13", P)
    print("Error de sintaxis, restaure el original:", e)
