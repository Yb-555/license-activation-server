# 豆包搜题助手 · 桌面多模态 AI 答题工具 + 一码一机授权 SaaS

> 一个我**独立完成「开发 → 打包加壳 → 在线授权 → 商业化分发」全链路**的桌面 AI 工具产品。
> 截图题目 → 调用多模态大模型识别 → 按题型返回答案 → 一键模拟键盘填入；配套一码一机在线授权后端，强制「一码一机」并按负载分配上游 API Key。

---

## 仓库结构

```
client/   桌面客户端（Python · customtkinter GUI · 多模态大模型 · 全局热键 · 区域截图 · PyArmor 加壳）
server/   授权激活后端（Flask · SQLAlchemy · PostgreSQL(Neon) · Gunicorn · 部署 Render）
```

- 客户端说明见 [client/README.md](client/README.md)
- 后端部署见 [server/README_deploy.md](server/README_deploy.md)

---

## 整体架构

```
   桌面客户端 (Windows exe)                         云端
┌──────────────────────────┐
│ 截图 → base64 → 多模态大模型 ├──── HTTPS ───►  火山引擎 Ark API（豆包多模态）
│ 按题型解析答案 → 模拟键盘填入 │
│ 启动时在线激活            ├──── HTTPS ───►  授权后端 (Flask, server/)
└──────────────────────────┘                      │ 读写「码↔机器码」绑定 + 分配上游 Key
                                              Neon PostgreSQL
```

**两条主链路：**
1. **答题**：区域截图 → 转 base64 → 调多模态大模型 → 按题型（选择/判断/解答…）格式化答案 → 一键模拟键盘填入。
2. **授权**：客户端算机器码（注册表 MachineGuid + 计算机名 SHA256）→ 调后端 `/activate` 绑定「码 ↔ 机器码」，服务端是唯一裁判，强制一码一机；激活成功后从 **API Key 池**分配一个固定上游 Key（只存内存、不落盘）。

---

## 截图（demo）

> 截图放在 `client/docs/` 下并在此引用。建议补：
> 1. 激活窗口 2. 主浮窗界面 3. 区域截图选区 4. AI 识别 / 答案展示 5. 设置（快捷键/模型） 6. 系统托盘
>
> 可下载体验的 exe 见本仓库 **Releases**（首次运行输入激活码体验）；完整操作演示视频见（待补流媒体链接）。

---

## 技术栈

- **客户端**：Python · customtkinter · openai(OpenAI 兼容) · pynput(全局热键) · mss/Pillow(截图) · pystray(托盘) · PyArmor(加壳) · PyInstaller(打包)
- **后端**：Flask · SQLAlchemy · PostgreSQL(Neon) · Gunicorn · 部署于 Render（含 `render.yaml` 蓝图）
- **大模型**：火山引擎 Ark（豆包多模态），OpenAI 兼容接口，改 `base_url` 即可切换

---

## 快速开始（开发）

```bash
# 客户端
cd client
pip install -r requirements.txt
copy .env.example .env       # 填 DOUBAO_API_KEY 与 LICENSE_SERVER_URL
python main.py

# 后端
cd server
pip install -r requirements.txt
python app.py                # 本地默认 SQLite；生产用 Neon PostgreSQL（见 README_deploy.md）
```

---

## 工程亮点

- **完整商业化闭环**：从多模态 AI 能力、桌面 GUI、全局热键/截图，到加壳分发、在线授权、Key 池负载均衡、云端部署运维，一个人全做了。
- **并发安全的授权**：绑定用 `UPDATE … WHERE machine_code IS NULL` + rowcount 判定，杜绝一码多机与并发抢绑。
- **密钥不落客户端明文**：上游 Key 由服务端在激活时下发、客户端只存内存——再强的加壳也保护不了内嵌明文 Key，所以敏感校验放服务端。

---

## 许可证

MIT，仅供个人与学习用途。
