"""激活窗口（启动前显示，独立 CTk 根窗口）。"""
import customtkinter as ctk
from tkinter import messagebox
import threading

import license_client

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def run_activation_dialog() -> bool:
    """弹出激活窗口。返回 True=激活成功可继续，False=用户关闭/未激活。"""
    state = {"ok": False}
    win = ctk.CTk()
    win.title("Five")
    win.geometry("420x300")
    win.attributes("-topmost", True)
    # 工具窗口：Windows 下不在任务栏显示（保留标题栏/关闭按钮）
    try:
        win.wm_attributes("-toolwindow", True)
    except Exception:
        pass

    ctk.CTkLabel(
        win, text="🔒 Five 激活", font=ctk.CTkFont(size=18, weight="bold")
    ).pack(pady=(18, 4))
    ctk.CTkLabel(
        win, text="请输入验证码激活本机（每个验证码仅能绑定一台电脑）",
        font=ctk.CTkFont(size=11), text_color="#aaaaaa"
    ).pack(pady=(0, 10))

    # 机器码（只读，便于用户反馈/对照）
    machine = license_client.get_machine_code()
    mrow = ctk.CTkFrame(win, fg_color="transparent")
    mrow.pack(fill="x", padx=24)
    ctk.CTkLabel(mrow, text="本机机器码：", font=ctk.CTkFont(size=11)).pack(side="left")
    ctk.CTkLabel(
        mrow, text=machine, font=ctk.CTkFont(size=11, weight="bold"),
        text_color="#00d4ff"
    ).pack(side="left")

    entry = ctk.CTkEntry(win, width=320, placeholder_text="DBAO-XXXXX-XXXXX-XXXXX",
                         font=ctk.CTkFont(size=14), justify="center")
    entry.pack(pady=14)
    entry.focus()

    status = ctk.CTkLabel(win, text="", font=ctk.CTkFont(size=11))
    status.pack()

    btn = ctk.CTkButton(win, text="激活", height=36, fg_color="#00aa88",
                        hover_color="#008866")
    btn.pack(pady=10)

    def do_activate():
        code = entry.get()
        btn.configure(state="disabled", text="正在联网验证...")
        status.configure(text="", text_color="#aaaaaa")
        win.update()

        def worker():
            ok, msg = license_client.activate_with_code(code)
            def finish():
                btn.configure(state="normal", text="激活")
                if ok:
                    state["ok"] = True
                    win.destroy()
                else:
                    status.configure(text=msg, text_color="#ff6666")
            win.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    btn.configure(command=do_activate)
    entry.bind("<Return>", lambda e: do_activate())

    # 居中
    win.update_idletasks()
    w, h = win.winfo_width(), win.winfo_height()
    x = (win.winfo_screenwidth() - w) // 2
    y = (win.winfo_screenheight() - h) // 2
    win.geometry(f"+{x}+{y}")

    win.mainloop()
    return state["ok"]
