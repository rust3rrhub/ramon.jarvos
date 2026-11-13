import ast, re, shutil, sys

PATH = "main.py"
raw = open(PATH, "rb").read()
text = raw.decode("utf-8")
nl = "\r\n" if "\r\n" in text else "\n"

if "start_continuous_vision" in text:
    print("[YA APLICADO] main.py ya tiene la vision continua.")
    sys.exit(0)

DECL = '''
{
    "name": "start_continuous_vision",
    "description": (
        "Starts continuous screen watching, only while the user has asked for it. "
        "Every few seconds the current screen is silently added to your context. "
        "Call when the user says (in ANY language): activate continuous vision, "
        "keep watching my screen, activa la vision continua, ativar visao continua. "
        "While active, do NOT comment on new images by yourself. "
        "Answer only when the user asks, using the most recent screen image."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "minutes": {"type": "STRING", "description": "How long to watch, 1 to 5 minutes. Default: 3"}
        },
        "required": []
    }
},
{
    "name": "stop_continuous_vision",
    "description": (
        "Stops continuous screen watching. Call when the user says (in ANY language): "
        "stop continuous vision, stop watching my screen, desactiva la vision continua, "
        "desativar visao continua."
    ),
    "parameters": {"type": "OBJECT", "properties": {}, "required": []}
},
'''

HANDLER = '''
elif name == "start_continuous_vision":
    result = self._cv_start(args)
elif name == "stop_continuous_vision":
    result = self._cv_stop()
'''

METHODS = '''
# ---- Continuous vision (opt-in: only while the user turns it on) ----
_CV_INTERVAL_S = 5.0
_CV_DEFAULT_MIN = 3.0
_CV_MAX_MIN = 5.0
_CV_CHANGE_MIN = 4.0

def _cv_start(self, args):
    task = getattr(self, "_cv_task", None)
    if task is not None and not task.done():
        return "Continuous vision is already active."
    if not self.session:
        return "There is no active session yet."
    try:
        minutes = float((args or {}).get("minutes") or self._CV_DEFAULT_MIN)
    except (TypeError, ValueError):
        minutes = self._CV_DEFAULT_MIN
    minutes = max(1.0, min(self._CV_MAX_MIN, minutes))
    self._cv_task = asyncio.create_task(self._cv_loop(minutes * 60.0))
    self._keep_task(self._cv_task)
    self.ui.write_log(f"SYS: Continuous vision ON ({minutes:.0f} min).")
    return (
        f"Continuous vision is ON for {minutes:.0f} minutes. Screen images will arrive "
        f"silently. Do not comment on them unless the user asks. Confirm to the user "
        f"in one short sentence."
    )

def _cv_stop(self):
    task = getattr(self, "_cv_task", None)
    if task is None or task.done():
        return "Continuous vision was not active."
    task.cancel()
    return "Continuous vision is OFF. Confirm to the user in one short sentence."

@staticmethod
def _cv_thumb(img_b):
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(img_b)).convert("L").resize((48, 27))
        return im.tobytes()
    except Exception:
        return None

async def _cv_loop(self, max_seconds):
    import base64 as _b64
    loop = asyncio.get_running_loop()
    end = time.monotonic() + max_seconds
    prev = None
    sent = 0
    print(f"[Vision] Continuous vision ON ({max_seconds / 60:.0f} min)")
    try:
        while time.monotonic() < end:
            await asyncio.sleep(self._CV_INTERVAL_S)
            if not self.session:
                continue
            if self._vision_busy or self._pending_vision:
                continue
            with self._speaking_lock:
                speaking = self._is_speaking
            if speaking:
                continue
            try:
                img_b, mime_t = await loop.run_in_executor(None, _capture_screen)
                cur = self._cv_thumb(img_b)
                if cur is not None and prev is not None and len(cur) == len(prev):
                    diff = sum(abs(a - b) for a, b in zip(cur, prev)) / len(cur)
                    if diff < self._CV_CHANGE_MIN:
                        continue
                prev = cur
                b64 = _b64.b64encode(img_b).decode("ascii")
                await self.session.send_client_content(
                    turns={"role": "user", "parts": [
                        {"inline_data": {"mime_type": mime_t, "data": b64}},
                        {"text": "[IMAGE SOURCE: SCREEN CAPTURE - CONTINUOUS VISION] "
                                 "Silent context update. Do not respond to this message. "
                                 "Keep it as the most recent view of the screen."},
                    ]},
                    turn_complete=False,
                )
                sent += 1
                print(f"[Vision] Continuous frame sent ({len(img_b):,} bytes)")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[Vision] Continuous vision error: {e}")
                break
    finally:
        print(f"[Vision] Continuous vision OFF ({sent} frames sent)")
        self.ui.write_log("SYS: Continuous vision stopped.")

'''

def block(s, indent):
    lines = s.strip("\n").split("\n")
    return nl.join((indent + l) if l.strip() else l for l in lines) + nl

# 1) declaraciones de herramientas (antes de manage_monitor)
key = '"name": "manage_monitor"'
if text.count(key) != 1:
    sys.exit("[ERROR] No encontre la declaracion de manage_monitor (una sola vez). No se cambio nada.")
pos = text.find(key)
brace = text.rfind("{", 0, pos)
ls = text.rfind("\n", 0, brace) + 1
ind = text[ls:brace]
if ind.strip():
    sys.exit("[ERROR] Formato inesperado en las declaraciones. No se cambio nada.")
text = text[:ls] + block(DECL, ind) + text[ls:]

# 2) manejo de las ordenes (antes de close_camera)
ms = re.findall(r'^([ \t]*)elif name == "close_camera":', text, re.M)
if len(ms) != 1:
    sys.exit("[ERROR] No encontre el manejador de close_camera. No se cambio nada.")
m = re.search(r'^([ \t]*)elif name == "close_camera":', text, re.M)
text = text[:m.start()] + block(HANDLER, m.group(1)) + text[m.start():]

# 3) metodos nuevos (antes de _flush_pending_vision)
ms = re.findall(r'^([ \t]*)async def _flush_pending_vision\(self\)', text, re.M)
if len(ms) != 1:
    sys.exit("[ERROR] No encontre _flush_pending_vision. No se cambio nada.")
m = re.search(r'^([ \t]*)async def _flush_pending_vision\(self\)', text, re.M)
text = text[:m.start()] + block(METHODS, m.group(1)) + nl + text[m.start():]

# 4) bloqueo junto a la vision normal (si existe)
old = '_blocked |= {"screen_process", "close_camera"}'
new = '_blocked |= {"screen_process", "close_camera", "start_continuous_vision", "stop_continuous_vision"}'
if text.count(old) == 1:
    text = text.replace(old, new)
else:
    print("[AVISO] No encontre la linea de _blocked; revisalo si usas otro proveedor.")

try:
    ast.parse(text)
except SyntaxError as e:
    sys.exit(f"[ERROR] El resultado tiene un error de sintaxis ({e}). No se cambio nada.")

shutil.copy(PATH, PATH + ".before_visioncont")
open(PATH, "wb").write(text.encode("utf-8"))
print("[OK] Vision continua agregada. Copia: main.py.before_visioncont")