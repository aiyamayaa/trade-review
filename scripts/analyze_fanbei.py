#!/usr/bin/env python3
"""
反倍盈股票池 — 涨幅超 100% 区间特征分析 & 可量化算法生成
================================================
功能：
    1. 遍历 data/analysis/fanbei/ 下每个公司的近 3 年日线 CSV
    2. 识别「涨幅 ≥ 100%」的上涨区间（20 日新低起涨 → 60 个交易日内翻倍）
    3. 提取上涨前 30/10/5 天、以及上涨前 5 天的可量化特征
    4. 聚合统计，输出：
       - analysis_report.md        分析文档（各特征的中位数/分布 + 结论）
       - fanbei_events.csv         事件级特征明细（每条上涨区间一行）
       - fanbei_signal_params.json 学到的特征分布参数
       - fanbei_signal.py          可量化评分算法（自包含，可直接对任意个股打分）

用法：
    python3 scripts/analyze_fanbei.py [--pool-dir data/analysis/fanbei]

依赖：numpy pandas（与采集脚本同环境）
"""

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = PROJECT_ROOT / "data" / "analysis" / "fanbei"

# ---- 事件识别参数 ----
TROUGH_LOOKBACK = 20       # 起涨点需为近 20 日最低（相对低点/回踩）
DOUBLE_HORIZON = 60        # 翻倍窗口：20 日新低后 60 个交易日内
GAIN_THRESHOLD = 1.0       # 涨幅阈值：100%

# ---- 特征定义 ----
LOOKBACKS = [30, 10, 5]    # 上涨前窗口（交易日）
RISE_DAYS = 5              # 上涨过程取前 5 天


def load_stocks(pool_dir):
    """加载全部个股日线，返回 [(code, name, df), ...]；df 含 ret 列（按日期升序）。"""
    stocks = []
    for f in sorted(pool_dir.glob("*.csv")):
        if f.name == "fanbei.csv":
            continue
        try:
            df = pd.read_csv(f)
        except Exception:
            continue
        if "收盘" not in df.columns or len(df) < 10:
            continue
        df = df.sort_values("日期").reset_index(drop=True)
        df["ret"] = pd.to_numeric(df["收盘"], errors="coerce").pct_change(fill_method=None)
        code, _, name = f.stem.partition("_")
        stocks.append((code, name, df))
    return stocks


def detect_events(df):
    """识别涨幅 ≥100% 的上涨区间。返回 [(start_idx, end_idx, gain), ...]（去重后）。"""
    closes = pd.to_numeric(df["收盘"], errors="coerce").to_numpy(dtype=float)
    n = len(closes)
    raw = []
    for i in range(n):
        lo = max(0, i - TROUGH_LOOKBACK + 1)
        if closes[i] <= 0 or closes[i] != closes[lo:i + 1].min():
            continue  # 不是 20 日新低
        base = closes[i]
        hi = min(n, i + DOUBLE_HORIZON + 1)
        if i + 1 >= hi:
            continue
        seg = closes[i + 1:hi]
        k = int(np.argmax(seg))
        peak = seg[k]
        gain = peak / base - 1
        if gain >= GAIN_THRESHOLD:
            raw.append((i, i + 1 + k, gain))
    # 去重：按涨幅降序贪心保留互不重叠的区间
    raw.sort(key=lambda e: -e[2])
    kept = []
    for s, en, g in raw:
        if any(not (en < ks or s > ke) for ks, ke, _ in kept):
            continue
        kept.append((s, en, g))
    kept.sort(key=lambda e: e[0])
    return kept


def window_features(df, i, L):
    """上涨前 L 天的特征。返回 dict（数据不足时为 None）。"""
    if i < L:
        return None
    pre = df.iloc[i - L:i]
    closes = pd.to_numeric(df["收盘"], errors="coerce").to_numpy(dtype=float)
    vol = pd.to_numeric(df["成交量"], errors="coerce").to_numpy(dtype=float)
    rets = pd.to_numeric(df["ret"], errors="coerce").to_numpy(dtype=float)

    base = max(0, i - 60)  # 60 日成交量基线
    base_vol = vol[base:i]
    base_vol_mean = float(np.nanmean(base_vol)) if base_vol.size else np.nan
    pre_vol_mean = float(np.nanmean(vol[i - L:i]))
    vol_ratio = (pre_vol_mean / base_vol_mean) if base_vol_mean and base_vol_mean > 0 else np.nan

    turn = np.nan
    if "换手率" in df.columns:
        t = pd.to_numeric(df["换手率"], errors="coerce").to_numpy(dtype=float)[i - L:i]
        turn = float(np.nanmean(t))

    ret_win = rets[i - L:i]
    return {
        f"ret_{L}": float(closes[i - 1] / closes[i - L] - 1) if closes[i - L] else np.nan,
        f"mean_ret_{L}": float(np.nanmean(ret_win)),
        f"std_ret_{L}": float(np.nanstd(ret_win)),
        f"max_down_{L}": float(np.nanmin(ret_win)) if ret_win.size else np.nan,
        f"max_up_{L}": float(np.nanmax(ret_win)) if ret_win.size else np.nan,
        f"vol_ratio_{L}": vol_ratio,
        f"turn_{L}": turn,
    }


def rise_features(df, i):
    """上涨过程前 5 天特征。返回 dict（数据不足时为 None）。"""
    n = len(df)
    if i + RISE_DAYS > n:
        return None
    seg = df.iloc[i:i + RISE_DAYS]
    closes = pd.to_numeric(df["收盘"], errors="coerce").to_numpy(dtype=float)
    vol = pd.to_numeric(df["成交量"], errors="coerce").to_numpy(dtype=float)
    rets = pd.to_numeric(df["ret"], errors="coerce").to_numpy(dtype=float)

    base = max(0, i - 30)
    base_vol_mean = float(np.nanmean(vol[base:i])) if base < i else np.nan
    rise_vol_mean = float(np.nanmean(vol[i:i + RISE_DAYS]))
    vol_ratio = (rise_vol_mean / base_vol_mean) if base_vol_mean and base_vol_mean > 0 else np.nan

    ret_win = rets[i:i + RISE_DAYS]
    return {
        "rise_ret_5": float(closes[i + RISE_DAYS - 1] / closes[i] - 1) if closes[i] else np.nan,
        "rise_mean_5": float(np.nanmean(ret_win)),
        "rise_std_5": float(np.nanstd(ret_win)),
        "rise_maxup_5": float(np.nanmax(ret_win)) if ret_win.size else np.nan,
        "rise_vol_ratio_5": vol_ratio,
    }


def fmt(x, nd=2, suffix=""):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    if isinstance(x, float):
        return f"{x:.{nd}f}{suffix}"
    return f"{x}{suffix}"


def pct(x):
    """小数 → 百分比字符串"""
    return fmt(None if x is None else x * 100, 1, "%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool-dir", default=str(DEFAULT_DIR))
    args = ap.parse_args()
    pool_dir = Path(args.pool_dir)

    stocks = load_stocks(pool_dir)
    print(f"加载 {len(stocks)} 只个股日线")

    # 收集所有事件的特征
    all_features = {f"ret_{L}": [] for L in LOOKBACKS}
    all_features.update({f"mean_ret_{L}": [] for L in LOOKBACKS})
    all_features.update({f"std_ret_{L}": [] for L in LOOKBACKS})
    all_features.update({f"max_down_{L}": [] for L in LOOKBACKS})
    all_features.update({f"max_up_{L}": [] for L in LOOKBACKS})
    all_features.update({f"vol_ratio_{L}": [] for L in LOOKBACKS})
    all_features.update({f"turn_{L}": [] for L in LOOKBACKS})
    all_features.update({
        "rise_ret_5": [], "rise_mean_5": [], "rise_std_5": [],
        "rise_maxup_5": [], "rise_vol_ratio_5": [],
    })
    all_features["gain"] = []
    all_features["dur_days"] = []
    all_features["code"] = []
    all_features["name"] = []
    all_features["start_date"] = []
    all_features["end_date"] = []

    n_events = 0
    for code, name, df in stocks:
        dates = df["日期"].astype(str).tolist()
        for s, en, g in detect_events(df):
            feat = {"code": code, "name": name,
                    "start_date": dates[s], "end_date": dates[en],
                    "gain": g, "dur_days": en - s}
            for L in LOOKBACKS:
                w = window_features(df, s, L)
                if w:
                    feat.update(w)
            r = rise_features(df, s)
            if r:
                feat.update(r)
            for k in all_features:
                all_features[k].append(feat.get(k, np.nan))
            n_events += 1
    print(f"识别到 {n_events} 个涨幅≥100% 的上涨区间")

    events_df = pd.DataFrame(all_features)
    # 事件明细落盘
    events_df.to_csv(pool_dir / "fanbei_events.csv", index=False, encoding="utf-8-sig")

    # ===== 学到的特征分布（用于算法） =====
    numeric_cols = [c for c in all_features if c not in ("code", "name", "start_date", "end_date")]
    params = {}
    for c in numeric_cols:
        v = pd.to_numeric(events_df[c], errors="coerce").dropna().to_numpy()
        if v.size:
            params[c] = {
                "mean": float(np.nanmean(v)),
                "median": float(np.nanmedian(v)),
                "std": float(np.nanstd(v)),
                "p10": float(np.nanpercentile(v, 10)),
                "p90": float(np.nanpercentile(v, 90)),
                "q25": float(np.nanpercentile(v, 25)),
                "q75": float(np.nanpercentile(v, 75)),
            }

    # ===== 生成分析文档 =====
    lines = []
    add = lines.append
    add("# 反倍盈股票池 · 涨幅超 100% 区间特征分析\n")
    add("> 数据范围：543 只个股近 3 年前复权日线；识别「20 日新低起涨 → 60 个交易日内翻倍」的上涨区间。\n")
    add(f"> 识别到的上涨区间总数：**{n_events}** 个\n")
    add("> 阅读说明：「均值」是简单平均（会被极端妖股拉偏）；「80%集中区间」= 去掉最低 10% 和最高 10% 后，"
        "大多数样本落到的范围 [P10, P90]，更能反映普遍水平。\n")

    def stat_row(label, key, scale=100.0, unit="%"):
        """scale=100 → 小数转百分号；scale=1 且 unit='%' → 值本就是百分比，仅加符号。"""
        p = params.get(key)
        if not p:
            return f"| {label} | — | — | — | — |"
        mean = p["mean"] * scale
        med = p["median"] * scale
        std = p["std"] * scale
        lo = p["p10"] * scale
        hi = p["p90"] * scale
        return f"| {label} | {mean:.2f}{unit} | {med:.2f}{unit} | {std:.2f} | {lo:.2f}{unit} ~ {hi:.2f}{unit} |"

    HEAD = "| 指标 | 均值 | 中位数 | 标准差 | 80%集中区间(P10~P90) |"
    SEP = "|---|---|---|---|---|"

    # 上涨前 30/10/5 天
    add("## 一、上涨前的特征（按回看窗口）\n")
    for L in LOOKBACKS:
        add(f"### 上涨前 {L} 天\n")
        add(HEAD)
        add(SEP)
        add(stat_row("区间累计涨跌幅", f"ret_{L}"))
        add(stat_row("日均涨跌幅", f"mean_ret_{L}"))
        add(stat_row("日收益波动(σ)", f"std_ret_{L}"))
        add(stat_row("最大单日跌幅", f"max_down_{L}"))
        add(stat_row("最大单日涨幅", f"max_up_{L}"))
        add(stat_row("量比(相对60日均量)", f"vol_ratio_{L}", scale=1, unit=""))
        add(stat_row("平均换手率", f"turn_{L}", scale=1, unit="%"))
        add("")

    # 上涨启动后前 5 天
    add("## 二、上涨启动后前 5 天的特征\n")
    add(HEAD)
    add(SEP)
    add(stat_row("前5天累计涨幅", "rise_ret_5"))
    add(stat_row("日均涨幅", "rise_mean_5"))
    add(stat_row("日收益波动(σ)", "rise_std_5"))
    add(stat_row("最大单日涨幅", "rise_maxup_5"))
    add(stat_row("量比(相对前30日均量)", "rise_vol_ratio_5", scale=1, unit=""))
    add("")

    # 整体区间
    add("## 三、上涨区间整体\n")
    add("| 指标 | 均值 | 中位数 | 80%集中区间(P10~P90) |")
    add("|---|---|---|---|")
    if "gain" in params:
        g = params["gain"]
        add(f"| 区间总涨幅 | {g['mean']*100:.1f}% | {g['median']*100:.1f}% | {g['p10']*100:.1f}% ~ {g['p90']*100:.1f}% |")
    if "dur_days" in params:
        d = params["dur_days"]
        add(f"| 持续交易日 | {d['mean']:.0f} | {d['median']:.0f} | {d['p10']:.0f} ~ {d['p90']:.0f} |")
    add("")

    # 结论
    add("## 四、可量化的规律小结\n")
    for L in LOOKBACKS:
        p = params.get("ret_" + str(L))
        sign = "下跌/回踩" if p and p["median"] < 0 else "上涨"
        vkey = "vol_ratio_" + str(L)
        vp = params.get(vkey)
        vol_median = fmt(vp["median"], 2) if vp else "—"
        vol_desc = "放量" if (vp and vp["median"] > 1) else "缩量/平量"
        add("- **上涨前 {} 天**：区间涨跌幅中位数约 {}（{}），量比中位数 {}（{}）。".format(
            L, fmt(p["median"] * 100, 1) if p else "—", sign, vol_median, vol_desc))
    p5 = params.get("rise_vol_ratio_5")
    p5r = params.get("rise_ret_5")
    rise_desc = "放量启动" if (p5 and p5["median"] > 1) else "未明显放量"
    add("- **上涨启动后前 5 天**：累计涨幅中位数 {}%，量比（相对前30日）中位数 {}（{}）。".format(
        fmt(p5r["median"] * 100, 1) if p5r else "—",
        fmt(p5["median"], 2) if p5 else "—", rise_desc))
    add("")
    add("> 说明：以上统计基于「已翻倍」的赢家样本，缺少对照组，不能直接当作预测概率；"
        "但可把中位数画像当作「反倍盈前兆」的相似度基准，用 `fanbei_signal.py` 对任意个股打分筛选。\n")

    (pool_dir / "analysis_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("已生成 analysis_report.md")

    # ===== 生成算法文件 =====
    json.dump(params, (pool_dir / "fanbei_signal_params.json").open("w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("已生成 fanbei_signal_params.json")

    signal_src = render_signal_script(params)
    (pool_dir / "fanbei_signal.py").write_text(signal_src, encoding="utf-8")
    print("已生成 fanbei_signal.py")

    print(f"\n全部完成 → {pool_dir}/")


def render_signal_script(params):
    """生成自包含的评分算法脚本（把学到的参数内嵌进去）。"""
    params_py = json.dumps(params, ensure_ascii=False, indent=4)
    return f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
反倍盈潜力评分算法（自包含）
================================================
原理：
    基于「涨幅≥100% 区间」的历史统计，总结出上涨前 30/10/5 天及上涨前 5 天的
    典型画像（中位数 + 标准差，见 PARAMS）。对任意个股，按当前区间特征与典型
    画像的相似度打分（0~100），分数越高越接近历史「翻倍前兆」。

重要说明：
    样本只有「已翻倍」的赢家、没有对照组，因此这是「形态相似度筛选器」，
    不是概率预测器。分数高 = 更符合历史翻倍前的量价形态，仍需结合基本面/
    题材/大盘环境人工判断。

用法：
    python3 fanbei_signal.py --csv 002583_海能达.csv
    # 或指定股票池目录批量打分：
    python3 fanbei_signal.py --dir . --top 20

输出：0~100 分 + 各特征明细。
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

PARAMS = {params_py}

LOOKBACKS = [30, 10, 5]
RISE_DAYS = 5


def load_df(path):
    df = pd.read_csv(path)
    df = df.sort_values("日期").reset_index(drop=True)
    df["ret"] = pd.to_numeric(df["收盘"], errors="coerce").pct_change(fill_method=None)
    return df


def _features(df):
    """取数据末尾一段当作"当前最近区间"，计算各特征。"""
    closes = pd.to_numeric(df["收盘"], errors="coerce").to_numpy(float)
    vol = pd.to_numeric(df["成交量"], errors="coerce").to_numpy(float)
    rets = pd.to_numeric(df["ret"], errors="coerce").to_numpy(float)
    n = len(df)
    if n < 60:
        raise ValueError("数据不足 60 个交易日，无法计算特征")
    i = n  # 以最近一天为"起涨前"终点
    out = {{}}
    for L in LOOKBACKS:
        base_vol = np.nanmean(vol[i-60:i])
        pre_vol = np.nanmean(vol[i-L:i])
        out[f"ret_{{L}}"] = float(closes[i-1]/closes[i-L] - 1)
        out[f"mean_ret_{{L}}"] = float(np.nanmean(rets[i-L:i]))
        out[f"std_ret_{{L}}"] = float(np.nanstd(rets[i-L:i]))
        out[f"max_down_{{L}}"] = float(np.nanmin(rets[i-L:i]))
        out[f"max_up_{{L}}"] = float(np.nanmax(rets[i-L:i]))
        out[f"vol_ratio_{{L}}"] = float(pre_vol/base_vol) if base_vol > 0 else np.nan
        out[f"turn_{{L}}"] = float(np.nanmean(pd.to_numeric(df["换手率"], errors="coerce").to_numpy(float)[i-L:i])) if "换手率" in df.columns else np.nan
    # 用最近 5 天当作"上涨前 5 天"
    r5 = rets[i-RISE_DAYS:i]
    out["rise_ret_5"] = float(closes[i-1]/closes[i-RISE_DAYS] - 1)
    out["rise_mean_5"] = float(np.nanmean(r5))
    out["rise_std_5"] = float(np.nanstd(r5))
    out["rise_maxup_5"] = float(np.nanmax(r5))
    out["rise_vol_ratio_5"] = float(np.nanmean(vol[i-RISE_DAYS:i])/np.nanmean(vol[i-30:i]))
    return out


def _similarity(value, p):
    """单特征相似度：|z| 越小越接近典型画像 → 得分 0~1。"""
    if value is None or math.isnan(value) or p is None or not p.get("std"):
        return 0.5
    z = abs(value - p["median"]) / (p["std"] + 1e-9)
    return 1.0 / (1.0 + z)   # z=0 → 1.0，z=3 → 0.25


def score_df(df):
    """返回 (总分0~100, 特征dict, 明细dict)。"""
    feat = _features(df)
    detail = {{}}
    parts = []
    weights = {{
        # 上涨前的量价画像权重（经验值，可在 PARAMS 基础上调整）
        "ret_30": 1.5, "vol_ratio_30": 1.0, "std_ret_30": 0.5,
        "ret_10": 1.5, "vol_ratio_10": 1.0, "std_ret_10": 0.5, "turn_10": 0.5,
        "ret_5": 1.5, "vol_ratio_5": 1.0, "std_ret_5": 0.5,
        "max_down_10": 0.5,
    }}
    wsum = 0.0
    for k, w in weights.items():
        if k not in feat:
            continue
        s = _similarity(feat[k], PARAMS.get(k))
        detail[k] = s
        parts.append(s * w)
        wsum += w
    score = 100.0 * sum(parts) / wsum if wsum else 0.0
    return score, feat, detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="", help="单个 CSV 路径")
    ap.add_argument("--dir", default="", help="目录，批量打分")
    ap.add_argument("--top", type=int, default=0, help="批量时只输出前 N 名")
    args = ap.parse_args()

    if args.csv:
        df = load_df(args.csv)
        score, feat, detail = score_df(df)
        print(f"\\n===== {{Path(args.csv).name}} =====")
        print(f"反倍盈潜力评分：{{score:.1f}} / 100")
        print("\\n关键特征（当前值 | 典型中位数）：")
        for k in ("ret_30", "vol_ratio_30", "ret_10", "vol_ratio_10", "turn_10", "ret_5", "vol_ratio_5"):
            if k in feat and k in PARAMS:
                print(f"  {{k:15s}} {{feat[k]:+.3f}}  vs  {{PARAMS[k]['median']:+.3f}}")
        return

    if args.dir:
        d = Path(args.dir)
        rows = []
        for f in sorted(d.glob("*.csv")):
            if f.name == "fanbei.csv" or f.name == "fanbei_events.csv":
                continue
            try:
                df = load_df(f)
                s, _, _ = score_df(df)
                rows.append((s, f.name))
            except Exception:
                continue
        rows.sort(key=lambda x: -x[0])
        if args.top > 0:
            rows = rows[: args.top]
        print(f"\\n===== 批量评分（共 {{len(rows)}} 只）=====")
        for s, name in rows:
            print(f"  {{s:5.1f}}  {{name}}")
        return

    ap.print_help()


if __name__ == "__main__":
    main()
'''


if __name__ == "__main__":
    main()
