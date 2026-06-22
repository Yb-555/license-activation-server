"""验证码生成工具（开发者本地运行一次）。

产出：
  - codes_plain.txt : 1000 个验证码（带编号，给你保管/分发）
  - codes.txt       : 同样的码，一行一个，供 server/seed_db.py 灌进数据库

重新运行会生成全新一批码（需重新灌库，旧码作废）。
"""
import secrets

CHARSET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 去掉易混淆 0 1 O I L
PREFIX = "DBAO"
COUNT = 1000
GROUPS = 3
GROUP_LEN = 5


def make_code() -> str:
    parts = ["".join(secrets.choice(CHARSET) for _ in range(GROUP_LEN)) for _ in range(GROUPS)]
    return PREFIX + "-" + "-".join(parts)


def main():
    codes = set()
    while len(codes) < COUNT:
        codes.add(make_code())
    codes = sorted(codes)

    with open("codes_plain.txt", "w", encoding="utf-8") as f:
        f.write(f"# Five 验证码清单（共 {COUNT} 个），妥善保管\n")
        for i, c in enumerate(codes, 1):
            f.write(f"{i:04d}  {c}\n")

    with open("codes.txt", "w", encoding="utf-8") as f:
        for c in codes:
            f.write(c + "\n")

    print(f"[OK] 已生成 {len(codes)} 个验证码")
    print("   codes_plain.txt（带编号，给你看/发客户）")
    print("   codes.txt（一行一个，供 seed_db.py 灌库）")


if __name__ == "__main__":
    main()
