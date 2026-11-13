import re, shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "ADSKIP13" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

anchor_def  = "    async def new_tab("
anchor_play = '        elif action == "play_music":  # PLAYMUSIC12\n'
desc_anchor = "FOR ANY REQUEST TO PLAY MUSIC"
m_res = re.search(r"            result = _handle_play\(.*\)\n", t)
if (t.count(anchor_def) != 1 or t.count(anchor_play) != 1 or t.count(desc_anchor) != 1
        or not m_res or t.count('"play_music",') < 1 or t.count("| play_music |") < 1):
    sys.exit("No encontre los bloques esperados. No cambie nada.")

shutil.copyfile(P, P + ".bak17")

methods = '''    # ADSKIP13: skip YouTube ads automatically and on demand
    _AD_JS = """(function () {
  if (window.__jskip) return;
  window.__jskip = true;
  function tick() {
    try {
      var b = document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button-container button');
      if (b && b.offsetParent !== null) b.click();
      var c = document.querySelector('.ytp-ad-overlay-close-button');
      if (c) c.click();
    } catch (e) {}
  }
  setInterval(tick, 500);
})();"""

    _SKIP_JS = """() => {
  var b = document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button-container button');
  if (b && b.offsetParent !== null) { b.click(); return 'skipped'; }
  var p = document.querySelector('.html5-video-player');
  if (p && p.classList.contains('ad-showing')) return 'ad';
  return 'none';
}"""

    async def install_ad_skipper(self) -> None:
        """Keep clicking the skip-ad button on YouTube tabs, now and on future pages."""
        await self._get_page()
        ctx = self._context
        if not ctx:
            return
        if not getattr(self, "_adskip_hooked", False):
            try:
                await ctx.add_init_script(self._AD_JS)
                self._adskip_hooked = True
            except Exception as e:
                print(f"[Browser] ad skipper hook failed: {e}")
        for _ in range(4):
            await asyncio.sleep(1.5)
            for p in list(ctx.pages):
                try:
                    if not p.is_closed() and "youtube.com" in p.url:
                        await p.evaluate(self._AD_JS)
                except Exception:
                    pass

    async def skip_ad(self) -> str:
        await self._get_page()
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed() and "youtube.com" in p.url]
        if not pages:
            return "No YouTube tab is open."
        state = "none"
        for p in pages:
            try:
                r = await p.evaluate(self._SKIP_JS)
            except Exception:
                continue
            if r == "skipped":
                return "Ad skipped."
            if r == "ad":
                state = "ad"
        if state == "ad":
            return "An ad is playing but cannot be skipped yet; the skip button is clicked automatically when it appears."
        return "No ad is playing."

'''
t = t.replace(anchor_def, methods + anchor_def, 1)

t = t.replace(
    anchor_play,
    '        elif action == "skip_ad":  # ADSKIP13\n'
    '            result = sess.run(sess.skip_ad(), timeout=30)\n'
    + anchor_play,
    1,
)

m_res = re.search(r"            result = _handle_play\(.*\)\n", t)
t = t[:m_res.end()] + (
    '            try:\n'
    '                sess.run(sess.install_ad_skipper(), timeout=30)\n'
    '            except Exception as _e:\n'
    '                print(f"[Browser] ad skipper not installed: {_e}")\n'
) + t[m_res.end():]

t = t.replace('"play_music",', '"play_music", "skip_ad",')
t = t.replace("| play_music |", "| play_music | skip_ad |")
t = t.replace(
    desc_anchor,
    "TO SKIP A YOUTUBE AD use action='skip_ad' (never smart_click on a skip button); "
    "ads are also skipped automatically while music plays. " + desc_anchor,
    1,
)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak17", P)
    print("Error de sintaxis, restaure el original:", e)
