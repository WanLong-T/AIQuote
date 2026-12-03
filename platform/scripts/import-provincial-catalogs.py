from __future__ import annotations

import json
import os
from pathlib import Path

import pymysql
from openpyxl import load_workbook


ROOT = Path(r"D:\工程投标智能决策系统\模块2")
REPO = Path(__file__).resolve().parents[2]


def load_env() -> None:
    env_file = REPO / "platform" / ".env.local"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def text(value) -> str:
    return "" if value is None else str(value).strip()


def read_bill(path: Path) -> list[tuple]:
    sheet = load_workbook(path, read_only=True, data_only=True).active
    rows = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        code, name, unit = text(values[0]), text(values[1]), text(values[2] if len(values) == 3 else values[3])
        if not code or not name:
            continue
        rows.append((code, unit, name, "[]", "[]", "[]"))
    return rows


def read_shandong_quota(path: Path) -> list[tuple]:
    sheet = load_workbook(path, read_only=True, data_only=True).active
    rows = []
    for values in sheet.iter_rows(min_row=3, values_only=True):
        code, name, unit = text(values[0]), text(values[1]), text(values[3])
        if not code or not name:
            continue
        groups = []
        for label, index in (("人工费（一般计税）", 10), ("材料费（一般计税）", 11), ("机械费（一般计税）", 12)):
            value = values[index] if len(values) > index else None
            groups.append([] if value in (None, "") else [{"编码": "", "名称": label, "单位": "元", "消耗量": str(value)}])
        rows.append((code, unit, name, *(json.dumps(group, ensure_ascii=False) for group in groups)))
    return rows


def read_shandong_earthwork_quota(path: Path) -> list[tuple]:
    sheet = load_workbook(path, read_only=True, data_only=True).active
    rows = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        code, name, unit = text(values[0]), text(values[1]), text(values[3])
        if not code or not name:
            continue
        labour = [] if not text(values[4]) else [{"编码": "", "名称": "综合工日", "单位": "工日", "消耗量": text(values[4])}]
        machine = [] if text(values[5]) in ("", "-") else [{"编码": "", "名称": text(values[5]), "单位": "台班", "消耗量": text(values[6])}]
        rows.append((code, unit, name, json.dumps(labour, ensure_ascii=False), "[]", json.dumps(machine, ensure_ascii=False)))
    return rows


def main() -> None:
    load_env()
    connection = pymysql.connect(
        host=os.getenv("QUOTA_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("QUOTA_DB_PORT", "3306")),
        user=os.getenv("QUOTA_DB_USER", "root"),
        password=os.getenv("QUOTA_DB_PASSWORD", ""),
        database=os.getenv("QUOTA_DB_NAME", "tender_ai_quota"),
        charset="utf8mb4",
        autocommit=False,
    )
    sources = [
        ("江苏省", 2024, "建筑工程", "bill", "江苏2024房屋建筑与装饰工程清单", ROOT / "江苏/清单/房屋建筑与装饰工程/江苏2024清单规范-房屋建筑与装饰工程.xlsx", read_bill),
        ("山东省", 2013, "建筑工程", "bill", "山东2013建筑工程清单", ROOT / "山东/清单/房屋建筑与装饰工程/山东2013清单规范-建筑工程.xlsx", read_bill),
        ("山东省", 2013, "安装工程", "bill", "山东2013安装工程清单", ROOT / "山东/清单/通用安装工程/山东2013清单规范-安装工程.xlsx", read_bill),
        ("山东省", 2013, "市政工程", "bill", "山东2013市政工程清单", ROOT / "山东/清单/市政工程/山东2013清单规范-市政工程.xlsx", read_bill),
        ("山东省", 2013, "矿山工程", "bill", "山东2013矿山工程清单", ROOT / "山东/清单/矿山工程/山东2013清单规范-矿山工程.xlsx", read_bill),
        ("山东省", 2013, "园林绿化工程", "bill", "山东2013园林绿化工程清单", ROOT / "山东/清单/园林绿化工程/山东2013清单规范-园林绿化工程.xlsx", read_bill),
        ("山东省", 2016, "建筑工程", "quota", "山东建筑工程价目表", ROOT / "山东/定额/房屋建筑与装饰工程/建筑工程价目表.xlsx", read_shandong_quota),
        ("山东省", 2016, "土方工程", "quota", "山东单独土方定额表", ROOT / "山东/定额/房屋建筑与装饰工程/单独土方定额表_修正版.xlsx", read_shandong_earthwork_quota),
    ]
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM quota_dataset")
            columns = {row[0] for row in cursor.fetchall()}
            if "catalog_type" not in columns:
                cursor.execute("ALTER TABLE quota_dataset ADD COLUMN catalog_type VARCHAR(20) NOT NULL DEFAULT 'quota' AFTER profession")
            if "source_file" not in columns:
                cursor.execute("ALTER TABLE quota_dataset ADD COLUMN source_file VARCHAR(500) NULL AFTER dataset_name")
            cursor.execute("UPDATE quota_dataset SET catalog_type='quota' WHERE catalog_type IS NULL OR catalog_type=''")
            for province, year, profession, catalog_type, name, path, reader in sources:
                if not path.exists():
                    raise FileNotFoundError(path)
                items = reader(path)
                cursor.execute(
                    "SELECT id FROM quota_dataset WHERE province=%s AND quota_year=%s AND profession=%s AND catalog_type=%s ORDER BY id DESC LIMIT 1",
                    (province, year, profession, catalog_type),
                )
                existing = cursor.fetchone()
                if existing:
                    dataset_id = existing[0]
                    cursor.execute("DELETE FROM quota_item WHERE dataset_id=%s", (dataset_id,))
                    cursor.execute("UPDATE quota_dataset SET dataset_name=%s, source_file=%s, item_count=%s WHERE id=%s", (name, str(path), len(items), dataset_id))
                else:
                    cursor.execute(
                        "INSERT INTO quota_dataset(province,quota_year,profession,catalog_type,dataset_name,source_file,item_count) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                        (province, year, profession, catalog_type, name, str(path), len(items)),
                    )
                    dataset_id = cursor.lastrowid
                cursor.executemany(
                    "INSERT INTO quota_item(dataset_id,quota_code,unit,project,labor,material,machine) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                    [(dataset_id, *item) for item in items],
                )
                print(f"{province} {profession} {catalog_type}: {len(items)}")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
