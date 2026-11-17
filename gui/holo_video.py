"""Holographic brain: a looping video you can grab and turn with the mouse.

Files in assets/avatar/:
    brain.mp4        forward-then-backward loop of the brain (no visible seam)
    frames/f001.jpg  (optional) every 3rd frame of the forward half, used while
                     you drag: dragging left/right turns the brain, letting go
                     resumes the automatic rotation from that same angle.

Frames are drawn with additive blending, so the black background disappears.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QRect, QRectF, QUrl, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QRadialGradient, QTransform
from PyQt6.QtMultimedia import QMediaPlayer, QVideoSink

MAX_TILT = 0.0        # degrees the brain can be tipped up / down
TILT_PER_PX = 0.45     # degrees of tilt per mouse pixel dragged vertically
TILT_RETURN = 3.5      # how fast the tilt eases back to level after letting go

BANK_FPS = 8.0         # frames in the bank per second of video (24 fps / 3)
FWD_SECONDS = 15.0     # the forward half of the loop
PX_PER_FRAME = 7.0     # mouse pixels needed to advance one bank frame
HOLD_AFTER_DRAG = 0.35 # keep the still frame this long while the video seeks
TALK_HOLD = 0.45       # stay in the talking video this long after the voice dips
TALK_FILES = ("avatar_hablando.mp4", "avatar_talking.mp4", "hablando.mp4", "talking.mp4")


class _Clip:
    def __init__(self, owner, path: Path, crop: bool = True):
        self.img: QImage | None = None
        self.weight = 1.0
        self.running = False
        self._owner = owner
        self._crop = crop
        self.player = QMediaPlayer(owner)
        self.sink = QVideoSink(owner)
        self.player.setVideoSink(self.sink)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.player.mediaStatusChanged.connect(self._on_status)

    def _on_frame(self, frame):
        if not frame.isValid():
            return
        img = frame.toImage()
        if img.isNull():
            return
        img = img.convertToFormat(QImage.Format.Format_RGB32)
        # a raw 16:9 original still has the watermark corner: keep the centre
        if self._crop and img.height() > 0 and img.width() / img.height() > 1.5:
            x = (img.width() - 960) // 2
            img = img.copy(QRect(x, 0, 960, min(720, img.height())))
        self.img = img
        self._owner.frame_arrived()

    def _on_status(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.player.setPosition(0)
            if self.running:
                self.player.play()

    def play(self):
        if not self.running:
            self.running = True
            self.player.play()

    def pause(self):
        if self.running:
            self.running = False
            self.player.pause()


class HoloVideo(QObject):
    def __init__(self, folder: Path, on_frame=None, parent=None):
        super().__init__(parent)
        self._on_frame = on_frame
        f = folder / "avatar.mp4" if (folder / "avatar.mp4").exists() else folder / "brain.mp4"
        if not f.exists():
            raise FileNotFoundError(f"missing {f}")
        self.clip = _Clip(self, f, crop=(f.name != "avatar.mp4"))

        # Optional second clip: the same avatar with the mouth moving. It plays
        # while the assistant speaks; the idle clip above plays the rest of the time.
        self.talk = None
        self._talking = False
        self._talk_until = 0.0
        for _n in TALK_FILES:
            _tf = folder / _n
            if _tf.exists():
                try:
                    self.talk = _Clip(self, _tf, crop=False)
                    self.talk.player.pause()      # decode the first frame now
                    print(f"[HUD] talking video: {_tf.name}")
                except Exception as e:
                    print(f"[HUD] talking video not loaded: {e}")
                    self.talk = None
                break

        # optional frame bank for dragging
        self._bank: list[Path] = sorted((folder / "frames").glob("*.jpg"))
        self._cache: dict[int, QImage] = {}
        self._rect = QRectF()
        self._drag = False
        self._last_x = 0.0
        self._fidx = 0.0
        self._hold_until = 0.0
        self._last_y = 0.0
        self._tilt = 0.0          # degrees, vertical tilt (drag up / down)
        self._tilt_t = time.time()

        if self._bank and parent is not None:
            try:
                parent.installEventFilter(self)
                parent.setMouseTracking(True)
            except Exception as e:  # never break the HUD over this
                print(f"[HUD] drag disabled: {e}")
                self._bank = []

    # ---- talking ------------------------------------------------------
    def set_speaking(self, on: bool):
        """Called by the HUD on every paint with whether the assistant is speaking."""
        if self.talk is None:
            return
        now = time.time()
        if on:
            self._talk_until = now + TALK_HOLD
        want = bool(on) or now < self._talk_until
        if want != self._talking:
            self._talking = want
            if not want:
                self.talk.pause()
                self.talk.player.setPosition(0)   # next time it starts from the top

    # ---- video frames -------------------------------------------------
    def frame_arrived(self):
        if self._on_frame is not None:
            self._on_frame()

    # ---- frame bank ---------------------------------------------------
    def _bank_image(self, idx: int) -> QImage | None:
        idx = max(0, min(len(self._bank) - 1, idx))
        img = self._cache.get(idx)
        if img is None:
            img = QImage(str(self._bank[idx]))
            if img.isNull():
                return None
            img = img.convertToFormat(QImage.Format.Format_RGB32)
            if len(self._cache) > 14:
                self._cache.pop(next(iter(self._cache)))
            self._cache[idx] = img
        return img

    def _index_from_video(self) -> float:
        pos = self.clip.player.position() / 1000.0
        total = FWD_SECONDS * 2
        pos = pos % total if total else pos
        t = pos if pos <= FWD_SECONDS else total - pos
        return max(0.0, min(len(self._bank) - 1.0, t * BANK_FPS))

    # ---- mouse --------------------------------------------------------
    def eventFilter(self, obj, ev):
        try:
            if not self._bank or obj is not self.parent():
                return False
            t = ev.type()
            if t == QEvent.Type.MouseButtonPress:
                if ev.button() == Qt.MouseButton.LeftButton and self._rect.contains(ev.position()):
                    self._drag = True
                    self._last_x = ev.position().x()
                    self._last_y = ev.position().y()
                    self._fidx = self._index_from_video()
                    self.clip.pause()
                    obj.setCursor(Qt.CursorShape.ClosedHandCursor)
                    obj.update()
                    return True
            elif t == QEvent.Type.MouseMove:
                if self._drag:
                    x = ev.position().x()
                    self._fidx += (self._last_x - x) / PX_PER_FRAME * -1.0
                    self._fidx = max(0.0, min(len(self._bank) - 1.0, self._fidx))
                    self._last_x = x
                    y = ev.position().y()
                    self._tilt += (y - self._last_y) * TILT_PER_PX
                    self._tilt = max(-MAX_TILT, min(MAX_TILT, self._tilt))
                    self._last_y = y
                    obj.update()
                    return True
                if self._rect.contains(ev.position()):
                    obj.setCursor(Qt.CursorShape.OpenHandCursor)
                else:
                    obj.unsetCursor()
            elif t == QEvent.Type.MouseButtonRelease:
                if self._drag:
                    self._drag = False
                    self.clip.player.setPosition(int(self._fidx / BANK_FPS * 1000))
                    self._hold_until = time.time() + HOLD_AFTER_DRAG
                    obj.setCursor(Qt.CursorShape.OpenHandCursor)
                    obj.update()
                    return True
        except Exception as e:
            print(f"[HUD] drag error: {e}")
        return False

    # ---- painting -----------------------------------------------------
    _FEATHER = 0.82        # where the edge fade starts (0..1, from the centre)
    _mask = None
    _buf = None

    # Bluer brain: orange in the video is turned into blue, the whole picture loses a
    # little red and the blue channel is lifted. Set all three to switch it off:
    # _ORANGE_TO_BLUE = 0, _RED_CUT = 0, _BLUE_GAIN = 1.0
    _ORANGE_TO_BLUE = 0.8   # 0 = keep the orange, 1 = every orange area becomes blue
    _RED_CUT = 0.20         # 0..1, red removed from the whole picture
    _BLUE_GAIN = 1.10       # blue channel multiplier (1.0 = unchanged)

    def _tint_blue(self, buf, tw, th):
        try:
            k = max(0.0, min(1.0, float(self._ORANGE_TO_BLUE)))
            cut = max(0.0, min(1.0, float(self._RED_CUT)))
            gain = max(0.0, float(self._BLUE_GAIN))
            if k == 0.0 and cut == 0.0 and gain == 1.0:
                return
            import numpy as np
            ptr = buf.bits()
            ptr.setsize(buf.sizeInBytes())
            a = np.frombuffer(ptr, dtype=np.uint8).reshape(th, buf.bytesPerLine() // 4, 4)
            a = a[:, :tw, :]
            # Qt ARGB32 on little-endian memory: byte 0 = blue, 1 = green, 2 = red
            b = a[:, :, 0].astype(np.int32)
            r = a[:, :, 2].astype(np.int32)
            moved = (np.maximum(r - b, 0) * int(k * 256)) >> 8
            r = r - moved
            b = b + ((moved * 307) >> 8)
            r = (r * int((1.0 - cut) * 256)) >> 8
            b = (b * int(gain * 256)) >> 8
            a[:, :, 0] = np.minimum(b, 255)
            a[:, :, 2] = np.minimum(r, 255)
        except Exception as e:
            if not getattr(self, "_tint_warned", False):
                self._tint_warned = True
                print("[Holo] blue tint not applied:", e)

    def _feathered(self, img, r):
        """The frame with its edges faded to nothing, so the (not quite black)
        video background melts into the screen instead of showing as a box."""
        tw = max(2, int(round(r.width())))
        th = max(2, int(round(r.height())))
        if self._mask is None or self._mask.width() != tw or self._mask.height() != th:
            m = QImage(tw, th, QImage.Format.Format_ARGB32_Premultiplied)
            m.fill(0)
            mp = QPainter(m)
            mp.setRenderHint(QPainter.RenderHint.Antialiasing)
            mp.translate(tw / 2.0, th / 2.0)
            mp.scale(1.0, th / float(tw))
            g = QRadialGradient(0.0, 0.0, tw / 2.0)
            g.setColorAt(0.0, QColor(255, 255, 255, 255))
            g.setColorAt(self._FEATHER, QColor(255, 255, 255, 255))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            mp.setPen(Qt.PenStyle.NoPen)
            mp.setBrush(g)
            mp.drawRect(QRectF(-tw / 2.0, -tw / 2.0, float(tw), float(tw)))
            mp.end()
            self._mask = m
            self._buf = QImage(tw, th, QImage.Format.Format_ARGB32_Premultiplied)
        buf = self._buf
        buf.fill(0)
        bp = QPainter(buf)
        bp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        bp.drawImage(QRectF(0, 0, tw, th), img)
        bp.end()
        self._tint_blue(buf, tw, th)
        bp = QPainter(buf)
        bp.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        bp.drawImage(0, 0, self._mask)
        bp.end()
        return buf

    def paint(self, p: QPainter, rect: QRectF, active: bool, muted: bool):
        self._rect = QRectF(rect)
        clip = self.clip
        frozen = self._drag or time.time() < self._hold_until
        talk = self.talk
        talking = talk is not None and self._talking
        if not frozen:
            if talking:
                talk.play()
                clip.pause()
            else:
                clip.play()
                if talk is not None:
                    talk.pause()
        img = talk.img if (talking and talk.img is not None) else clip.img
        if frozen and self._bank:
            img = self._bank_image(int(round(self._fidx))) or img
            if self._drag:
                self._hold_until = 0.0
        if img is None:
            return
        iw, ih = img.width(), img.height()
        h = rect.height()
        w = h * iw / max(1, ih)
        if w > rect.width():
            w = rect.width()
            h = w * ih / max(1, iw)
        r = QRectF(rect.center().x() - w / 2.0, rect.center().y() - h / 2.0, w, h)

        # vertical tilt: follows the mouse while dragging, eases back when released
        now = time.time()
        dt = min(0.1, max(0.0, now - self._tilt_t))
        self._tilt_t = now
        if not self._drag and self._tilt != 0.0:
            self._tilt *= math.exp(-dt * TILT_RETURN)
            if abs(self._tilt) < 0.05:
                self._tilt = 0.0

        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setOpacity(0.45 if muted else 1.0)
        if self._tilt != 0.0:
            c = r.center()
            p.translate(c.x(), c.y() - self._tilt * 1.6)
            p.setTransform(QTransform().rotate(self._tilt, Qt.Axis.XAxis, 420.0), True)
            p.translate(-c.x(), -c.y())
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.save()
        p.resetTransform()
        _W = p.device().width(); _H = p.device().height()
        _s = max(_W / img.width(), _H / img.height())
        _w = int(img.width() * _s) + 1; _h = int(img.height() * _s) + 1
        _t = type(r)(); _t.setRect((_W - _w) // 2, (_H - _h) // 2, _w, _h)
        p.drawImage(_t, img)
        p.restore()
        # --- bordes suaves ---
        from PyQt6.QtGui import QLinearGradient, QColor, QBrush
        _W = p.device().width(); _H = p.device().height(); _F = 90
        _c0 = QColor(3, 11, 22, 255); _c1 = QColor(3, 11, 22, 0)
        for _g, _r in (((0, 0, _F, 0), (0, 0, _F, _H)), ((_W, 0, _W - _F, 0), (_W - _F, 0, _F, _H)), ((0, 0, 0, _F), (0, 0, _W, _F)), ((0, _H, 0, _H - _F), (0, _H - _F, _W, _F))):
            _gr = QLinearGradient(*_g); _gr.setColorAt(0, _c0); _gr.setColorAt(1, _c1)
            p.fillRect(*_r, QBrush(_gr))
        p.restore()
        p.setOpacity(1.0)
