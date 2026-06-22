import base64
import io
from PIL import Image
import time
import random
import ctypes
import threading
from ctypes import wintypes
from pynput.keyboard import Controller, Key

def pil_image_to_base64_jpeg(img: Image.Image, quality: int = 85, max_size: int = 1280) -> str:
    """将 PIL Image 转为 JPEG base64，自动压缩以降低 token 消耗"""
    if max(img.size) > max_size:
        ratio = max_size / max(img.size)
        new_size = (int(img.width * ratio), int(img.height * ratio))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=quality, optimize=True)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")

def type_text_realistically(text: str, interval: float = 0.025):
    """模拟真人键盘输入（带微小延迟）"""
    kb = Controller()
    for char in text:
        if char == '\n':
            kb.press(Key.enter)
            kb.release(Key.enter)
        else:
            kb.type(char)
        time.sleep(interval)

def get_image_size_kb(img: Image.Image) -> float:
    """估算图片大小（用于调试）"""
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return len(buffer.getvalue()) / 1024


# ==================== SendInput 底层键盘输入（反作弊推荐） ====================

INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D
VK_BACK = 0x08
VK_SHIFT = 0x10

# ASCII 字符到虚拟键码映射（VK 方式兼容所有应用，包括浏览器/Electron）
_VK_MAP = {
    'a':0x41,'b':0x42,'c':0x43,'d':0x44,'e':0x45,'f':0x46,'g':0x47,
    'h':0x48,'i':0x49,'j':0x4A,'k':0x4B,'l':0x4C,'m':0x4D,'n':0x4E,
    'o':0x4F,'p':0x50,'q':0x51,'r':0x52,'s':0x53,'t':0x54,'u':0x55,
    'v':0x56,'w':0x57,'x':0x58,'y':0x59,'z':0x5A,
    '0':0x30,'1':0x31,'2':0x32,'3':0x33,'4':0x34,'5':0x35,'6':0x36,'7':0x37,'8':0x38,'9':0x39,
    ' ':0x20,'.':0xBE,',':0xBC,';':0xBA,"'":0xDE,
    '-':0xBD,'=':0xBB,'/':0xBF,'\\':0xDC,'[':0xDB,']':0xDD,'`':0xC0,
}
_SHIFT_CHARS = set('!@#$%^&*()_+{}|:\\"<>?~ABCDEFGHIJKLMNOPQRSTUVWXYZ')
# 符号字符到基础键的映射（按 Shift 打出的符号）
_SYMBOL_TO_BASE = {
    '!':'1','@':'2','#':'3','$':'4','%':'5','^':'6','&':'7','*':'8','(':'9',')':'0',
    '_':'-','+':'=','{':'[','}':']','|':'\\',':':';','"':"'",'<':',','>':'.','?':'/','~':'`',
}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


def _send_input(vk=0, scan=0, flags=0):
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki.wVk = vk
    inp.u.ki.wScan = scan
    inp.u.ki.dwFlags = flags
    inp.u.ki.time = 0
    inp.u.ki.dwExtraInfo = 0
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def _type_unicode_char(char: str):
    """KEYEVENTF_UNICODE 模式（支持所有 Unicode 字符，但部分应用不支持）"""
    code = ord(char)
    _send_input(scan=code, flags=KEYEVENTF_UNICODE)
    time.sleep(random.uniform(0.003, 0.012))
    _send_input(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)


def _type_vk_char(char: str):
    """虚拟键码模式（兼容所有 Windows 应用，包括浏览器/Electron/考试系统）"""
    lower = char.lower()

    # 处理符号字符：找到其基础键
    if lower not in _VK_MAP and char in _SYMBOL_TO_BASE:
        base = _SYMBOL_TO_BASE[char]
        lower = base

    if lower not in _VK_MAP:
        # 非 ASCII 字符回退到 UNICODE 模式
        _type_unicode_char(char)
        return

    vk = _VK_MAP[lower]
    need_shift = char in _SHIFT_CHARS or (char.isupper() and char.isalpha())

    if need_shift:
        _send_input(vk=VK_SHIFT)
        time.sleep(random.uniform(0.003, 0.008))

    _send_input(vk=vk)
    time.sleep(random.uniform(0.003, 0.012))
    _send_input(vk=vk, flags=KEYEVENTF_KEYUP)

    if need_shift:
        time.sleep(random.uniform(0.003, 0.008))
        _send_input(vk=VK_SHIFT, flags=KEYEVENTF_KEYUP)


# ==================== 暂停/继续控制 ====================

_pause_event = threading.Event()  # 初始状态
_pause_event.set()  # 默认不暂停（set=继续，clear=暂停）


def set_pause(paused: bool):
    """设置暂停状态：True=暂停，False=继续"""
    if paused:
        _pause_event.clear()  # clear → wait() 阻塞 → 暂停
    else:
        _pause_event.set()  # set → wait() 放行 → 继续


def is_paused() -> bool:
    return not _pause_event.is_set()  # set=继续, clear=暂停


def type_text_sendinput(text: str, base_delay: float = 0.055):
    """
    优化版 - 降低快速打字概率（拟人化输入 SendInput）
    使用 VK 虚拟键码输入；支持暂停/继续（按同一快捷键切换）
    """
    if not text:
        return

    last_delay_was_small = False

    for i, char in enumerate(text):
        # 检查暂停状态：暂停时阻塞等待继续
        _pause_event.wait()

        # 基础延迟 + 更保守的随机
        delay = max(0.025, random.gauss(base_delay, 0.022))

        # 防止连续出现过小延迟
        if last_delay_was_small and delay < 0.04:
            delay = max(0.045, delay)
        last_delay_was_small = delay < 0.04

        # 提高思考停顿概率
        if i > 0 and random.random() < 0.25:
            time.sleep(random.uniform(0.4, 0.9))

        # 标点和空格加强停顿
        if char in '。.!?，,;: \n':
            time.sleep(random.uniform(0.25, 0.6))

        # 输入字符
        if char == '\n' or char == '\r':
            _send_input(vk=VK_RETURN)
            time.sleep(0.015)
            _send_input(vk=VK_RETURN, flags=KEYEVENTF_KEYUP)
        else:
            # 优先用 VK 虚拟键码（兼容所有应用）
            _type_vk_char(char)

        time.sleep(delay)

        # 小概率打错并修正
        if random.random() < 0.025 and char.isalnum():
            time.sleep(random.uniform(0.1, 0.2))
            _send_input(vk=VK_BACK)
            time.sleep(0.012)
            _send_input(vk=VK_BACK, flags=KEYEVENTF_KEYUP)
            time.sleep(0.1)
            _type_vk_char(char)
