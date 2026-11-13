import re, shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "ADSKIP14" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")
m = re.search(r"    # ADSKIP13:.*?(?=    async def new_tab\()", t, re.S)
if not m:
    sys.exit("No encontre el bloque del parche anterior (ADSKIP13). No cambie nada.")
shutil.copyfile(P, P + ".bak18")

new = '''    # ADSKIP14: real (trusted) mouse click on the skip button, then verify
    _SKIP_SEL = ".ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button-container button"

    _AD_STATE_JS = """(sel) => {
  var pl = document.querySelector('.html5-video-player');
  var b = document.querySelector(sel);
  var vis = false;
  if (b) { var r = b.getBoundingClientRect(); vis = r.width > 0 && r.height > 0; }
  return {ad: !!(pl && pl.classList.contains('ad-showing')), btn: vis};
}"""

    async def _ad_state(self, p):
        try:
            return await p.evaluate(self._AD_STATE_JS, self._SKIP_SEL)
        except Exception:
            return {"ad": False, "btn": False}

    async def _click_skip(self, p) -> bool:
        """Real mouse click on the skip button. True if the ad is gone a second later."""
        try:
            box = await p.locator(self._SKIP_SEL).first.bounding_box(timeout=1500)
            if not box:
                return False
            await p.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        except Exception as e:
            print(f"[Browser] skip click failed: {e}")
            return False
        await asyncio.sleep(1.0)
        st = await self._ad_state(p)
        return not st["ad"]

    async def _ad_watch(self):
        while True:
            await asyncio.sleep(0.8)
            ctx = self._context
            if not ctx:
                continue
            for p in list(ctx.pages):
                try:
                    if p.is_closed() or "youtube.com" not in p.url:
                        continue
                    st = await self._ad_state(p)
                    if st["ad"] and st["btn"]:
                        ok = await self._click_skip(p)
                        print(f"[Browser] auto skip ad: {'ok' if ok else 'ad still showing'}")
                except Exception:
                    pass

    async def install_ad_skipper(self) -> None:
        """Start the background watcher that skips YouTube ads (once per session)."""
        await self._get_page()
        task = getattr(self, "_adwatch_task", None)
        if task is None or task.done():
            self._adwatch_task = asyncio.ensure_future(self._ad_watch())

    async def skip_ad(self) -> str:
        await self._get_page()
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed() and "youtube.com" in p.url]
        if not pages:
            return "No YouTube tab is open."
        seen_ad = False
        tried = False
        for p in pages:
            st = await self._ad_state(p)
            if not st["ad"]:
                continue
            seen_ad = True
            if not st["btn"]:
                continue
            tried = True
            if await self._click_skip(p):
                return "Ad skipped."
        if not seen_ad:
            return "No ad is playing."
        if not tried:
            return "An ad is playing but has no skip button yet; it is clicked automatically when it appears."
        return "I clicked the skip button but the ad is still showing."

'''
t = t[:m.start()] + new + t[m.end():]
open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak18", P)
    print("Error de sintaxis, restaure el original:", e)
