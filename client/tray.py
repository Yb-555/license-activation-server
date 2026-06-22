import pystray
from PIL import Image, ImageDraw
from pathlib import Path

from config import BASE_DIR, BUNDLE_DIR

TRAY_TITLE = "NVIDIA"   # 托盘悬停标题
ICON_FILE = "123.ico"


def create_icon_image():
    """找不到 123.ico 时的兜底图标"""
    img = Image.new('RGB', (64, 64), color=(30, 30, 30))
    draw = ImageDraw.Draw(img)
    draw.ellipse([8, 8, 56, 48], outline=(0, 200, 255), width=3)
    draw.rectangle([20, 20, 44, 40], fill=(0, 180, 230))
    draw.ellipse([26, 24, 38, 36], fill=(30, 30, 30))
    return img


def load_icon_image():
    """优先加载 123.ico（打包内嵌目录 / exe 同级 / 当前目录），失败用兜底图。"""
    for d in (BUNDLE_DIR, BASE_DIR, Path(".")):
        p = Path(d) / ICON_FILE
        try:
            if p.exists():
                return Image.open(str(p))
        except Exception:
            pass
    return create_icon_image()


class SystemTray:
    def __init__(self, gui):
        self.gui = gui
        self.icon = None

    def create_menu(self):
        return pystray.Menu(
            pystray.MenuItem("退出程序", self._quit)
        )

    def _quit(self, icon, item):
        icon.stop()
        self.gui.root.after(0, self.gui.root.destroy)

    def run(self):
        """在后台线程运行托盘"""
        self.icon = pystray.Icon(
            TRAY_TITLE,
            load_icon_image(),
            TRAY_TITLE,
            menu=self.create_menu()
        )
        self.icon.run_detached()  # 非阻塞

    def stop(self):
        if self.icon:
            self.icon.stop()
