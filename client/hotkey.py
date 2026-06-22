import threading
from pynput import keyboard
from config import config

class HotkeyManager:
    def __init__(self, gui_instance):
        self.gui = gui_instance
        self.listener = None
        self.is_hidden = False
        self._build_hotkeys()

    def _build_hotkeys(self):
        """从 config 读取当前快捷键映射"""
        self.hotkeys = {
            config.HOTKEY_SCREENSHOT: self._on_screenshot,
            config.HOTKEY_FULLSCREEN: self._on_fullscreen,
            config.HOTKEY_ANALYZE: self._on_analyze,
            config.HOTKEY_FILL: self._on_fill,
            config.HOTKEY_HIDE: self._on_hide_toggle,
            config.HOTKEY_CLEAR: self._on_clear,
            config.HOTKEY_OPACITY_DOWN: self._on_opacity_down,
            config.HOTKEY_OPACITY_UP: self._on_opacity_up,
            config.HOTKEY_MINIMAL: self._on_toggle_minimal,
        }

    def _on_screenshot(self):
        """区域截图（加入队列）"""
        if hasattr(self.gui, 'capture_screenshot'):
            # 在主线程安全调用
            self.gui.root.after(0, self.gui.capture_screenshot)

    def _on_fullscreen(self):
        """整屏截图（后台，无需界面交互）"""
        if hasattr(self.gui, 'capture_fullscreen'):
            self.gui.root.after(0, self.gui.capture_fullscreen)

    def _on_analyze(self):
        """分析队列里的所有截图"""
        if hasattr(self.gui, 'analyze_all'):
            self.gui.root.after(0, self.gui.analyze_all)

    def _on_clear(self):
        """清空截图队列"""
        if hasattr(self.gui, 'clear_images'):
            self.gui.root.after(0, self.gui.clear_images)

    def _on_opacity_down(self):
        """降低窗口透明度（更透明）"""
        if hasattr(self.gui, 'decrease_opacity'):
            self.gui.root.after(0, self.gui.decrease_opacity)

    def _on_opacity_up(self):
        """提高窗口透明度（更不透明）"""
        if hasattr(self.gui, 'increase_opacity'):
            self.gui.root.after(0, self.gui.increase_opacity)

    def _on_toggle_minimal(self):
        """切换简洁/专注模式"""
        if hasattr(self.gui, 'toggle_minimal_mode'):
            self.gui.root.after(0, self.gui.toggle_minimal_mode)

    def _on_fill(self):
        """F9 自动填入"""
        if hasattr(self.gui, 'auto_fill_answer'):
            self.gui.root.after(0, self.gui.auto_fill_answer)

    def _on_hide_toggle(self):
        """F10 隐藏/显示切换"""
        if self.is_hidden:
            self.gui.root.after(0, self.gui.show_window)
            self.is_hidden = False
        else:
            self.gui.root.after(0, self.gui.hide_window)
            self.is_hidden = True

    def start(self):
        """启动全局热键监听（后台线程）"""
        hotkey_map = {}
        for key_str, callback in self.hotkeys.items():
            key_str = key_str.strip().lower()
            # 将 F8, F9 转换为 pynput GlobalHotKeys 能识别的格式 <f8>
            if key_str.startswith('f') and key_str[1:].isdigit():
                hotkey_str = f'<{key_str}>'
            else:
                # 支持用户自定义 <ctrl>+h 这种格式
                hotkey_str = key_str
            hotkey_map[hotkey_str] = callback

        if not hotkey_map:
            print("⚠️ 没有有效热键")
            return

        try:
            self.listener = keyboard.GlobalHotKeys(hotkey_map)
            self.listener.start()
            print(f"✅ 全局热键已启动: {list(hotkey_map.keys())}")
        except Exception as e:
            print(f"❌ 热键启动失败: {e}")
            print("提示：尝试以管理员身份运行，或把快捷键改成 Ctrl+组合键（如 <ctrl>+<shift>+s）")

    def stop(self):
        if self.listener:
            self.listener.stop()
            self.listener = None

    def reload(self):
        """重新读取 config 中的快捷键并重启监听（设置面板保存后调用）"""
        self.stop()
        self._build_hotkeys()
        self.start()