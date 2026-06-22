# 激活后端部署指南

一个极简 Flask 服务，记录「验证码 ↔ 机器码」绑定，强制「一码一机、用过的码不能换电脑」。

## 文件
- `app.py` — 服务主程序（`/health`、`/activate`、`/admin/stats`）
- `requirements.txt` — 依赖
- `Procfile` — 启动命令（`gunicorn app:app`）
- `seed_db.py` — 把验证码灌进数据库

## 重要：数据库要用 Postgres（免费档磁盘是临时的）
Render/Railway 免费档的本地磁盘**重启即清空**，SQLite 会丢数据。务必接一个持久的 Postgres：
- **Neon**（https://neon.tech ，免费、常驻）或
- **Render/Railway 自带的 Postgres**

拿到形如 `postgresql://user:pwd@host/db` 的连接串，设为环境变量 `DATABASE_URL`。

---

## 方案 A：Render（免费）
1. 把本 `server/` 目录单独推到一个 GitHub 仓库。
2. Render 控制台 → New → **Web Service** → 选该仓库。
3. 设置：
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT`
4. Environment 添加变量：
   - `DATABASE_URL` = 你的 Postgres 连接串（Neon/Render Postgres）
   - `ADMIN_TOKEN` = 自定义一个口令（查统计用，可选）
5. 部署完成后得到网址，如 `https://your-app.onrender.com`
6. 本地灌库（一次）：
   ```powershell
   $env:DATABASE_URL="postgresql://...你的连接串..."
   python seed_db.py ../codes.txt
   ```
> 免费档无访问会休眠，首次请求冷启动约 30~50 秒。客户端已设 15s 超时并有离线宽限，但建议你用 UptimeRobot 之类定时 ping `/health` 保活。

## 方案 B：Railway（免费额度）
1. Railway → New Project → Deploy from GitHub（指向 `server/`）。
2. Add Plugin → **PostgreSQL**（自动注入 `DATABASE_URL`）。
3. Variables 里确认有 `DATABASE_URL`，再加 `ADMIN_TOKEN`（可选）。
4. 部署后拿到网址；本地灌库同方案 A 第 6 步。

---

## 客户端接入
部署拿到网址后，客户端只需把激活服务器地址指向该网址（例如通过环境变量 `LICENSE_SERVER_URL`），
启动时调用 `/activate` 完成「码 ↔ 机器码」绑定并取回分配到的上游 API Key。改网址无需改客户端代码。

## 自测接口
```powershell
$base="https://你的网址"
Invoke-RestMethod "$base/health"
$body=@{code="LIC-XXXXX-XXXXX-XXXXX"; machine="TEST-MACHINE"} | ConvertTo-Json
Invoke-RestMethod "$base/activate" -Method Post -Body $body -ContentType "application/json"
```

## 查用量
```powershell
$body=@{token="你的ADMIN_TOKEN"} | ConvertTo-Json
Invoke-RestMethod "$base/admin/stats" -Method Post -Body $body -ContentType "application/json"
# -> total/used/unused
```

## 解绑某个码（客户换机器时）
直接在数据库执行：
```sql
UPDATE licenses SET machine_code=NULL, activated_at=NULL WHERE code='LIC-XXXXX-XXXXX-XXXXX';
```

## API Key 池（一码一 Key，解决共享上游 Key 排队/变慢）
每个激活码首次激活时，从「启用中、绑定数最少」的 Key 自动分配一个，**之后固定不变**（均衡分摊负载）。客户端只在激活时拿到 Key，**仅存内存、不落盘**。

### 添加 Key 到池（每个上游 API Key 加一次）
```powershell
$base="https://your-app.onrender.com"
$h=@{token="你的ADMIN_TOKEN"; api_key="你的上游API_KEY"; label="备注名"} | ConvertTo-Json
Invoke-RestMethod "$base/admin/add_key" -Method Post -Body $h -ContentType "application/json"
```
建议加 3~10 个 Key，人越多加越多。`ADMIN_TOKEN` 在 Render 服务的 Environment 里。

### 查看池负载
```powershell
$body=@{token="你的ADMIN_TOKEN"} | ConvertTo-Json
Invoke-RestMethod "$base/admin/stats" -Method Post -Body $body -ContentType "application/json"
# 返回里 keys[] 每个 Key 的 bound = 绑定了多少个码
```

### 某个 Key 失效了怎么换（后台手动，二选一）
在 Neon SQL Editor：
```sql
-- 方式A：原地换成新 Key（id 不变，所有绑定它的码下次激活自动用新 Key，最省事）
UPDATE api_keys SET api_key='新的上游KEY' WHERE id=对应id;

-- 方式B：停用旧 Key，再 add_key 加新 Key（相关码下次激活会改分配到其它启用的 Key）
UPDATE api_keys SET enabled=0 WHERE id=对应id;
```

> 部署后端代码更新后，`init_db()` 会自动给现有库加 `api_keys` 表和 `licenses.api_key_id` 列（不影响已有的 1000 个码）。
> 之后**先 add_key 加几个 Key**，现有码会在下次激活时自动分配。池为空时客户端回退用 exe 内置的 Key。
