# 豆包搜题浮动助手 (Doubao Question Search Tool)

轻量级、始终置顶的桌面搜题工具。截图题目 → 调用 Doubao-Seed-2.0-lite → 按题型返回答案 → 一键模拟键盘填入。带**在线验证码激活**（一码一机）与 **PyArmor 加壳**。

> 本文档面向**开发/维护者**。终端用户用法见 [`使用说明书.md`](使用说明书.md)。

**这是一个我独立完成"开发 → 打包加壳 → 在线授权 → 商业化分发"全链路的桌面 AI 工具产品。** 技术栈：
Python · customtkinter（GUI）· 多模态大模型（豆包 Seed 2.0 Lite）· pynput/mss（全局热键与截图）· PyArmor（加壳）；
配套**一码一机授权激活后端**（Flask + PostgreSQL + Render）独立仓库 👉 [license-activation-server](https://github.com/Yb-555/license-activation-server)。

## 截图（demo）

> 把界面截图放在 `docs/` 下并在此引用。建议补：
> 1. 激活窗口（输入激活码） 2. 主浮窗界面 3. 区域截图选区 4. AI 识别中 / 答案展示（按题型） 5. 设置（快捷键/模型） 6. 系统托盘
>
> 可下载体验的 exe 见本仓库 **Releases**（首次运行输入激活码即可体验）。完整操作演示视频见 README 顶部链接（待补）。

---

## 目录
- [架构总览](#架构总览)
- [本地开发](#本地开发)
- [配置 .env](#配置-env)
- [授权激活系统](#授权激活系统)
- [验证码管理](#验证码管理)
- [打包 exe + 加壳](#打包-exe--加壳)
- [日常运维操作](#日常运维操作)
- [项目结构](#项目结构)
- [故障排查](#故障排查)

---

## 架构总览

```
客户端 exe (Windows)                    云端
┌────────────────────┐
│ main.py 启动        │   ① 启动复核/激活
│  └ license_client ──┼──── HTTPS ───►  Render 后端 (Flask)
│  └ activation 弹窗  │                 server/app.py
│ gui.py 主界面       │                    │
│ api_client ─────────┼──── HTTPS ───►  火山引擎 Ark API (豆包)
└────────────────────┘                    │ ② 读写绑定
                                       Neon Postgres (licenses 表)
```

- **激活**：客户端算机器码 → 调后端 `/activate` 绑定「码 ↔ 机器码」，服务器是唯一裁判，强制一码一机。
- **搜题**：截图 → 转 base64 → 调豆包多模态模型 → 返回答案。
- **数据**：验证码绑定存 Neon Postgres（持久、免费、新加坡区）。

当前线上后端：`https://doubao-license.onrender.com`

---

## 本地开发

```bash
pip install -r requirements.txt
python main.py
```
- 开发时 `.env` 放在项目根目录；打包后程序从 **exe 同级目录**读取 `.env`（找不到则用内嵌的）。
- 没填 `LICENSE_SERVER_URL` 时启动会卡在激活框（在线校验失败）。本地调试激活逻辑需后端可用。

---

## 配置 .env

```ini
DOUBAO_API_KEY=ark-xxxx            # 火山引擎 Ark API Key
MODEL_NAME=doubao-seed-2-0-lite-260215
LICENSE_SERVER_URL=https://doubao-license.onrender.com   # 激活服务器

# 快捷键（支持 F1-F12 / <ctrl>+x / m+u 等；默认 m+字母）
HOTKEY_SCREENSHOT=m+f    # 区域截图
HOTKEY_FULLSCREEN=m+g    # 整屏截图
HOTKEY_ANALYZE=m+h       # 分析
HOTKEY_FILL=m+j          # 填入
HOTKEY_HIDE=m+l          # 隐藏/显示
HOTKEY_CLEAR=m+k         # 清空

WINDOW_OPACITY=0.95
DEFAULT_QUESTION_TYPE=solve
```
> 改 Key/网址/快捷键：编辑 exe 同级的 `.env` 即可，**无需重新打包**（外部 .env 优先于内嵌）。

火山引擎 Key 获取：[Ark 控制台](https://console.volcengine.com/ark/) → API Key 管理建长效 Key，并在「开通管理」开启 `doubao-seed-2-0-lite`。

---

## 授权激活系统

### 客户端 (`license_client.py` + `activation.py`)
- **机器码** = `MachineGuid(注册表) + 计算机名` 的 SHA256，OS 重装才变。
- 激活记录存 `%APPDATA%\DoubaoSearchTool\license.json`。
- 启动流程：
  1. 有本地记录 → 调 `/activate` 复核（同机放行；被解绑/绑到别机 → 失效）。
  2. 无记录 → 弹激活框，输码 → `/activate` 绑定。
  3. 联网失败 → 已激活机器有 **7 天离线宽限**（防网络波动锁死）。

### 后端 (`server/`)
| 接口 | 说明 |
|---|---|
| `GET /health` | 健康检查 |
| `POST /activate` `{code, machine}` | 原子绑定：未绑→绑定；同机→放行；别机→拒绝 |
| `POST /admin/stats` `{token}` | 查 total/used/unused（token=ADMIN_TOKEN） |

部署详见 [`server/README_deploy.md`](server/README_deploy.md)。要点：
- 用 **Neon 免费 Postgres**（持久），把连接串设为 Render 的 `DATABASE_URL`。
- Render 用 **Blueprint**（`server/render.yaml`）一键建服务，区域选 **Singapore**。
- 免费档无访问会休眠，首次请求冷启动 ~50s（客户端 15s 超时 + 离线宽限已兜底；可用 UptimeRobot 定时 ping `/health` 保活）。

---

## 验证码管理

### 生成
```bash
python gen_codes.py
```
产出（**均为机密，已在 .gitignore，勿提交/勿打进 exe**）：
- `codes_plain.txt` — 带编号的 1000 个码，你保管/发客户。
- `codes.txt` — 一行一个，供灌库。

### 灌库
```powershell
$env:DATABASE_URL="postgresql://...你的Neon连接串..."
cd server
python seed_db.py ../codes.txt     # 重复灌不会重复插入
```

> ⚠️ 重新运行 `gen_codes.py` 会生成**全新一批**码，旧码需重新灌库且作废。

---

## 打包 exe + 加壳

### 方式一：直接打包（不加壳，快）
```powershell
pyinstaller --onefile --windowed --name "豆包搜题助手" `
  --collect-all customtkinter `
  --add-data ".env;." `
  --icon=1.ico main.py
```
- `--collect-all customtkinter` **必须**，否则缺主题文件闪退。
- `--add-data ".env;."` 把 .env 内嵌，exe 自包含。
- 产物：`dist\豆包搜题助手.exe`。

### 方式二：PyArmor 加壳打包（推荐分发用）
```powershell
pip install pyarmor
# 复用上面生成的 .spec（含 .env / customtkinter / 图标配置），递归混淆所有模块后打包
pyarmor gen --pack "豆包搜题助手.spec" -r main.py
```
- 先跑一次方式一生成 `豆包搜题助手.spec`，再用 PyArmor `--pack` 复用它。
- PyArmor 会自动把混淆运行时 `pyarmor_runtime_*` 打进去。
- 真正高强度需商业壳（Themida/VMProtect）。**注意：再强的壳也保护不了内嵌的明文 Key，敏感校验已放服务端。**

### 打包前检查清单
- [ ] `.env` 里 `LICENSE_SERVER_URL` 已填线上网址
- [ ] `.env` 里 `DOUBAO_API_KEY` 是有效 Key
- [ ] 没有正在运行的旧 exe（否则报「拒绝访问」无法覆盖）
- [ ] 分发时**只发 exe**（已内嵌 .env），勿带 `codes*.txt`

---

## 日常运维操作

**给客户换电脑 / 解绑某个码**（Neon 控制台 → SQL Editor）：
```sql
UPDATE licenses SET machine_code=NULL, activated_at=NULL WHERE code='DBAO-XXXXX-XXXXX-XXXXX';
```

**查用量**：
```powershell
$body=@{token="你的ADMIN_TOKEN"} | ConvertTo-Json
Invoke-RestMethod "https://doubao-license.onrender.com/admin/stats" -Method Post -Body $body -ContentType "application/json"
```
（`ADMIN_TOKEN` 在 Render 服务的 Environment 里，自动生成的那个）

**轮换数据库密码**（连接串泄露时）：Neon → Reset password → 把 Render 的 `DATABASE_URL` 更新为新串。

**更新后端代码**：改 `server/` → `git push` → Render 自动重新部署。

---

## 项目结构
```
doubao-search-tool/
├─ main.py             入口（流兜底 + 激活闸门 + 启动）
├─ gui.py              主界面（截图队列/分析/填入/设置）
├─ api_client.py       豆包 API 封装（多图、直连绕代理）
├─ screenshot.py       区域截图选择器
├─ license_client.py   客户端激活逻辑（机器码/在线校验）
├─ activation.py       激活窗口
├─ config.py           配置加载（.env，frozen 路径处理）
├─ hotkey.py           全局热键
├─ tray.py             系统托盘
├─ utils.py            图片压缩/模拟键盘
├─ gen_codes.py        ★生成验证码（机密产物）
├─ 使用说明书.md        终端用户手册
├─ codes_plain.txt     ★1000个码-给你（.gitignore）
├─ codes.txt           ★1000个码-灌库用（.gitignore）
└─ server/             激活后端（独立部署到 Render）
   ├─ app.py           Flask 服务
   ├─ seed_db.py       灌库脚本
   ├─ render.yaml      Render 蓝图
   ├─ requirements.txt
   ├─ Procfile
   └─ README_deploy.md 部署指南
```

---

## 故障排查
- **API 报错/超时**：检查 `.env` 的 Key 与 Model ID；本工具已强制直连绕过系统代理（VPN 开着也能调）。
- **exe 闪退/缺主题文件**：打包漏了 `--collect-all customtkinter`。
- **exe 停在「未配置授权服务器」**：`.env` 的 `LICENSE_SERVER_URL` 没填。
- **exe 提示「配置错误」**：`.env` 没内嵌或 Key 为空，在 exe 旁放一个 .env。
- **激活「无法连接服务器」**：Render 冷启动中，等十几秒重试；或检查后端 Live 状态。
- **打包报「拒绝访问」**：有旧 exe 在运行，先在任务管理器结束「豆包搜题助手」。
- **热键不生效**：以管理员身份运行；或换成带修饰键的组合。
- **改 Prompt**：编辑 `api_client.py` 的 `PROMPTS` 字典。

---

## 技术栈
客户端：Python + customtkinter + openai + pynput + Pillow + mss + pystray + PyArmor
后端：Flask + SQLAlchemy + Postgres(Neon) + gunicorn，部署于 Render

## 许可证
MIT（个人/学习用途；商业分发请注意 API 费用与合规）
