# 软件授权激活后端（一码一机 + API Key 池）

> 一个面向桌面客户端分发的**轻量级授权激活服务**：强制「一码一机」，并在激活时
> 从 **API Key 池**里为每个授权码分配一个固定的上游 Key（均衡分摊负载），上游密钥不下发到本地明文。
>
> 技术栈：**Python · Flask · SQLAlchemy · PostgreSQL（Neon）· Gunicorn**，一键部署到 Render / Railway。

---

## 背景与定位

我做了一个**桌面端多模态 AI 助手**（截图 → 调用多模态大模型 → 返回结构化答案），需要解决商业分发中的两个现实问题：

1. **防止授权码被一码多机滥用** —— 一个码只能绑定一台机器，且用过的码不能换机。
2. **多个用户共享上游大模型 Key 时排队变慢** —— 需要把多个上游 Key 做池化、按负载分摊。

本仓库就是为此实现的**服务端**（客户端为闭源商业产品，不在此公开）。服务端逻辑独立、自包含，可作为**任意需要授权激活 + 上游 Key 分发的客户端**的通用后端。

---

## 核心设计

### 1）一码一机（机器码绑定）
- 客户端用「注册表 MachineGuid + 计算机名」算出机器码（SHA256）。
- 首次激活：把「授权码 ↔ 机器码」原子绑定；同机复核放行；绑到别的机器则拒绝。
- **服务端是唯一裁判**，本地记录仅作缓存，重装系统才会变。

### 2）API Key 池 + 均衡分配
- 每个授权码**首次激活**时，从「启用中、绑定数最少」的 Key 中分配一个，**之后固定不变**。
- 上游 Key 失效时，后台原地替换该行的 Key（id 不变），所有绑定它的码下次激活自动用上新 Key —— 客户**无感知**。
- 重复激活（每次启动复核）是**纯读取**，不产生高频写入。

### 3）原子并发安全
- 绑定用 `UPDATE ... WHERE machine_code IS NULL` 配合 `rowcount` 判定，避免并发下两台机器同时抢绑同一个码。

---

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/health` | 健康检查 |
| `POST` | `/activate` | `{code, machine}` → 原子绑定/复核，返回分配到的上游 `api_key` |
| `POST` | `/admin/stats` | `{token}` → 统计 total/used/unused + Key 池负载 |
| `POST` | `/admin/add_key` | `{token, api_key, label}` → 向 Key 池添加 Key |

管理接口用 `ADMIN_TOKEN` 校验；上游 Key 仅在激活时下发、**客户端只存内存不落盘**。

---

## 数据模型

```
licenses(code PK, machine_code, activated_at, api_key_id)   -- 授权码 ↔ 机器码 ↔ 分配到的 Key
api_keys(id PK, api_key, label, enabled)                    -- 上游 Key 池
```

`init_db()` 自带轻量迁移：兼容 PostgreSQL / SQLite，自动补建 `api_keys` 表与 `licenses.api_key_id` 列。

---

## 本地运行

```bash
pip install -r requirements.txt
# 不设 DATABASE_URL 时默认用本地 SQLite（codes.db），便于本地调试
python app.py            # http://127.0.0.1:5000

# 灌入授权码（一行一个，重复灌不会重复插入）
python seed_db.py codes.txt
```

## 部署

一键部署到 Render（含 `render.yaml` 蓝图）或 Railway，数据库建议接 **Neon 免费 Postgres**（持久、常驻）。
详见 [README_deploy.md](README_deploy.md)。

```
DATABASE_URL = postgresql://user:pwd@host/db   # 持久库
ADMIN_TOKEN  = <自定义管理口令>
```

---

## 工程亮点

- **完整闭环的商业化授权系统**：从机器码计算、原子绑定、负载均衡的 Key 池，到云端部署与运维（解绑/换 Key/查用量），覆盖一个真实付费产品需要的服务端能力。
- **小而稳**：~240 行实现，无多余依赖；并发原子绑定、纯读复核、自动迁移，面向「免费档冷启动 + 长期运行」做了取舍。
- **数据库无关**：同一套代码 PG / SQLite 通吃，本地零配置即可跑。

---

## 许可证

MIT。
