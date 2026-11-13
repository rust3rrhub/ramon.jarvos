import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
if "_USE_JARVIS_CHROME" in raw:
    sys.exit("Ya estaba aplicado. No hago nada.")
shutil.copyfile(P, P + ".bak2")
t = raw.replace(nl, "\n")

old = '''        if _registry.has(browser):
            sess = _registry.get(browser)
            try:
                if action == "search":
                    result = sess.run(sess.search('''
new = '''        if _USE_JARVIS_CHROME or _registry.has(browser):
            sess = _registry.get(browser)
            try:
                sess.run(sess._launch())
                if action == "search":
                    result = sess.run(sess.search('''
if t.count(old) != 1:
    sys.exit("No encontre el bloque de navegacion. No cambie nada.")
t = t.replace(old, new, 1)

anchor = "def _unknown_action(action: str) -> str:"
if t.count(anchor) != 1:
    sys.exit("No encontre _unknown_action. No cambie nada.")
flag = ("# True: go_to / search / new_tab open in Jarvis's own Chrome (controllable tabs).\n"
        "# False: they open in the user's normal browser, as before.\n"
        "_USE_JARVIS_CHROME = True\n\n\n")
t = t.replace(anchor, flag + anchor, 1)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak2", P)
    print("Error de sintaxis, restaure el original:", e)
