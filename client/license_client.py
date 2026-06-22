"""客户端在线激活逻辑（纯标准库，无额外依赖）。

启动流程：
  - 首次/未激活 -> 弹激活框，用户输入验证码 -> 调服务器绑定本机机器码
  - 已激活      -> 每次启动向服务器复核（同机器放行；被解绑/绑到别机 -> 失效）
  - 联网失败    -> 在宽限期内且机器码匹配则放行，避免网络波动锁死

机器码 = MachineGuid + 计算机名 的 SHA256（OS 重装才会变）。
绑定关系以服务器为准，伪造本地文件无法在服务器换绑，故“用过的码不能换电脑”由服务器强制。
"""
import os
import json
import time
import platform
import hashlib
import urllib.request
import urllib.error

from config import config

GRACE_DAYS = 7           # 联网失败时，已激活机器的离线宽限天数
TIMEOUT = 15             # 服务器请求超时（Render 免费档冷启动可能较慢）

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DoubaoSearchTool")
LICENSE_PATH = os.path.join(APP_DIR, "license.json")


def _machine_guid() -> str:
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        )
        val, _ = winreg.QueryValueEx(key, "MachineGuid")
        winreg.CloseKey(key)
        return str(val)
    except Exception:
        return ""


def get_machine_code() -> str:
    raw = f"{_machine_guid()}|{platform.node()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32].upper()


def normalize_code(code: str) -> str:
    return (code or "").strip().upper().replace(" ", "")


def _load_local():
    try:
        with open(LICENSE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _save_local(data: dict):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(LICENSE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _server_url() -> str:
    return (config.LICENSE_SERVER_URL or "").rstrip("/")


def _post_activate(code: str, machine: str) -> dict:
    url = _server_url() + "/activate"
    body = json.dumps({"code": code, "machine": machine}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def activate_with_code(code: str):
    """用户输入验证码激活。返回 (ok: bool, msg: str)。"""
    if not _server_url():
        return False, "未配置授权服务器（请在 .env 设置 LICENSE_SERVER_URL）"
    code = normalize_code(code)
    if not code:
        return False, "请输入验证码"
    machine = get_machine_code()
    try:
        res = _post_activate(code, machine)
    except urllib.error.HTTPError as e:
        return False, f"服务器返回错误（{e.code}）"
    except Exception:
        return False, "无法连接授权服务器，请检查网络后重试"

    if res.get("ok"):
        # 服务器按激活码返回专属 API Key —— 只放内存使用、不落盘（解包 exe 也拿不到）。
        # 每次启动都激活，因此每次都会重新拉取，无需本地保存。
        api_key = res.get("api_key")
        if api_key:
            config.DOUBAO_API_KEY = api_key
        return True, res.get("msg", "激活成功")
    return False, res.get("msg", "激活失败")


def ensure_activated() -> bool:
    """按需求：不做本地免输，每次启动都强制走激活框重新输入验证码。
    开发模式下（无 LICENSE_SERVER_URL）跳过激活直接放行。"""
    if not _server_url():
        return True  # 开发模式跳过激活
    return False
