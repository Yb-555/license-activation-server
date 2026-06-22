"""把验证码灌进数据库（一次性运行）。

用法：
  1. 先在项目根目录运行 gen_codes.py 生成 codes.txt
  2. 设置 DATABASE_URL 环境变量指向你的生产库（Postgres），例如：
       Windows PowerShell:  $env:DATABASE_URL="postgresql://user:pwd@host:5432/db"
     不设置则灌进本地 server/codes.db（仅供本地测试）
  3. python seed_db.py ../codes.txt

已存在的码不会重复插入（INSERT OR IGNORE / ON CONFLICT DO NOTHING）。
"""
import os
import sys

from sqlalchemy import create_engine, text

DB_URL = os.environ.get("DATABASE_URL", "sqlite:///codes.db")
if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql://", 1)

IS_PG = DB_URL.startswith("postgresql")
engine = create_engine(DB_URL, future=True)


def normalize(code: str) -> str:
    return code.strip().upper().replace(" ", "")


def main(path):
    with open(path, "r", encoding="utf-8") as f:
        codes = [normalize(line) for line in f if line.strip() and not line.startswith("#")]
    codes = sorted(set(codes))

    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS licenses ("
            "  code TEXT PRIMARY KEY,"
            "  machine_code TEXT,"
            "  activated_at TIMESTAMP"
            ")"
        ))
        if IS_PG:
            sql = text("INSERT INTO licenses (code) VALUES (:c) ON CONFLICT (code) DO NOTHING")
        else:
            sql = text("INSERT OR IGNORE INTO licenses (code) VALUES (:c)")
        for c in codes:
            conn.execute(sql, {"c": c})

    print(f"[OK] 已灌入 {len(codes)} 个验证码到数据库")
    print(f"   DB: {DB_URL.split('@')[-1] if '@' in DB_URL else DB_URL}")


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "../codes.txt"
    main(src)
