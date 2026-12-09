#!/usr/bin/env python3
"""
反倍盈股票池 — 近 3 年日线数据采集
================================================
功能：
    读取 data/analysis/fanbei/fanbei.csv（股票代码,股票简称,月涨跌幅最大值），
    为每家公司拉取最近 3 年（自然日）的前复权日 K 线全字段数据，
    输出 CSV：data/analysis/fanbei/{代码}_{名称}.csv

数据源（东方财富，沪深北三市通用）：
    ak.stock_zh_a_hist()  前复权日线：日期/开盘/收盘/最高/最低/成交量/成交额/振幅/涨跌幅/涨跌额/换手率

用法：
    python3 scripts/fetch_fanbei_data.py                             # 全量（约 10 分钟）
    python3 scripts/fetch_fanbei_data.py --codes 002583              # 只拉指定代码（测试）
    python3 scripts/fetch_fanbei_data.py --limit 10                  # 只拉前 10 家
    python3 scripts/fetch_fanbei_data.py --force                     # 已存在的也重拉
    python3 scripts/fetch_fanbei_data.py --years 2                   # 改为近 2 年
    python3 scripts/fetch_fanbei_data.py --pool x.csv --out dir/     # 自定义输入/输出

输出示例（002583_海能达.csv）：
    日期,开盘,收盘,最高,最低,成交量,成交额,振幅,涨跌幅,涨跌额,换手率
    2023-11-29,6.38,6.66,6.74,6.31,1000647,662496400,6.73,4.23,0.27,7.82
    ...
"""

import argparse
import csv
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import akshare as ak

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POOL = PROJECT_ROOT / "data" / "analysis" / "fanbei" / "fanbei.csv"
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "analysis" / "fanbei"

# 相邻请求间隔（秒），对数据源友好
REQUEST_INTERVAL = 0.35

CSV_COLUMNS = ["日期", "开盘", "收盘", "最高", "最低", "成交量", "成交额", "振幅", "涨跌幅", "涨跌额", "换手率"]


def load_pool(pool_csv):
    """读取股票池 CSV，返回 [(code, name), ...]（code 为 6 位纯数字）。"""
    if not pool_csv.exists():
        raise FileNotFoundError(f"未找到股票池文件: {pool_csv}")
    rows = []
    with open(pool_csv, encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header or "股票代码" not in header[0]:
            raise ValueError(f"{POOL_CSV} 格式异常：首列应为 股票代码")
        for r in reader:
            if not r or not r[0].strip():
                continue
            code = r[0].strip()
            name = r[1].strip() if len(r) > 1 else ""
            bare = re.sub(r"\.(SH|SZ|BJ)$", "", code, flags=re.I)
            rows.append((bare, name))
    return rows


def out_file(code, name, out_dir):
    """输出文件路径：{代码}_{名称}.csv（名称里的非法文件名字符替换掉）。"""
    safe_name = re.sub(r"[\\/:*?\"<>|\s]", "_", name) or "unknown"
    return out_dir / f"{code}_{safe_name}.csv"


def fetch_one(code, years, end_date):
    """拉取单只股票近 years 年前复权日线。返回 DataFrame 或 None。"""
    start = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=365 * years)).strftime("%Y%m%d")
    df = ak.stock_zh_a_hist(symbol=code, period="daily", start_date=start, end_date=end_date, adjust="qfq")
    if df is None or df.empty:
        return None
    return df


def save_csv(df, path):
    """落盘为 CSV（统一列顺序，去掉东财返回的 股票代码 冗余列）。"""
    cols = [c for c in CSV_COLUMNS if c in df.columns]
    df[cols].to_csv(path, index=False, encoding="utf-8-sig")


def main():
    ap = argparse.ArgumentParser(description="反倍盈股票池近 3 年日线采集")
    ap.add_argument("--pool", default=str(DEFAULT_POOL), help="股票池 CSV 路径")
    ap.add_argument("--out", default=str(DEFAULT_OUT_DIR), help="输出目录")
    ap.add_argument("--codes", default="", help="只拉指定代码（逗号分隔，如 002583,600611）")
    ap.add_argument("--limit", type=int, default=0, help="只拉前 N 家（0=不限制）")
    ap.add_argument("--years", type=int, default=3, help="拉取年数，默认 3")
    ap.add_argument("--force", action="store_true", help="已存在的文件也重新拉取")
    args = ap.parse_args()

    pool_csv = Path(args.pool)
    out_dir = Path(args.out)
    pool = load_pool(pool_csv)
    if args.codes:
        want = {c.strip() for c in args.codes.split(",") if c.strip()}
        pool = [(c, n) for c, n in pool if c in want]
    if args.limit > 0:
        pool = pool[: args.limit]
    if not pool:
        print("无待处理公司（检查 --codes / 股票池内容）")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    end_date = datetime.now().strftime("%Y%m%d")
    print(f"股票池 {len(pool)} 家 | 年限 {args.years} 年 | 截止 {end_date} | 输出 {out_dir}/")

    ok, skip, fail = 0, 0, []
    t0 = time.time()
    for i, (code, name) in enumerate(pool, 1):
        f = out_file(code, name, out_dir)
        if f.exists() and not args.force:
            skip += 1
            continue
        try:
            df = fetch_one(code, args.years, end_date)
            if df is None or df.empty:
                fail.append((code, name, "无数据(可能退市/停牌/代码错误)"))
            else:
                save_csv(df, f)
                ok += 1
                print(f"  [{i}/{len(pool)}] {code} {name}: {len(df)} 行 → {f.name}")
        except KeyboardInterrupt:
            print("\n用户中断，已保存进度（重跑自动跳过已完成）")
            break
        except Exception as e:
            fail.append((code, name, str(e)[:80]))
        time.sleep(REQUEST_INTERVAL)

    dt = time.time() - t0
    print(f"\n完成: 成功 {ok} | 跳过(已存在) {skip} | 失败 {len(fail)} | 耗时 {dt:.0f}s")
    if fail:
        print("失败清单:")
        for code, name, err in fail:
            print(f"  {code} {name}: {err}")


if __name__ == "__main__":
    main()
