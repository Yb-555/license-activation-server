import os
import sys
from dotenv import load_dotenv
from pathlib import Path

# 基准目录：
#  - BASE_DIR  : exe 同级目录（onefile 下为 exe 所在位置），放用户可编辑的 .env
#  - BUNDLE_DIR: 打包时通过 --add-data 内嵌的资源目录（运行时为 _MEIPASS 临时解压目录）
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).parent
    BUNDLE_DIR = BASE_DIR

# 分层加载（从低优先级到高优先级，后者覆盖前者）：
#   内嵌 .env.example → 内嵌 .env → 外部 .env.example → 外部 .env
# 这样「内嵌 .env 打底、外部 .env 只覆盖你改的项」，外部即使只写一两项也不会让其余项变空。
for _candidate in (
    BUNDLE_DIR / ".env.example",
    BUNDLE_DIR / ".env",
    BASE_DIR / ".env.example",
    BASE_DIR / ".env",
):
    if _candidate.exists():
        load_dotenv(_candidate, override=True)

class Config:
    DOUBAO_API_KEY = os.getenv("DOUBAO_API_KEY", "")
    MODEL_NAME = os.getenv("MODEL_NAME", "doubao-seed-2-0-lite-260215")
    HOTKEY_SCREENSHOT = os.getenv("HOTKEY_SCREENSHOT", "m+u")
    HOTKEY_FULLSCREEN = os.getenv("HOTKEY_FULLSCREEN", "m+i")
    HOTKEY_ANALYZE = os.getenv("HOTKEY_ANALYZE", "m+o")
    HOTKEY_FILL = os.getenv("HOTKEY_FILL", "m+j")
    HOTKEY_HIDE = os.getenv("HOTKEY_HIDE", "m+l")
    HOTKEY_CLEAR = os.getenv("HOTKEY_CLEAR", "m+k")
    HOTKEY_OPACITY_DOWN = os.getenv("HOTKEY_OPACITY_DOWN", "0+-")
    HOTKEY_OPACITY_UP = os.getenv("HOTKEY_OPACITY_UP", "0+=")
    HOTKEY_MINIMAL = os.getenv("HOTKEY_MINIMAL", "m+;")
    WINDOW_OPACITY = float(os.getenv("WINDOW_OPACITY", "0.92"))
    DEFAULT_QUESTION_TYPE = os.getenv("DEFAULT_QUESTION_TYPE", "solve")
    HUMAN_INPUT_MODE = os.getenv("HUMAN_INPUT_MODE", "true")
    RESULT_TEXT_COLOR = os.getenv("RESULT_TEXT_COLOR", "white")
    # 授权激活服务器地址（部署后端后填入，如 https://xxx.onrender.com）
    LICENSE_SERVER_URL = os.getenv("LICENSE_SERVER_URL", "")

    @classmethod
    def validate(cls):
        if not cls.DOUBAO_API_KEY or cls.DOUBAO_API_KEY.startswith("sk-你的"):
            print("⚠️ 警告：DOUBAO_API_KEY 未正确配置，请编辑 .env 文件！")
            return False
        return True

# 全局配置实例
config = Config()


def save_settings(updates: dict):
    """把设置写回 .env（不存在则新建），并同步更新内存中的 config。
    updates 形如 {"HOTKEY_SCREENSHOT": "F8", ...}
    """
    target = BASE_DIR / ".env"
    # 读取已有内容作为基础（优先 .env，否则用 .env.example）
    source = target if target.exists() else (BASE_DIR / ".env.example")
    lines = source.read_text(encoding="utf-8").splitlines() if source.exists() else []

    done = set()
    out = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                done.add(key)
                continue
        out.append(line)
    # 追加原文件里没有的新键
    for key, val in updates.items():
        if key not in done:
            out.append(f"{key}={val}")

    target.write_text("\n".join(out) + "\n", encoding="utf-8")

    # 同步内存 config
    for key, val in updates.items():
        if hasattr(config, key):
            setattr(config, key, val)