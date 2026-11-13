import shutil, py_compile, sys

P = "actions/youtube_video.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "JOPEN11" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
old = "def _open_url(url: str) -> None:\n"
if t.count(old) != 1:
    sys.exit("No encontre _open_url. No cambie nada.")
shutil.copyfile(P, P + ".bak15")

new = '''def _open_url(url: str) -> None:
    """JOPEN11: open in Jarvis's own Chrome (the signed-in profile) when it exists."""
    try:
        if not (is_mac() or is_linux()):
            import os
            from pathlib import Path
            base = Path.home() / ".jarvis_profiles"
            profs = sorted(base.glob("*_cdp"), key=lambda p: p.stat().st_mtime, reverse=True) if base.exists() else []
            exe = None
            for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                b = os.environ.get(env)
                if b:
                    c = os.path.join(b, "Google", "Chrome", "Application", "chrome.exe")
                    if os.path.exists(c):
                        exe = c
                        break
            if profs and exe:
                prof = profs[0]
                port = 9222 + (sum(ord(ch) for ch in prof.name[:-4]) % 50)
                subprocess.Popen(
                    [exe, f"--remote-debugging-port={port}", f"--user-data-dir={prof}",
                     "--no-first-run", "--no-default-browser-check",
                     "--autoplay-policy=no-user-gesture-required", url],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, creationflags=0x00000008 | 0x00000200, close_fds=True,
                )
                print(f"[YouTube] Opened in the Jarvis Chrome profile: {prof.name}")
                return
    except Exception as e:
        print(f"[YouTube] Jarvis profile open failed, using default browser: {e}")
    _open_url_default(url)


'''
t = t.replace(old, new + "def _open_url_default(url: str) -> None:\n", 1)
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak15", P)
    print("Error de sintaxis, restaure el original:", e)
