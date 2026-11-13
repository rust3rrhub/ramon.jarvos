import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "TABS16" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

adopt = "    async def _adopt_page(self) -> Page:\n"
anchor_def = "    async def new_tab("
disp = '        elif action == "zoom_tab":\n'
desc_anchor = "FOR ANY REQUEST TO PLAY MUSIC"

if (t.count(adopt) != 1 or t.count(anchor_def) != 1 or t.count(disp) != 1
        or t.count(desc_anchor) != 1 or t.count('"skip_ad",') < 1 or t.count("| skip_ad |") < 1):
    sys.exit("No encontre los bloques esperados. No cambie nada.")

shutil.copyfile(P, P + ".bak21")

# 1) track tabs from the moment the page is adopted
t = t.replace(
    adopt,
    '''    async def _adopt_page(self) -> Page:
        page = await self._adopt_page_one()
        try:
            self._track_tabs()  # TABS16
        except Exception as e:
            print(f"[Browser] tab tracking not started: {e}")
        return page

    async def _adopt_page_one(self) -> Page:
''',
    1,
)

# 2) new methods
methods = '''    # TABS16: remember closed tabs, reopen them, and search the browsing history
    def _track_tabs(self):
        ctx = self._context
        if not ctx or getattr(self, "_tracked_ctx", None) is ctx:
            return
        self._tracked_ctx = ctx
        if not hasattr(self, "_closed_tabs"):
            self._closed_tabs = []
        self._tab_info = {}

        def skip(u):
            return (not u) or u.startswith(("about:", "chrome:", "devtools:"))

        def watch(p):
            try:
                self._tab_info[id(p)] = (p.url, "")
            except Exception:
                pass

            async def upd():
                try:
                    self._tab_info[id(p)] = (p.url, await p.title())
                except Exception:
                    pass

            def on_nav(frame, p=p):
                try:
                    if frame == p.main_frame and not skip(p.url):
                        old = self._tab_info.get(id(p), ("", ""))
                        self._tab_info[id(p)] = (p.url, old[1])
                except Exception:
                    pass

            def on_load(_=None):
                try:
                    asyncio.ensure_future(upd())
                except Exception:
                    pass

            def on_close(_=None, p=p):
                info = self._tab_info.pop(id(p), None)
                if info and not skip(info[0]):
                    self._closed_tabs.append(info)
                    del self._closed_tabs[:-20]

            p.on("framenavigated", on_nav)
            p.on("load", on_load)
            p.on("close", on_close)

        for p in list(ctx.pages):
            watch(p)
        ctx.on("page", watch)

    async def _history_rows(self, term: str, limit: int):
        import os
        import shutil as _sh
        import sqlite3
        import tempfile
        from pathlib import Path

        def work():
            prof = Path.home() / ".jarvis_profiles" / f"{self.browser_name}_cdp"
            src = prof / "Default" / "History"
            if not src.exists():
                return None
            tmp = tempfile.mkdtemp()
            dst = os.path.join(tmp, "History")
            _sh.copy2(str(src), dst)
            for suf in ("-wal", "-journal"):
                s = str(src) + suf
                if os.path.exists(s):
                    _sh.copy2(s, dst + suf)
            con = sqlite3.connect(dst)
            try:
                q = "SELECT url, title, last_visit_time FROM urls WHERE hidden = 0 AND url NOT LIKE 'chrome://%'"
                args = []
                for w in str(term or "").split():
                    q += " AND (title LIKE ? OR url LIKE ?)"
                    args += [f"%{w}%", f"%{w}%"]
                q += " ORDER BY last_visit_time DESC LIMIT ?"
                args.append(limit)
                return con.execute(q, args).fetchall()
            finally:
                con.close()
                _sh.rmtree(tmp, ignore_errors=True)

        return await asyncio.to_thread(work)

    async def history(self, term: str = "") -> str:
        """Most recent pages from the browsing history, optionally filtered by words."""
        from datetime import datetime, timedelta, timezone
        try:
            rows = await self._history_rows(term, 10)
        except Exception as e:
            return f"Could not read the history: {e}"
        if rows is None:
            return "There is no history yet in the assistant's browser."
        if not rows:
            return f"No pages in the history match '{term}'." if term else "The history is empty."
        lines = []
        for n, (url, title, ts) in enumerate(rows, 1):
            try:
                when = (datetime(1601, 1, 1) + timedelta(microseconds=ts)).replace(tzinfo=timezone.utc).astimezone().strftime("%d/%m %H:%M")
            except Exception:
                when = ""
            lines.append(f"{n}. {title or '(no title)'} - {url} ({when})")
        return "\\n".join(lines)

    async def reopen_tab(self) -> str:
        """Reopen the most recently closed tab (or the latest page in the history)."""
        await self._get_page()
        self._track_tabs()
        stack = getattr(self, "_closed_tabs", [])
        if stack:
            url, title = stack.pop()
        else:
            rows = await self._history_rows("", 1)
            if not rows:
                return "There is no closed tab recorded and the history is empty."
            url, title = rows[0][0], rows[0][1]
        new = await self._context.new_page()
        self._page = new
        try:
            await new.goto(url, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass
        return f"Reopened: {title or url} - {new.url}"

'''
t = t.replace(anchor_def, methods + anchor_def, 1)

# 3) dispatch
t = t.replace(
    disp,
    '        elif action == "reopen_tab":  # TABS16\n'
    '            result = sess.run(sess.reopen_tab(), timeout=40)\n'
    '        elif action == "history":\n'
    '            result = sess.run(sess.history(str(params.get("description") or params.get("text") or params.get("query") or "")), timeout=30)\n'
    + disp,
    1,
)

# 4) action lists and description
t = t.replace('"skip_ad",', '"skip_ad", "reopen_tab", "history",')
t = t.replace("| skip_ad |", "| skip_ad | reopen_tab | history |")
t = t.replace(
    desc_anchor,
    "TO REOPEN A TAB THE USER CLOSED use action='reopen_tab'. TO LOOK THROUGH THE BROWSING HISTORY use "
    "action='history' with 'description' = words to look for (empty = the most recent pages); "
    "never say you cannot reopen tabs or read the history. " + desc_anchor,
    1,
)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak21", P)
    print("Error de sintaxis, restaure el original:", e)
