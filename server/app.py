"""软件授权激活后端（Flask + SQLAlchemy）+ API Key 池。

接口：
  GET  /health             健康检查
  POST /activate  {code, machine}
        -> {ok, msg, api_key}
        - 码不存在        -> ok=False
        - 码未绑定        -> 绑定该机器，从 Key 池分配一个 Key（绑定后不变），ok=True
        - 已绑定同一机器  -> ok=True，返回其绑定的 Key
        - 已绑定别的机器  -> ok=False
  POST /admin/stats    {token}                 -> 统计 + Key 池负载
  POST /admin/add_key  {token, api_key, label} -> 向 Key 池添加一个 Key

设计要点：
  - 每个激活码首次激活时从「启用中、绑定数最少」的 Key 里分配一个，之后固定不变（均衡分摊）。
  - 重复激活（每次启动）为纯读取，不产生高频写入。
  - Key 失效：在后台把对应 api_keys 行的 api_key 改成新 Key（id 不变，所有绑定它的码自动用新 Key）；
    或将其 enabled 置 0，相关码会在下次激活时改分配到其它启用的 Key。

环境变量：DATABASE_URL（Postgres）、ADMIN_TOKEN（管理接口口令）
"""
import os
import datetime

from flask import Flask, request, jsonify
from sqlalchemy import create_engine, text

DB_URL = os.environ.get("DATABASE_URL", "sqlite:///codes.db")
if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql://", 1)
IS_PG = DB_URL.startswith("postgresql")

engine = create_engine(DB_URL, pool_pre_ping=True, future=True)
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")

app = Flask(__name__)


def init_db():
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS licenses ("
            "  code TEXT PRIMARY KEY,"
            "  machine_code TEXT,"
            "  activated_at TIMESTAMP"
            ")"
        ))
        # API Key 池（enabled 用 INTEGER 以兼容 PG/SQLite）
        if IS_PG:
            conn.execute(text(
                "CREATE TABLE IF NOT EXISTS api_keys ("
                "  id SERIAL PRIMARY KEY,"
                "  api_key TEXT NOT NULL,"
                "  label TEXT,"
                "  enabled INTEGER DEFAULT 1"
                ")"
            ))
            conn.execute(text("ALTER TABLE licenses ADD COLUMN IF NOT EXISTS api_key_id INTEGER"))
        else:
            conn.execute(text(
                "CREATE TABLE IF NOT EXISTS api_keys ("
                "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "  api_key TEXT NOT NULL,"
                "  label TEXT,"
                "  enabled INTEGER DEFAULT 1"
                ")"
            ))
            cols = [r[1] for r in conn.execute(text("PRAGMA table_info(licenses)")).fetchall()]
            if "api_key_id" not in cols:
                conn.execute(text("ALTER TABLE licenses ADD COLUMN api_key_id INTEGER"))


init_db()


def normalize(code: str) -> str:
    return (code or "").strip().upper().replace(" ", "")


def _ensure_key(conn, code, current_id):
    """确保该码绑定一个有效(启用)的 Key，返回 (api_key, key_id)。池为空则返回 (None, current_id)。"""
    if current_id is not None:
        key = conn.execute(
            text("SELECT api_key FROM api_keys WHERE id=:i AND enabled=1"),
            {"i": current_id},
        ).scalar()
        if key:
            return key, current_id
    # 选「启用中、绑定数最少」的 Key 做均衡分配
    new_id = conn.execute(text(
        "SELECT id FROM api_keys WHERE enabled=1 "
        "ORDER BY (SELECT COUNT(*) FROM licenses l WHERE l.api_key_id = api_keys.id), id "
        "LIMIT 1"
    )).scalar()
    if new_id is None:
        return None, current_id
    conn.execute(text("UPDATE licenses SET api_key_id=:k WHERE code=:c"), {"k": new_id, "c": code})
    key = conn.execute(text("SELECT api_key FROM api_keys WHERE id=:i"), {"i": new_id}).scalar()
    return key, new_id


@app.get("/health")
def health():
    return jsonify(ok=True)


@app.post("/activate")
def activate():
    data = request.get_json(silent=True) or {}
    code = normalize(data.get("code"))
    machine = (data.get("machine") or "").strip()
    if not code or not machine:
        return jsonify(ok=False, msg="参数缺失"), 400

    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT machine_code, api_key_id FROM licenses WHERE code=:c"),
            {"c": code},
        ).fetchone()
        if row is None:
            return jsonify(ok=False, msg="验证码无效"), 200

        bound, key_id = row[0], row[1]
        if bound is None:
            res = conn.execute(
                text("UPDATE licenses SET machine_code=:m, activated_at=:t "
                     "WHERE code=:c AND machine_code IS NULL"),
                {"m": machine, "t": datetime.datetime.utcnow(), "c": code},
            )
            if res.rowcount == 1:
                bound = machine
            else:
                r2 = conn.execute(
                    text("SELECT machine_code, api_key_id FROM licenses WHERE code=:c"),
                    {"c": code},
                ).fetchone()
                bound, key_id = r2[0], r2[1]

        if bound != machine:
            return jsonify(ok=False, msg="该验证码已绑定其他设备"), 200

        # 同机/刚绑定成功：分配或取回固定 Key
        api_key, _ = _ensure_key(conn, code, key_id)
        msg = "激活成功" if key_id is None else "已激活"
        return jsonify(ok=True, msg=msg, api_key=api_key), 200


@app.post("/admin/stats")
def stats():
    data = request.get_json(silent=True) or {}
    if not ADMIN_TOKEN or data.get("token") != ADMIN_TOKEN:
        return jsonify(ok=False, msg="无权限"), 403
    with engine.begin() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM licenses")).scalar()
        used = conn.execute(
            text("SELECT COUNT(*) FROM licenses WHERE machine_code IS NOT NULL")
        ).scalar()
        rows = conn.execute(text(
            "SELECT k.id, k.label, k.enabled, "
            "(SELECT COUNT(*) FROM licenses l WHERE l.api_key_id = k.id) AS bound "
            "FROM api_keys k ORDER BY k.id"
        )).fetchall()
        pool = [{"id": r[0], "label": r[1], "enabled": bool(r[2]), "bound": r[3]} for r in rows]
    return jsonify(ok=True, total=total, used=used, unused=total - used, keys=pool)


@app.post("/admin/add_key")
def add_key():
    data = request.get_json(silent=True) or {}
    if not ADMIN_TOKEN or data.get("token") != ADMIN_TOKEN:
        return jsonify(ok=False, msg="无权限"), 403
    api_key = (data.get("api_key") or "").strip()
    label = (data.get("label") or "").strip()
    if not api_key:
        return jsonify(ok=False, msg="缺少 api_key"), 400
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO api_keys (api_key, label, enabled) VALUES (:k, :l, 1)"),
            {"k": api_key, "l": label},
        )
    return jsonify(ok=True, msg="已添加")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
