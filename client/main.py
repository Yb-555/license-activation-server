import sys
import os

# 打包成 --windowed 的 exe 时没有控制台：stdout/stderr 可能为 None，
# stdin 被替换成访问即报错的对象。先兜底，避免任何 print() 崩溃。
def _ensure_std_streams():
    _devnull = None
    for name in ("stdout", "stderr", "stdin"):
        stream = getattr(sys, name, None)
        ok = False
        try:
            ok = stream is not None and stream.fileno() >= 0
        except Exception:
            ok = False
        if not ok:
            mode = "r" if name == "stdin" else "w"
            if _devnull is None or name == "stdin":
                _devnull = open(os.devnull, mode, encoding="utf-8", errors="ignore")
            setattr(sys, name, _devnull)
    # 把可用的 stdout/stderr 重配成 UTF-8，避免在 GBK 控制台打印 emoji 时崩溃
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

_ensure_std_streams()

import threading
import customtkinter as ctk

from gui import SearchToolGUI
from hotkey import HotkeyManager
from tray import SystemTray
from config import config

def main():
    print("=" * 50)
    print("🚀 Five 启动中...")
    print("=" * 50)

    # 授权激活（在线校验，未激活则弹激活框）
    import license_client
    import activation
    if not license_client.ensure_activated():
        if not activation.run_activation_dialog():
            print("未激活，程序退出")
            sys.exit(0)

    # 检查配置
    if not config.validate():
        # 无控制台环境下用弹窗提示，绝不调用 input()
        try:
            from tkinter import messagebox
            r = ctk.CTk()
            r.withdraw()
            messagebox.showerror(
                "配置错误",
                "未找到有效的 DOUBAO_API_KEY。\n\n"
                "请在程序所在目录创建/编辑 .env 文件，\n"
                "填入你的火山引擎 API Key 后重新运行。"
            )
            r.destroy()
        except Exception:
            pass
        sys.exit(1)

    # 创建主窗口
    root = ctk.CTk()
    app = SearchToolGUI(root)

    # 启动全局热键（后台线程）
    hotkey_manager = HotkeyManager(app)
    app.hotkey_manager = hotkey_manager   # 供设置面板热重载快捷键
    hotkey_thread = threading.Thread(target=hotkey_manager.start, daemon=True)
    hotkey_thread.start()

    # 启动系统托盘（后台）
    tray = SystemTray(app)
    tray_thread = threading.Thread(target=tray.run, daemon=True)
    tray_thread.start()

    # 窗口关闭时清理
    def on_closing():
        try:
            hotkey_manager.stop()
            tray.stop()
        except:
            pass
        root.destroy()
        print("程序已退出")

    root.protocol("WM_DELETE_WINDOW", on_closing)

    # 初始位置（屏幕右上角）
    root.update_idletasks()
    screen_width = root.winfo_screenwidth()
    root.geometry(f"+{screen_width - 360}+30")

    print("✅ 程序已启动！快捷键（可在 ⚙ 设置面板修改）：")
    print(f"   {config.HOTKEY_SCREENSHOT} 区域截图   {config.HOTKEY_FULLSCREEN} 整屏截图")
    print(f"   {config.HOTKEY_ANALYZE} 分析答案   {config.HOTKEY_FILL} 填入答案")
    print(f"   {config.HOTKEY_CLEAR} 清空队列   {config.HOTKEY_HIDE} 隐藏/显示")
    print("=" * 50)

    root.mainloop()

if __name__ == "__main__":
    main()