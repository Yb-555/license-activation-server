"""极致隐蔽版 V2：不使用全屏遮罩（避免屏幕变暗/触发专注助手）。

- pynput 全局鼠标监听获取拖拽起止点（左键按下→拖动→松开）。
- 拖拽时仅创建一个「贴合选区大小」的小窗口，用透明色键只显示一圈极细绿框，
  内部全透明、不遮挡、不变暗。
- 松开后先销毁小窗口再截图（不拍进绿框）。
- DXcam(numpy 后端) 优先，失败/无帧回退 mss。
- 右键 = 取消。
- 结果通过 on_done(image) 回调返回（取消为 None）。

线程安全：pynput 回调在监听线程，所有 Tkinter 操作与截图都通过 root.after(0,...)
回到主线程执行（Tk 非线程安全）。
"""
import tkinter as tk
import time
import random
import ctypes
from PIL import Image
from pynput import mouse

try:
    import dxcam
except Exception:
    dxcam = None

RECT_KEY = "#010203"      # 透明色键：小窗口内部抠掉，只留边框
RECT_OUTLINE = "#808080"  # 选框颜色：低调中性灰，不显眼（勿与 RECT_KEY 相同，否则会被抠透明）


class StealthDragSelector:
    """按快捷键 + 全局鼠标拖拽选区（无全屏遮罩，低检测）。"""

    def __init__(self, root=None):
        self.root = root           # 主线程 Tk 根，用于 after 调度
        self.cam = None
        self.image = None
        self.start_pos = None
        self.overlay = None
        self.canvas = None
        self.mouse_listener = None
        self.on_done = None
        self.active = False
        self._dragging = False

    def set_root(self, root):
        self.root = root

    def _init_dxcam(self):
        if self.cam is None and dxcam is not None:
            try:
                self.cam = dxcam.create(processor_backend="numpy", output_color="RGB")
            except Exception as e:
                print(f"[DXcam 初始化失败] {e}")
                self.cam = None

    def start_selection(self, on_done=None):
        """进入选区模式。on_done(image) 结束时回调（取消为 None）。"""
        if self.active:
            return
        self.active = True
        self.on_done = on_done
        self.start_pos = None
        self.image = None
        self._dragging = False
        self.mouse_listener = mouse.Listener(on_click=self._on_click, on_move=self._on_move)
        self.mouse_listener.start()

    # ── pynput 监听线程回调：只记录 + 调度到主线程 ──
    def _schedule(self, fn):
        if self.root is not None:
            try:
                self.root.after(0, fn)
            except Exception:
                pass

    def _on_click(self, x, y, button, pressed):
        if not self.active:
            return False  # 已结束则停止监听
        if button == mouse.Button.right and pressed:
            self._schedule(self._cancel)      # 右键取消
            return
        if button != mouse.Button.left:
            return
        if pressed:
            self.start_pos = (x, y)
            self._dragging = True
            self._schedule(lambda: self._create_overlay(x, y))
        else:
            if self.start_pos:
                sx, sy = self.start_pos
                self._dragging = False
                self._schedule(lambda: self._on_release_main(sx, sy, x, y))
            else:
                self._schedule(self._cancel)

    def _on_move(self, x, y):
        if self.active and self._dragging and self.start_pos:
            self._schedule(lambda: self._update_rectangle(x, y))

    # ── 主线程：UI 操作 ──
    def _create_overlay(self, x, y):
        if self.overlay is not None:
            return
        self.overlay = tk.Toplevel()
        self.overlay.overrideredirect(True)
        self.overlay.attributes('-topmost', True)
        self.overlay.configure(bg=RECT_KEY)
        try:
            self.overlay.attributes('-transparentcolor', RECT_KEY)  # 内部透明，仅留边框
        except Exception:
            pass
        self.overlay.geometry(f"1x1+{x}+{y}")
        try:  # 工具窗口样式，降低特征 + 不进任务栏
            hwnd = self.overlay.winfo_id()
            st = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, st | 0x80)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.overlay, highlightthickness=0, bg=RECT_KEY)
        self.canvas.pack(fill=tk.BOTH, expand=True)

    def _update_rectangle(self, cx, cy):
        if not self.overlay or not self.canvas or not self.start_pos:
            return
        x1, y1 = self.start_pos
        w = max(1, abs(cx - x1))
        h = max(1, abs(cy - y1))
        x = min(x1, cx)
        y = min(y1, cy)
        try:
            self.overlay.geometry(f"{w}x{h}+{x}+{y}")
            self.canvas.delete("all")
            self.canvas.create_rectangle(0, 0, w - 1, h - 1, outline=RECT_OUTLINE,
                                         width=1, dash=(3, 3))
        except Exception:
            pass

    def _destroy_overlay(self):
        if self.overlay is not None:
            try:
                self.overlay.destroy()
            except Exception:
                pass
        self.overlay = None
        self.canvas = None

    def _on_release_main(self, sx, sy, ex, ey):
        # 先销毁绿框窗口，避免拍进截图
        self._destroy_overlay()
        x1, y1 = min(sx, ex), min(sy, ey)
        x2, y2 = max(sx, ex), max(sy, ey)
        if abs(x2 - x1) < 20 or abs(y2 - y1) < 20:
            print("选择区域太小，已取消")
            self._cancel()
            return
        self._stop_listener()
        # 确保绿框窗口已从屏幕消失，再截图
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        time.sleep(random.uniform(0.08, 0.18))  # 随机延迟
        img = self._capture(x1, y1, x2, y2)
        self.image = img
        self._finish(img)

    def _finish(self, img):
        cb = self.on_done
        self._reset()
        if cb:
            try:
                cb(img)
            except Exception as e:
                print(f"[选区回调失败] {e}")

    def _cancel(self):
        self._destroy_overlay()
        self._stop_listener()
        cb = self.on_done
        self._reset()
        if cb:
            try:
                cb(None)
            except Exception:
                pass

    def _reset(self):
        self.start_pos = None
        self._dragging = False
        self.active = False
        self.on_done = None

    def _stop_listener(self):
        if self.mouse_listener is not None:
            try:
                self.mouse_listener.stop()
            except Exception:
                pass
            self.mouse_listener = None

    # ── 截图 ──
    def _capture(self, x1, y1, x2, y2):
        region = (int(x1), int(y1), int(x2), int(y2))  # (left, top, right, bottom)
        img = None
        self._init_dxcam()
        if self.cam is not None:
            try:
                for _ in range(15):
                    frame = self.cam.grab(region=region)
                    if frame is not None:
                        img = Image.fromarray(frame)
                        print(f"[DXcam 截图成功] {img.size}")
                        break
                    time.sleep(0.02)
            except Exception as e:
                print(f"[DXcam 捕获失败] {e}")
        if img is None:
            img = self._mss_capture(x1, y1, x2, y2)
        return img

    def _mss_capture(self, x1, y1, x2, y2):
        try:
            import mss
            with mss.mss() as sct:
                mon = {"left": int(x1), "top": int(y1),
                       "width": int(x2 - x1), "height": int(y2 - y1)}
                raw = sct.grab(mon)
                img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
                print(f"[mss 兜底成功] {img.size}")
                return img
        except Exception as e:
            print(f"[mss 兜底失败] {e}")
            return None
