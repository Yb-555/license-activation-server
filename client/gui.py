import ctypes
import customtkinter as ctk
from tkinter import messagebox
from PIL import Image, ImageTk
import threading
import time
import mss

from config import config, save_settings
from api_client import DoubaoClient
from stealth_drag_selector import StealthDragSelector
from utils import type_text_realistically, type_text_sendinput, set_pause, is_paused

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class SearchToolGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Five  v1.0")
        self.root.geometry("340x355")
        self.root.attributes("-topmost", True)
        self.opacity = config.WINDOW_OPACITY      # 当前窗口透明度
        self.root.attributes("-alpha", self.opacity)
        self.root.overrideredirect(True)  # 无边框浮动窗口

        self.client = None
        self.images = []          # 待分析的截图队列（支持多张）
        self.current_answer = ""
        self.question_type = ctk.StringVar(value=config.DEFAULT_QUESTION_TYPE)

        # 状态标志，避免重入/并发竞态
        self._capturing = False   # 区域截图选择器是否正在进行
        self._analyzing = False   # 是否正在分析
        self._settings_win = None # 设置窗口单例引用
        self._opacity_slider = None  # 设置窗口里的透明度滑块引用
        self._opacity_entry = None   # 设置窗口里的透明度输入框引用
        self._filling = False  # 是否正在自动输入中

        # 低检测拖拽选区器（DXcam，无全屏遮罩，pynput 全局鼠标）
        self.stealth_selector = StealthDragSelector(self.root)

        # 简洁/专注模式
        self.minimal_mode = False
        self.original_geometry = None
        self.result_color = config.RESULT_TEXT_COLOR  # 答案字体颜色
        self._active_key = None  # 简洁模式当前透明色键（随字体色取中性色，避免彩色描边）

        self._build_ui()
        self._make_draggable()
        self._make_resizable()
        self._init_api_client()

        # 初始提示
        self.result_text.insert(
            "0.0",
            f"按 {config.HOTKEY_SCREENSHOT} 截图（可多次截多张）→ 点「分析」获取答案"
        )

    def _build_ui(self):
        # 顶部标题栏
        self.title_frame = ctk.CTkFrame(self.root, height=32, fg_color="#1f1f1f")
        self.title_frame.pack(fill="x", padx=0, pady=0)
        title_frame = self.title_frame

        self.title_label = ctk.CTkLabel(
            title_frame,
            text="📸 Five  v1.0",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#00d4ff"
        )
        self.title_label.pack(side="left", padx=10)

        # 隐藏按钮
        hide_btn = ctk.CTkButton(
            title_frame, text="👁", width=28, height=24,
            command=self.hide_window, fg_color="transparent",
            hover_color="#333333", text_color="#aaaaaa"
        )
        hide_btn.pack(side="right", padx=4)

        # 设置按钮
        settings_btn = ctk.CTkButton(
            title_frame, text="⚙", width=28, height=24,
            command=self.open_settings, fg_color="transparent",
            hover_color="#333333", text_color="#aaaaaa"
        )
        settings_btn.pack(side="right", padx=0)

        # 关闭并删除（自卸载）按钮
        delete_btn = ctk.CTkButton(
            title_frame, text="🗑", width=28, height=24,
            command=self.close_and_delete, fg_color="transparent",
            hover_color="#552222", text_color="#ff6666"
        )
        delete_btn.pack(side="right", padx=0)

        # 简洁/专注模式按钮
        minimal_btn = ctk.CTkButton(
            title_frame, text="🔳", width=28, height=24,
            command=self.toggle_minimal_mode, fg_color="transparent",
            hover_color="#333333", text_color="#aaaaaa"
        )
        minimal_btn.pack(side="right", padx=0)

        # 题型选择
        self.type_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.type_frame.pack(fill="x", padx=8, pady=(6, 4))
        type_frame = self.type_frame

        ctk.CTkLabel(type_frame, text="题型：", font=ctk.CTkFont(size=11)).pack(side="left", padx=(4, 6))

        self.type_seg = ctk.CTkSegmentedButton(
            type_frame,
            values=["选择题", "填空题", "解答题"],
            variable=self.question_type,
            command=self._on_type_change,
            font=ctk.CTkFont(size=11),
            selected_color="#00aaff",
            unselected_color="#2b2b2b"
        )
        self.type_seg.pack(side="left", fill="x", expand=True)
        # 设置初始值
        type_map = {"choice": "选择题", "fill": "填空题", "solve": "解答题"}
        self.type_seg.set(type_map.get(config.DEFAULT_QUESTION_TYPE, "解答题"))

        # 截图 + 分析 按钮（并排）
        self.action_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.action_frame.pack(fill="x", padx=10, pady=6)
        action_frame = self.action_frame

        self.screenshot_btn = ctk.CTkButton(
            action_frame,
            text=f"📷 区域 ({config.HOTKEY_SCREENSHOT})",
            font=ctk.CTkFont(size=12, weight="bold"),
            height=38,
            command=self.capture_screenshot,
            fg_color="#00aa88",
            hover_color="#008866"
        )
        self.screenshot_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))

        self.fullscreen_btn = ctk.CTkButton(
            action_frame,
            text=f"🖥 整屏 ({config.HOTKEY_FULLSCREEN})",
            font=ctk.CTkFont(size=12, weight="bold"),
            height=38,
            command=self.capture_fullscreen,
            fg_color="#0099aa",
            hover_color="#007788"
        )
        self.fullscreen_btn.pack(side="left", fill="x", expand=True, padx=3)

        self.analyze_btn = ctk.CTkButton(
            action_frame,
            text=f"🔍 分析 ({config.HOTKEY_ANALYZE})",
            font=ctk.CTkFont(size=12, weight="bold"),
            height=38,
            command=self.analyze_all,
            fg_color="#0088cc",
            hover_color="#006699"
        )
        self.analyze_btn.pack(side="left", fill="x", expand=True, padx=(3, 0))

        # 队列状态提示
        self.count_label = ctk.CTkLabel(
            self.root, text="未添加截图",
            font=ctk.CTkFont(size=11), text_color="#88ccff"
        )
        self.count_label.pack(padx=10, pady=(0, 2))

        # 预览缩略图区域（显示最近一张）
        self.preview_label = ctk.CTkLabel(
            self.root, text="（截图预览）",
            width=300, height=60,
            fg_color="#2b2b2b", corner_radius=6
        )
        self.preview_label.pack(padx=10, pady=4)

        # 结果显示
        self.result_frame = ctk.CTkFrame(self.root)
        self.result_frame.pack(fill="both", expand=True, padx=8, pady=4)
        result_frame = self.result_frame

        self.result_label = ctk.CTkLabel(result_frame, text="答案结果：", font=ctk.CTkFont(size=11))
        self.result_label.pack(anchor="w", padx=6, pady=(2, 0))

        self.result_text = ctk.CTkTextbox(
            result_frame,
            height=85,
            font=ctk.CTkFont(size=13),
            wrap="word",
            text_color=self.result_color
        )
        self.result_text.pack(fill="both", expand=True, padx=6, pady=4)

        # 底部按钮栏
        self.btn_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.btn_frame.pack(fill="x", padx=8, pady=(0, 8))
        btn_frame = self.btn_frame

        ctk.CTkButton(
            btn_frame, text="📋 复制", width=70,
            command=self.copy_answer
        ).pack(side="left", padx=3)

        self.clear_btn = ctk.CTkButton(
            btn_frame, text=f"🗑 清空 ({config.HOTKEY_CLEAR})", width=85,
            command=self.clear_images,
            fg_color="#aa3333", hover_color="#882222"
        )
        self.clear_btn.pack(side="left", padx=3)

        self.fill_btn = ctk.CTkButton(
            btn_frame, text=f"⌨️ 填入 ({config.HOTKEY_FILL})", width=85,
            command=lambda: self.auto_fill_answer(),
            fg_color="#ff8800", hover_color="#cc6600"
        )
        self.fill_btn.pack(side="left", padx=3)

        # 底部提示
        self.hint_label = ctk.CTkLabel(
            self.root,
            text=f"💡 按下 {config.HOTKEY_HIDE} 隐藏本窗口",
            font=ctk.CTkFont(size=10),
            text_color="#777777"
        )
        self.hint_label.pack(pady=(0, 4))

        # 记录原始背景色/边框，供简洁模式退出时还原
        self._orig_root_fg = self.root.cget("fg_color")
        self._orig_frame_fg = self.result_frame.cget("fg_color")
        self._orig_text_fg = self.result_text.cget("fg_color")
        self._orig_text_border = self.result_text.cget("border_width")

        # 主区域组件的布局顺序与 pack 参数（供简洁模式隐藏/恢复时按序重排）
        self._main_layout = [
            (self.title_frame, dict(fill="x", padx=0, pady=0)),
            (self.type_frame, dict(fill="x", padx=8, pady=(6, 4))),
            (self.action_frame, dict(fill="x", padx=10, pady=6)),
            (self.count_label, dict(padx=10, pady=(0, 2))),
            (self.preview_label, dict(padx=10, pady=4)),
            (self.result_frame, dict(fill="both", expand=True, padx=8, pady=4)),
            (self.btn_frame, dict(fill="x", padx=8, pady=(0, 8))),
            (self.hint_label, dict(pady=(0, 4))),
        ]

    def _make_draggable(self):
        """使窗口可拖拽（仅限标题栏，避免误触答案框/按钮时移动窗口）"""
        def start_move(event):
            self.root.x = event.x_root
            self.root.y = event.y_root

        def do_move(event):
            dx = event.x_root - self.root.x
            dy = event.y_root - self.root.y
            new_x = self.root.winfo_x() + dx
            new_y = self.root.winfo_y() + dy
            self.root.geometry(f"+{new_x}+{new_y}")
            self.root.x = event.x_root
            self.root.y = event.y_root

        # 绑定标题栏 + 答案框外框（后者让简洁模式下也能拖动窗口；
        # 子控件有自己的 bindtags，点文本框/按钮不会触发这里）
        for widget in (self.title_frame, self.title_label, self.result_frame):
            widget.bind("<Button-1>", start_move)
            widget.bind("<B1-Motion>", do_move)

    def _make_resizable(self):
        """无边框窗口右下角加缩放手柄，可手动拖拽改变窗口大小"""
        self.root.resizable(True, True)

        grip = ctk.CTkLabel(
            self.root, text="◢", width=16, height=16,
            text_color="#888888", font=ctk.CTkFont(size=13),
            cursor="size_nw_se"
        )
        # 放在右下角空白处（底部按钮是左对齐的，右侧有空位）
        grip.place(relx=1.0, rely=1.0, x=-4, y=-4, anchor="se")

        def start_resize(event):
            self._rs_x = event.x_root
            self._rs_y = event.y_root
            self._rs_w = self.root.winfo_width()
            self._rs_h = self.root.winfo_height()
            return "break"   # 阻止冒泡到窗口拖拽（move）处理器

        def do_resize(event):
            new_w = max(300, self._rs_w + (event.x_root - self._rs_x))
            new_h = max(280, self._rs_h + (event.y_root - self._rs_y))
            self.root.geometry(f"{new_w}x{new_h}")
            return "break"

        grip.bind("<Button-1>", start_resize)
        grip.bind("<B1-Motion>", do_resize)

    def _init_api_client(self):
        try:
            if config.validate():
                self.client = DoubaoClient()
                print("✅ API Client 初始化成功")
            else:
                self.client = None
        except Exception as e:
            print(f"API 初始化失败: {e}")
            self.client = None

    def _on_type_change(self, value):
        """题型切换"""
        type_map = {"选择题": "choice", "填空题": "fill", "解答题": "solve"}
        self.question_type.set(type_map.get(value, "solve"))

    def capture_screenshot(self):
        """低检测拖拽选区截图（DXcam），结果通过回调加入待分析队列"""
        if not self.client:
            messagebox.showerror("错误", "API 未初始化，请检查 .env 配置后重启")
            return
        if self._capturing:   # 防止重复触发导致嵌套选择器
            return

        self._capturing = True
        self.screenshot_btn.configure(state="disabled", text="正在截图...")
        self.root.update()

        # 非阻塞：进入选区模式，松开鼠标/ESC 后通过 _on_stealth_done 回调
        self.stealth_selector.start_selection(on_done=self._on_stealth_done)

    def _on_stealth_done(self, image):
        """选区结束回调（主线程执行）。image 为 PIL 图或 None。"""
        self._capturing = False
        self.screenshot_btn.configure(
            state="normal", text=f"📷 区域 ({config.HOTKEY_SCREENSHOT})"
        )
        if image is None:
            return
        self.images.append(image)
        self._update_preview(image)
        self._update_count()

    def capture_fullscreen(self):
        """整屏截图：直接抓取整个主屏，不弹选择框、无需交互（后台运行）"""
        if not self.client:
            messagebox.showerror("错误", "API 未初始化，请检查 .env 配置后重启")
            return
        if self._capturing:   # 区域截图进行中时忽略，避免相互干扰
            return

        # 若本窗口当前可见，先临时隐藏，避免把浮窗自己拍进去
        was_visible = bool(self.root.winfo_viewable())
        if was_visible:
            self.root.withdraw()
            self.root.update()
            time.sleep(0.12)

        img = None
        try:
            with mss.mss() as sct:
                monitor = sct.monitors[1]   # 主显示器（[0] 是所有屏的合并范围）
                raw = sct.grab(monitor)
                img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
            print(f"[整屏截图] 尺寸: {img.size}")
        except Exception as e:
            print(f"[整屏截图失败] {e}")

        if was_visible:
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)

        if img is None:
            return

        self.images.append(img)
        self._update_preview(img)
        self._update_count()

    def analyze_all(self):
        """把队列里所有截图一起发给豆包分析"""
        if self._analyzing:   # 正在分析时忽略重复触发
            return
        if not self.images:
            messagebox.showinfo("提示", f"请先按 {config.HOTKEY_SCREENSHOT} 截图")
            return
        if not self.client:
            messagebox.showerror("错误", "API 未初始化，请检查 .env 配置后重启")
            return

        # 对当前队列拍快照，避免分析过程中被追加/清空影响
        snapshot = list(self.images)
        self._analyzing = True
        self.analyze_btn.configure(state="disabled", text="分析中...")

        # 后台线程分析
        threading.Thread(
            target=self._analyze_in_thread, args=(snapshot,), daemon=True
        ).start()

    def clear_images(self):
        """清空截图队列"""
        self.images = []
        self.preview_label.configure(image="", text="（截图预览）")
        self.preview_label.image = None
        self._update_count()
        self.result_text.delete("0.0", "end")
        self.result_text.insert("0.0", f"已清空，请按 {config.HOTKEY_SCREENSHOT} 重新截图...")

    def _update_count(self):
        """更新队列数量提示"""
        n = len(self.images)
        if n == 0:
            self.count_label.configure(text="未添加截图")
        else:
            self.count_label.configure(text=f"已添加 {n} 张，点击「分析」获取答案")

    def _analyze_in_thread(self, images):
        """后台分析（使用 after 保证线程安全）。images 为队列快照。"""
        # 先显示“正在分析”提示（主线程执行）
        self.root.after(0, self._show_analyzing_message)

        type_map = {"选择题": "choice", "填空题": "fill", "解答题": "solve"}
        q_type = type_map.get(self.type_seg.get(), "solve")

        try:
            print(f"[分析] 题型={q_type}，图片数={len(images)}，开始调用豆包 API...")
            answer = self.client.analyze_question(images, q_type)
            print(f"[分析] 成功，返回内容长度={len(answer)}")
            self.current_answer = answer
            # 在主线程更新结果
            self.root.after(0, lambda ans=answer: self._show_result(ans))
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[分析] 调用异常: {e}")
            self.root.after(0, lambda msg=str(e): self._show_error(msg))
        finally:
            # 无论成功失败都恢复按钮状态
            self.root.after(0, self._analysis_done)

    def _analysis_done(self):
        """分析结束后恢复「分析」按钮（主线程执行）"""
        self._analyzing = False
        self.analyze_btn.configure(
            state="normal", text=f"🔍 分析 ({config.HOTKEY_ANALYZE})"
        )

    def _show_analyzing_message(self):
        self.result_text.delete("0.0", "end")
        self.result_text.insert("0.0", "🤖 正在分析中...\n请稍候（通常 2-8 秒）")

    def _show_result(self, answer):
        self.result_text.delete("0.0", "end")
        self.result_text.insert("0.0", answer)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(answer)
        except:
            pass

    def _show_error(self, msg):
        self.result_text.delete("0.0", "end")
        self.result_text.insert("0.0", f"分析失败：{msg}")

    def _update_preview(self, img: Image.Image):
        """更新缩略图预览"""
        try:
            # 创建小缩略图
            thumb = img.copy()
            thumb.thumbnail((280, 55), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(thumb)
            self.preview_label.configure(image=photo, text="")
            self.preview_label.image = photo  # 保持引用
        except Exception as e:
            print(f"预览更新失败: {e}")

    def copy_answer(self):
        if self.current_answer:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.current_answer)
            messagebox.showinfo("已复制", "答案已复制到剪贴板")
        else:
            messagebox.showinfo("提示", "暂无答案")

    def auto_fill_answer(self):
        """自动填入（供外部调用或按钮）
        如果正在输入中，再按一次切换暂停/继续。
        如果不在输入中，开始新的自动输入。
        """
        if not self.current_answer:
            messagebox.showwarning("提示", "还没有答案，请先截图分析")
            return

        # 如果正在输入中，切换暂停/继续
        if self._filling:
            paused = is_paused()
            set_pause(not paused)
            if paused:
                self.result_text.delete("0.0", "end")
                self.result_text.insert("0.0", "▶️ 继续输入...")
                self.fill_btn.configure(text=f"⏸ 暂停 ({config.HOTKEY_FILL})", fg_color="#ffaa00")
            else:
                self.result_text.delete("0.0", "end")
                self.result_text.insert("0.0", "⏸ 已暂停，再按快捷键继续")
                self.fill_btn.configure(text=f"▶️ 继续 ({config.HOTKEY_FILL})", fg_color="#00aa88")
            return

        # 根据设置选择输入模式
        if config.HUMAN_INPUT_MODE == "true":
            target_func = type_text_sendinput
            kwargs = {"base_delay": 0.060}
        else:
            target_func = type_text_realistically
            kwargs = {}

        user32 = ctypes.windll.user32
        GW_HWNDPREV = 3
        five_hwnd = user32.GetForegroundWindow()
        target_hwnd = user32.GetWindow(five_hwnd, GW_HWNDPREV)
        if not target_hwnd:
            target_hwnd = user32.GetDesktopWindow()

        # 标记开始输入
        self._filling = True
        set_pause(False)  # 确保不处于暂停状态
        self.fill_btn.configure(text=f"⏸ 暂停 ({config.HOTKEY_FILL})", fg_color="#ffaa00")

        # 暂时取消置顶
        self.root.attributes("-topmost", False)
        self.root.update_idletasks()

        def _do_fill():
            try:
                time.sleep(0.08)
                user32.SetForegroundWindow(target_hwnd)
                time.sleep(0.12)
                target_func(self.current_answer, **kwargs)
            except Exception as e:
                import traceback
                traceback.print_exc()
                print(f"[填入失败] {e}")
            finally:
                self._filling = False
                set_pause(False)
                self.root.after(200, self._restore_after_fill)

        threading.Thread(target=_do_fill, daemon=True).start()

    def _restore_after_fill(self):
        """填入完成后恢复窗口置顶（主线程执行）"""
        try:
            self.root.attributes("-topmost", True)
            self.root.lift()
            self.fill_btn.configure(text=f"⌨️ 填入 ({config.HOTKEY_FILL})", fg_color="#ff8800")
        except Exception:
            pass

    @staticmethod
    def _is_valid_hotkey(s: str) -> bool:
        """快捷键只需非空且不含空格（F1–F12、<ctrl>+x、m+u 等均可）"""
        s = s.strip()
        return bool(s) and " " not in s

    def open_settings(self):
        """打开快捷键设置面板"""
        # 单例：已打开则前置，不重复创建
        if self._settings_win is not None and self._settings_win.winfo_exists():
            self._settings_win.lift()
            self._settings_win.focus_force()
            return

        win = ctk.CTkToplevel(self.root)
        self._settings_win = win
        win.title("设置")
        win.geometry("340x720")
        win.attributes("-topmost", True)
        win.after(50, win.lift)
        win.after(120, win.focus_force)

        def _on_close():
            self._opacity_slider = None
            self._opacity_entry = None
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", _on_close)

        ctk.CTkLabel(
            win, text="快捷键设置",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(pady=(12, 6))

        # (显示名, config 属性名)
        fields = [
            ("区域截图", "HOTKEY_SCREENSHOT"),
            ("整屏截图", "HOTKEY_FULLSCREEN"),
            ("分析答案", "HOTKEY_ANALYZE"),
            ("填入答案", "HOTKEY_FILL"),
            ("清空队列", "HOTKEY_CLEAR"),
            ("隐藏/显示", "HOTKEY_HIDE"),
            ("降低不透明", "HOTKEY_OPACITY_DOWN"),
            ("提高不透明", "HOTKEY_OPACITY_UP"),
            ("简洁模式", "HOTKEY_MINIMAL"),
        ]
        entries = {}
        for label, attr in fields:
            row = ctk.CTkFrame(win, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=3)
            ctk.CTkLabel(row, text=label, width=80, anchor="w").pack(side="left")
            entry = ctk.CTkEntry(row, width=140)
            entry.insert(0, getattr(config, attr, ""))
            entry.pack(side="left")
            entries[attr] = entry

        ctk.CTkLabel(
            win, text="支持 F1–F12、<ctrl>+<shift>+s、或 m+u 这类组合",
            font=ctk.CTkFont(size=10), text_color="#888888"
        ).pack(pady=(6, 2))

        # ── 人类输入模式开关 ──
        ctk.CTkLabel(
            win, text="输入模式", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(pady=(10, 2))

        human_input_frame = ctk.CTkFrame(win, fg_color="transparent")
        human_input_frame.pack(fill="x", padx=16, pady=(0, 4))

        human_input_var = ctk.BooleanVar(value=(config.HUMAN_INPUT_MODE == "true"))
        human_input_switch = ctk.CTkSwitch(
            human_input_frame,
            text="人类输入模式（推荐反作弊平台）",
            variable=human_input_var,
            font=ctk.CTkFont(size=11),
            switch_width=40
        )
        human_input_switch.pack(side="left")

        ctk.CTkLabel(
            win,
            text="开启：SendInput 拟人输入（模拟打字节奏/随机停顿/小概率纠错）\n关闭：快速输入（pynput 直接填入，适合普通平台）",
            font=ctk.CTkFont(size=10), text_color="#888888",
            justify="left", wraplength=300
        ).pack(padx=16, pady=(0, 6))

        # 窗口透明度滑块
        ctk.CTkLabel(
            win, text="窗口透明度", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(pady=(10, 2))
        op_row = ctk.CTkFrame(win, fg_color="transparent")
        op_row.pack(fill="x", padx=16)
        slider = ctk.CTkSlider(
            op_row, from_=0.01, to=1.0, number_of_steps=99,
            command=lambda v: self.set_opacity(v)
        )
        slider.set(self.opacity)
        slider.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._opacity_slider = slider
        # 可手动输入百分比（1~100）
        self._opacity_entry = ctk.CTkEntry(op_row, width=40, justify="center")
        self._opacity_entry.insert(0, str(int(round(self.opacity * 100))))
        self._opacity_entry.pack(side="left")
        ctk.CTkLabel(op_row, text="%").pack(side="left", padx=(2, 0))

        def _apply_entry(event=None):
            try:
                pct = int(float(self._opacity_entry.get()))
            except Exception:
                pct = int(round(self.opacity * 100))
            pct = max(1, min(100, pct))
            self.set_opacity(pct / 100.0)
        self._opacity_entry.bind("<Return>", _apply_entry)
        self._opacity_entry.bind("<FocusOut>", _apply_entry)

        ctk.CTkLabel(
            win, text="可拖滑块 / 直接输数字(1~100) / 快捷键 0+- 变透明、0+= 变实",
            font=ctk.CTkFont(size=10), text_color="#888888"
        ).pack(pady=(2, 2))

        # ── 答案字体颜色 ──
        ctk.CTkLabel(
            win, text="答案字体颜色", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(pady=(10, 2))
        color_row = ctk.CTkFrame(win, fg_color="transparent")
        color_row.pack(fill="x", padx=16)
        color_var = ctk.StringVar(value=self.result_color)
        ctk.CTkSegmentedButton(
            color_row,
            values=["white", "black"],
            variable=color_var,
            command=self._change_result_color
        ).pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            win, text="简洁模式（专注）：标题栏 🔳 或快捷键 "
                      f"{config.HOTKEY_MINIMAL} 切换，只显示答案框",
            font=ctk.CTkFont(size=10), text_color="#888888",
            justify="left", wraplength=300
        ).pack(padx=16, pady=(4, 2))

        def save():
            updates = {attr: e.get().strip() for attr, e in entries.items()}
            # 校验：非空
            if any(not v for v in updates.values()):
                messagebox.showwarning("提示", "快捷键不能为空", parent=win)
                return
            # 校验：不含空格（空格会让 pynput 解析失败）
            bad = [v for v in updates.values() if not self._is_valid_hotkey(v)]
            if bad:
                messagebox.showwarning(
                    "提示",
                    f"快捷键不能包含空格：{', '.join(bad)}",
                    parent=win
                )
                return
            # 校验：无重复
            vals = [v.lower() for v in updates.values()]
            if len(set(vals)) != len(vals):
                messagebox.showwarning("提示", "快捷键有重复，请检查", parent=win)
                return
            # 一并保存当前透明度
            updates["WINDOW_OPACITY"] = str(self.opacity)
            # 保存输入模式
            updates["HUMAN_INPUT_MODE"] = "true" if human_input_var.get() else "false"
            # 保存答案字体颜色
            updates["RESULT_TEXT_COLOR"] = self.result_color
            try:
                save_settings(updates)                 # 写回 .env + 更新内存 config
                if getattr(self, "hotkey_manager", None):
                    self.hotkey_manager.reload()        # 热重载全局热键
                # 刷新界面上引用了快捷键的文字
                self.hint_label.configure(text=f"💡 按下 {config.HOTKEY_HIDE} 隐藏本窗口")
                self.screenshot_btn.configure(text=f"📷 区域 ({config.HOTKEY_SCREENSHOT})")
                self.fullscreen_btn.configure(text=f"🖥 整屏 ({config.HOTKEY_FULLSCREEN})")
                self.analyze_btn.configure(text=f"🔍 分析 ({config.HOTKEY_ANALYZE})")
                self.clear_btn.configure(text=f"🗑 清空 ({config.HOTKEY_CLEAR})")
                self.fill_btn.configure(text=f"⌨️ 填入 ({config.HOTKEY_FILL})")
                messagebox.showinfo("已保存", "设置已更新并立即生效", parent=win)
                self._opacity_slider = None
                self._opacity_entry = None
                win.destroy()
            except Exception as e:
                messagebox.showerror("保存失败", str(e), parent=win)

        ctk.CTkButton(
            win, text="保存并应用", command=save,
            fg_color="#00aa88", hover_color="#008866", height=34
        ).pack(pady=12)

    def close_and_delete(self):
        """关闭并彻底删除本程序（自卸载）。强确认两次后执行。"""
        if not messagebox.askyesno(
            "⚠️ 危险操作",
            "确定要关闭并彻底删除本程序吗？\n\n"
            "程序文件及其所在文件夹将被永久删除，无法恢复！",
            icon="warning", default="no"
        ):
            return
        if not messagebox.askyesno(
            "再次确认",
            "真的要删除吗？此操作不可撤销。",
            icon="warning", default="no"
        ):
            return
        self._self_destruct()

    def _self_destruct(self):
        """生成临时 bat 延时删除 exe/文件夹/自身，然后立即退出程序。"""
        import sys
        import os
        import subprocess
        import tempfile

        # 仅打包后的 exe 生效，开发模式下不真删（否则会删掉源码）
        if not getattr(sys, "frozen", False):
            messagebox.showinfo("提示", "自删除仅在打包后的 exe 中生效，开发模式下不执行。")
            return

        exe = sys.executable
        folder = os.path.dirname(exe)
        appdata = os.path.join(os.environ.get("APPDATA", ""), "DoubaoSearchTool")

        # 防误删：exe 若位于桌面/下载/文档/用户目录/系统目录/盘根，只删 exe，不删整个文件夹
        folder_norm = os.path.normcase(os.path.normpath(folder))
        protected = set()
        home = os.environ.get("USERPROFILE", "")
        for p in (home, os.environ.get("SystemRoot"), os.environ.get("ProgramFiles"),
                  os.environ.get("ProgramFiles(x86)"), os.environ.get("windir")):
            if p:
                protected.add(os.path.normcase(os.path.normpath(p)))
        for sub in ("Desktop", "Downloads", "Documents", "桌面", "下载", "文档"):
            if home:
                protected.add(os.path.normcase(os.path.normpath(os.path.join(home, sub))))
        drive = os.path.splitdrive(folder_norm)[0] + os.sep
        protected.add(os.path.normcase(os.path.normpath(drive)))
        delete_folder = folder_norm not in protected

        # bat 正文全为 ASCII，中文路径(如 C:\Users\一白\...)通过参数 %1 %2 %3 传入，
        # 参数经 Windows Unicode 接口传递，不受 bat 文件编码/码页影响。
        #   %1=exe  %2=待删目标(文件夹或 .env)  %3=appdata 目录  %4=DIR/FILE 标志
        flag = "DIR" if delete_folder else "FILE"
        target2 = folder if delete_folder else os.path.join(folder, ".env")

        bat = os.path.join(tempfile.gettempdir(), "uninstall_five.bat")
        content = (
            "@echo off\r\n"
            "set /a n=0\r\n"
            ":wait\r\n"
            "set /a n+=1\r\n"
            "timeout /t 1 /nobreak >nul\r\n"
            'del /f /q "%~1" 2>nul\r\n'
            'if exist "%~1" if %n% lss 15 goto wait\r\n'
            'if /i "%~4"=="DIR" (rd /s /q "%~2" 2>nul) else (del /f /q "%~2" 2>nul)\r\n'
            'rd /s /q "%~3" 2>nul\r\n'
            'del /f /q "%~f0"\r\n'
        )
        try:
            with open(bat, "w", encoding="ascii") as f:
                f.write(content)
        except Exception as e:
            messagebox.showerror("删除失败", f"无法创建清理脚本：{e}")
            return

        # 后台、无窗口、脱离父进程启动清理脚本；路径作为参数传入
        DETACHED_PROCESS = 0x00000008
        CREATE_NO_WINDOW = 0x08000000
        try:
            subprocess.Popen(
                ["cmd", "/c", bat, exe, target2, appdata, flag],
                creationflags=DETACHED_PROCESS | CREATE_NO_WINDOW,
                close_fds=True,
            )
        except Exception as e:
            messagebox.showerror("删除失败", f"无法启动清理脚本：{e}")
            return

        # 立即退出，释放 exe 占用，让 bat 得以删除
        try:
            if getattr(self, "hotkey_manager", None):
                self.hotkey_manager.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)

    def _apply_opacity(self):
        try:
            self.root.attributes("-alpha", self.opacity)
        except Exception:
            pass
        # 若设置窗口开着，同步滑块与输入框
        if self._opacity_slider is not None:
            try:
                self._opacity_slider.set(self.opacity)
                pct = int(round(self.opacity * 100))
                self._opacity_entry.delete(0, "end")
                self._opacity_entry.insert(0, str(pct))
            except Exception:
                pass

    def set_opacity(self, value):
        """设置透明度（0.01~1.0，即 1%~100%）"""
        self.opacity = max(0.01, min(1.0, round(float(value), 2)))
        self._apply_opacity()

    def adjust_opacity(self, delta):
        self.set_opacity(self.opacity + delta)

    def increase_opacity(self):
        """更不透明（快捷键 0+=）"""
        self.adjust_opacity(+0.05)

    def decrease_opacity(self):
        """更透明（快捷键 0+-）"""
        self.adjust_opacity(-0.05)

    def toggle_minimal_mode(self):
        """切换简洁/专注模式（只显示答案框 ⇄ 完整界面）"""
        if self.minimal_mode:
            self._exit_minimal()
        else:
            self._enter_minimal()

    def _enter_minimal(self):
        self.original_geometry = self.root.geometry()
        # 隐藏除答案框外的所有主区域组件
        for w, _kw in self._main_layout:
            if w is not self.result_frame:
                w.pack_forget()
        # 答案框内的“答案结果：”标签也隐藏，只留文本
        try:
            self.result_label.pack_forget()
        except Exception:
            pass
        # 背景纯透明：用与字体同系的中性色作透明色键，避免彩色描边
        #   白字→近黑键（边缘是白↔黑的灰过渡）；黑字→近白键（边缘是黑↔白的灰过渡）
        key = "#fefefe" if str(self.result_color).lower() == "black" else "#010101"
        self._active_key = key
        try:
            self.root.configure(fg_color=key)
            self.result_frame.configure(fg_color=key)
            self.result_text.configure(fg_color=key, border_width=0)
            self.root.wm_attributes("-transparentcolor", key)
        except Exception as e:
            print(f"[简洁模式] 透明背景设置失败: {e}")

        # 窗口缩小（保留当前宽度，高度收紧）
        w_cur = max(260, self.root.winfo_width())
        self.root.geometry(f"{w_cur}x150")
        self.minimal_mode = True
        print("[简洁模式] 已切换为只显示答案")

    def _exit_minimal(self):
        # 取消透明色键并还原背景色
        try:
            self.root.wm_attributes("-transparentcolor", "")
        except Exception:
            pass
        try:
            self.root.configure(fg_color=self._orig_root_fg)
            self.result_frame.configure(fg_color=self._orig_frame_fg)
            self.result_text.configure(fg_color=self._orig_text_fg,
                                       border_width=self._orig_text_border)
        except Exception:
            pass

        # 恢复答案框内的标签（放回文本框之前）
        try:
            self.result_label.pack(anchor="w", padx=6, pady=(2, 0), before=self.result_text)
        except Exception:
            self.result_label.pack(anchor="w", padx=6, pady=(2, 0))
        # 全部 forget 后按原顺序重排，保证布局正确
        for w, _kw in self._main_layout:
            w.pack_forget()
        for w, kw in self._main_layout:
            w.pack(**kw)
        if self.original_geometry:
            self.root.geometry(self.original_geometry)
        self.minimal_mode = False
        print("[简洁模式] 已恢复完整界面")

    def _change_result_color(self, color):
        """切换答案字体颜色（white / black），实时生效"""
        self.result_color = color
        try:
            self.result_text.configure(text_color=color)
        except Exception:
            pass

    def hide_window(self):
        """隐藏窗口"""
        self.root.withdraw()

    def show_window(self):
        """显示并置顶"""
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.focus_force()

    def set_answer(self, answer: str):
        """外部设置答案（供热键模块使用）"""
        self.current_answer = answer
        self.result_text.delete("0.0", "end")
        self.result_text.insert("0.0", answer)