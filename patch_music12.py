import re, shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "PLAYMUSIC12" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

disp = '        elif action == "zoom_tab":\n'
desc = "TO CLICK OR TYPE ON A PAGE, PREFER "
if t.count(disp) != 1 or t.count(desc) != 1 or t.count('"zoom_tab",') < 1 or t.count("| zoom_tab |") < 1:
    sys.exit("No encontre los bloques esperados. No cambie nada.")

shutil.copyfile(P, P + ".bak16")

t = t.replace('"zoom_tab",', '"zoom_tab", "play_music",')
t = t.replace("| zoom_tab |", "| zoom_tab | play_music |")

t = t.replace(
    desc,
    "FOR ANY REQUEST TO PLAY MUSIC, A SONG, AN ARTIST, AN ALBUM OR A VIDEO, "
    "use action='play_music' with 'description' = what to play (for example 'Querida Juan Gabriel'): "
    "it finds the first real video on YouTube and plays it in the assistant's own browser, signed in. "
    "NEVER search Google for it and never use go_to or search for music. "
    "Only use another app (open_app) when the user names a different music app such as Spotify. "
    + desc,
    1,
)

t = t.replace(
    disp,
    '        elif action == "play_music":  # PLAYMUSIC12\n'
    '            from actions.youtube_video import _handle_play\n'
    '            result = _handle_play({"query": str(params.get("description") or params.get("text") or params.get("query") or "").strip()}, None)\n'
    + disp,
    1,
)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak16", P)
    print("Error de sintaxis, restaure el original:", e)
