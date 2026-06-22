import time
import httpx
from openai import OpenAI
from PIL import Image
from config import config
from utils import pil_image_to_base64_jpeg

# 严格题型 Prompt（核心）
PROMPTS = {
    "choice": (
        "这是一道选择题（单选或多选）。请仔细阅读图片中的题目和选项，"
        "只返回正确答案的选项字母（如 A、AB、BCD），不要任何解释、分析、步骤或其他文字。"
        "如果无法识别，请只回复：无法识别题目"
    ),
    "fill": (
        "这是一道填空题。请只返回填空处应该填写的答案内容。"
        "如果有多个空，用换行符分隔（每空一行）。"
        "不要任何解释、提示或其他文字。如果无法识别，请只回复：无法识别题目"
    ),
    "solve": (
        "请解答图片中的这道题目，只返回最终答案，"
        "不要任何分析、解题步骤、计算过程或多余文字。"
        "如果有多个小问，每问的答案占一行。"
        "如果无法识别，请只回复：无法识别题目"
    )
}

SYSTEM_PROMPT = (
    "你是一个专业、严谨的考试题目解答助手。"
    "严格按照用户指定的输出格式回答，绝不添加任何额外内容。"
)

class DoubaoClient:
    def __init__(self):
        if not config.DOUBAO_API_KEY:
            raise ValueError("DOUBAO_API_KEY 未配置，请编辑 .env 文件")
        
        # 强制直连，忽略系统/环境变量里的代理（VPN）。
        # 火山引擎是国内服务，若走科学上网代理会连不上导致超时。
        # trust_env=False 让 httpx 不读取 HTTP_PROXY / HTTPS_PROXY 等环境变量。
        http_client = httpx.Client(trust_env=False, timeout=60.0)

        self.client = OpenAI(
            api_key=config.DOUBAO_API_KEY,
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            timeout=60.0,   # 60 秒超时，解答题带图+长答案可能较慢
            max_retries=1,
            http_client=http_client
        )
        self.model = config.MODEL_NAME

    def analyze_question(self, images, question_type: str) -> str:
        """分析题目图片并返回答案，支持单张或多张图片（同一请求一起发送）"""
        if question_type not in PROMPTS:
            question_type = "solve"

        # 兼容单张 Image 传入
        if not isinstance(images, (list, tuple)):
            images = [images]

        prompt = PROMPTS[question_type]
        if len(images) > 1:
            prompt += (
                "（注意：共有多张图片。它们可能是同一道题的不同部分，"
                "也可能是多道独立题目。若为多道题，请按图片顺序逐题作答，"
                "并在每题答案前标注题号，如 1. 2. 3.，各题之间换行。）"
            )

        # 文本 prompt + 每张图片一个 image_url 块
        content = [{"type": "text", "text": prompt}]
        for img in images:
            b64_image = pil_image_to_base64_jpeg(img, quality=82, max_size=1400)
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}
            })

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content}
        ]

        # 多张图片时适当放宽输出上限
        if question_type == "solve":
            max_tokens = 2000
        else:
            max_tokens = min(500 * len(images), 2000)

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.1 if question_type != "solve" else 0.3,
                max_tokens=max_tokens,
                top_p=0.9
            )
            answer = response.choices[0].message.content.strip()
            return answer
        except Exception as e:
            error_msg = str(e)
            if "401" in error_msg or "invalid" in error_msg.lower():
                return "API Key 无效或未开通模型，请检查 .env 配置"
            elif "rate" in error_msg.lower():
                return "请求过于频繁，请稍后再试"
            else:
                return f"调用失败：{error_msg[:100]}"

    def test_connection(self) -> bool:
        """简单测试连接"""
        try:
            # 发送一个极小的测试请求
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "你好"}],
                max_tokens=5
            )
            return True
        except Exception:
            return False