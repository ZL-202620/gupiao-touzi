#!/usr/bin/env python3
"""
GitHub Actions 盘后数据更新脚本（方案 A · 完整复刻 v2.7 全维度 ETF & A股监测台）
主数据源：腾讯财经（qt.gtimg.cn + web.ifzq.gtimg.cn，不封 IP、零 Key、零第三方依赖）
输出：
  - data/recent.json          供 monitor.html「行情看板 / 持仓决策 / 热力图 / 国家队雷达 / 复盘报告」使用
  - data/stocks.json          供 monitor.html「股票行情 #stocks」行业卡片墙、排行表与日K弹窗使用
  - data/market_summary.json  供「早日发发发」工作台首页读取的大盘温度与行业强弱摘要
"""
from __future__ import annotations

import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
CN_TZ = timezone(timedelta(hours=8))

ETF_CATEGORIES = [
    {"id": "broad", "name": "宽基指数"},
    {"id": "tech", "name": "科技AI"},
    {"id": "dividend", "name": "红利央企"},
    {"id": "finance", "name": "券商金融"},
    {"id": "consumer", "name": "消费医药"},
    {"id": "cross", "name": "跨境港美"},
    {"id": "commodity", "name": "黄金债券"},
]

ETF_GROUPS = [
    {
        "id": "hs300", "name": "沪深300", "category": "broad", "bucket": "core",
        "index_code": "sh000300",
        "etfs": [("510310", "沪深300ETF易方达"), ("510300", "沪深300ETF"), ("159919", "沪深300ETF嘉实")],
    },
    {
        "id": "sz50", "name": "上证50", "category": "broad", "bucket": "core",
        "index_code": "sh000016",
        "etfs": [("510050", "上证50ETF"), ("510710", "上证50ETF博时")],
    },
    {
        "id": "zz500_1000", "name": "中证500/1000", "category": "broad", "bucket": "core",
        "index_code": "sh000905",
        "etfs": [("510500", "中证500ETF"), ("512100", "中证1000ETF"), ("512050", "中证A500ETF")],
    },
    {
        "id": "cyb_kc", "name": "创业板/科创50", "category": "broad", "bucket": "satellite",
        "index_code": "sz399006",
        "etfs": [("159915", "创业板ETF"), ("588000", "科创50ETF"), ("588080", "科创板50ETF")],
    },
    {
        "id": "semi", "name": "芯片半导体", "category": "tech", "bucket": "satellite",
        "index_code": "sh000688",
        "etfs": [("588200", "科创芯片ETF"), ("512480", "半导体ETF"), ("159995", "芯片ETF"), ("512760", "芯片ETF国泰")],
    },
    {
        "id": "ai_robot", "name": "AI算力/机器人", "category": "tech", "bucket": "satellite",
        "index_code": "sz399006",
        "etfs": [("159819", "人工智能ETF"), ("515880", "通信ETF"), ("562500", "机器人ETF"), ("515000", "科技ETF")],
    },
    {
        "id": "soe_div", "name": "央企红利", "category": "dividend", "bucket": "defense",
        "index_code": "sh000001",
        "etfs": [("561580", "央企红利ETF"), ("515900", "央企创新ETF"), ("510880", "红利ETF"), ("512890", "红利低波ETF")],
    },
    {
        "id": "bank_coal", "name": "银行/煤炭防御", "category": "dividend", "bucket": "defense",
        "index_code": "sh000016",
        "etfs": [("512800", "银行ETF"), ("515220", "煤炭ETF")],
    },
    {
        "id": "broker", "name": "证券金融", "category": "finance", "bucket": "satellite",
        "index_code": "sh000001",
        "etfs": [("512000", "券商ETF"), ("512880", "证券ETF")],
    },
    {
        "id": "consumer_med", "name": "消费/医药", "category": "consumer", "bucket": "satellite",
        "index_code": "sh000300",
        "etfs": [("512690", "酒ETF"), ("159928", "消费ETF"), ("512010", "医药ETF"), ("512170", "医疗ETF")],
    },
    {
        "id": "hk_us", "name": "港股/美日跨境", "category": "cross", "bucket": "core",
        "index_code": "sh000300",
        "etfs": [("520990", "港股通央企红利ETF"), ("513180", "恒生科技指数ETF"), ("513130", "恒生科技ETF"),
                 ("513500", "标普500ETF"), ("513100", "纳指ETF"), ("513520", "日经ETF")],
    },
    {
        "id": "gold_bond", "name": "黄金/商品/国债", "category": "commodity", "bucket": "defense",
        "index_code": "sh000001",
        "etfs": [("518880", "黄金ETF"), ("159934", "黄金ETF易方达"), ("512400", "有色金属ETF"), ("511090", "30年国债ETF")],
    },
]

STOCK_CATEGORIES = [
    {"id": "sh_main", "name": "沪市主板"},
    {"id": "sz_main", "name": "深市主板"},
    {"id": "cyb", "name": "创业板"},
    {"id": "kcb", "name": "科创板"},
]

STOCK_GROUPS = [
    {"id": "ai_cpo", "name": "AI算力/CPO", "stocks": ["300308", "300502", "300394", "601138", "603019", "000977"]},
    {"id": "pcb_elec", "name": "PCB/电子", "stocks": ["002463", "300476", "002384", "002138", "002475", "002916"]},
    {"id": "semi_chip", "name": "半导体/芯片", "stocks": ["688981", "688256", "688041", "002371", "688012", "603501"]},
    {"id": "robot", "name": "人形机器人", "stocks": ["688017", "002050", "601689", "300124", "002747", "603728"]},
    {"id": "bank_div", "name": "银行/央企红利", "stocks": ["601398", "601288", "600036", "600900", "600941", "601088"]},
    {"id": "new_energy", "name": "新能源/汽车", "stocks": ["300750", "002594", "601127", "300274", "601012", "002460"]},
    {"id": "liquor_cons", "name": "消费/白酒", "stocks": ["600519", "000858", "000568", "000333", "600887", "601888"]},
    {"id": "pharma", "name": "医药生物", "stocks": ["600276", "300760", "603259", "000661", "688271"]},
    {"id": "broker_ins", "name": "券商/非银", "stocks": ["600030", "300059", "601318", "601628", "601211"]},
    {"id": "metals", "name": "有色/黄金资源", "stocks": ["601899", "600547", "600489", "603993", "601600"]},
]


def to_tx_code(code: str) -> str:
    c = str(code).strip().lower()
    if c.startswith(("sh", "sz", "bj")):
        return c
    if c.startswith(("92", "4", "8")):
        return "bj" + c
    if c in ("000300", "000905", "000016", "000688", "000852"):
        return "sh" + c
    if c.startswith(("5", "6", "9")):
        return "sh" + c
    return "sz" + c


def fetch_tencent_quotes(tx_codes: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    unique = list(dict.fromkeys(tx_codes))
    for i in range(0, len(unique), 40):
        chunk = unique[i : i + 40]
        url = "https://qt.gtimg.cn/q=" + ",".join(chunk)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        raw = urllib.request.urlopen(req, timeout=15).read().decode("gbk", "replace")
        for line in raw.strip().split(";"):
            if "=" not in line or '"' not in line:
                continue
            key = line.split("=")[0].split("_")[-1].strip()
            vals = line.split('"')[1].split("~")
            if len(vals) < 47:
                continue

            def f(idx: int) -> float:
                try:
                    return float(vals[idx]) if vals[idx] else 0.0
                except ValueError:
                    return 0.0

            out[key] = {
                "tx": key,
                "code": key[2:],
                "name": vals[1],
                "price": f(3),
                "prev": f(4),
                "open": f(5),
                "chg": f(32),
                "high": f(33),
                "low": f(34),
                "amount_yuan": round(f(37) * 10000.0, 2),
                "amount_yi": round(f(37) / 10000.0, 3),
                "turnover": f(38),
                "pe": f(39),
                "nmc_wan": round(f(44) * 10000.0, 2),
                "mcap_yi": round(f(45), 2),
                "pb": f(46),
            }
    return out


def fetch_kline_one(tx: str, count: int = 60) -> tuple[str, list[tuple[str, float, float]]]:
    url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={tx},day,,,{count},qfq"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://gu.qq.com/"})
    try:
        raw = urllib.request.urlopen(req, timeout=12).read().decode("utf-8", "replace")
        js = json.loads(raw)
        node = (js.get("data") or {}).get(tx) or {}
        items = node.get("qfqday") or node.get("day") or []
        rows = []
        for it in items:
            if len(it) < 6:
                continue
            d = str(it[0])[:10]
            close = float(it[2])
            vol = float(it[5])
            # 腾讯日K volume 科创板为股，其余为手；估算成交额(亿元)
            mult = 1.0 if tx[2:].startswith(("688", "689")) else 100.0
            amt_yi = round((vol * mult * close) / 1e8, 3) if close > 0 else 0.0
            rows.append((d, round(close, 4), amt_yi))
        return tx, rows
    except Exception:
        return tx, []


def fetch_klines_batch(tx_codes: list[str], count: int = 60) -> dict[str, list[tuple[str, float, float]]]:
    unique = list(dict.fromkeys(tx_codes))
    out: dict[str, list[tuple[str, float, float]]] = {}
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(fetch_kline_one, tx, count) for tx in unique]
        for fut in as_completed(futs):
            tx, rows = fut.result()
            if rows:
                out[tx] = rows
    return out


def pack_klines(kmap: dict[str, list[tuple[str, float, float]]], use_code_key: bool = False):
    all_dates = sorted({d for rows in kmap.values() for d, _, _ in rows})
    date_idx = {d: i for i, d in enumerate(all_dates)}
    packed = {}
    for tx, rows in kmap.items():
        k = tx[2:] if use_code_key else tx
        idxs, closes, amts = [], [], []
        for d, c, a in rows:
            idxs.append(date_idx[d])
            closes.append(c)
            amts.append(a)
        packed[k] = [idxs, closes, amts]
    return all_dates, packed


def main() -> None:
    now_str = datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    out_dir = Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Collect all ETF + Index codes
    etf_txs = []
    idx_txs = []
    universe = []
    for g in ETF_GROUPS:
        if g.get("index_code"):
            idx_txs.append(g["index_code"])
        for code, name in g["etfs"]:
            etf_txs.append(to_tx_code(code))
            universe.append([code, name, g["id"], g["name"], g["category"]])

    stock_codes = [c for g in STOCK_GROUPS for c in g["stocks"]]
    stock_txs = [to_tx_code(c) for c in stock_codes]

    quotes = fetch_tencent_quotes(etf_txs + idx_txs + stock_txs)
    etf_kmap = fetch_klines_batch(etf_txs + idx_txs, count=65)
    stock_kmap = fetch_klines_batch(stock_txs, count=65)

    # Update ETF names with live Tencent names & build fallback_nav + packed shares approximation
    etf_dates, packed_etf_klines = pack_klines(etf_kmap, use_code_key=False)
    fallback_nav = {}
    packed_shares = {}
    share_dates = etf_dates[-20:] if len(etf_dates) >= 20 else etf_dates
    share_date_idx = {d: i for i, d in enumerate(share_dates)}

    for g in ETF_GROUPS:
        ic = g.get("index_code")
        g["index_name"] = (quotes.get(ic, {}).get("name") if ic else None) or g["name"]
        updated_etfs = []
        for code, name in g["etfs"]:
            tx = to_tx_code(code)
            q = quotes.get(tx)
            real_name = q["name"] if q and q.get("name") else name
            updated_etfs.append([code, real_name])
            if q and q["price"] > 0:
                fallback_nav[code] = q["price"]
                # 用流通规模/现价估算日度份额基准，保证热力图与盘后复盘卡片有真实规模支撑
                scale_yi = round(q["mcap_yi"] or (q["nmc_wan"] / 10000.0), 2)
                shares_yi = round(scale_yi / q["price"], 2) if q["price"] > 0 else 0.0
                rows = etf_kmap.get(tx, [])
                idxs, shs, scs, fls = [], [], [], []
                for d, close, amt in rows:
                    if d in share_date_idx:
                        idxs.append(share_date_idx[d])
                        shs.append(shares_yi)
                        scs.append(round(shares_yi * close, 2))
                        fls.append(0.0)
                if idxs:
                    packed_shares[code] = [idxs, shs, scs, fls]
        g["etfs"] = updated_etfs

    asset_buckets = {g["id"]: {"bucket": g.get("bucket", "satellite")} for g in ETF_GROUPS}
    valuations = {}
    for g in ETF_GROUPS:
        ic = g.get("index_code")
        iq = quotes.get(ic, {})
        if iq.get("pe", 0) > 0:
            valuations[g["id"]] = {"pe": round(iq["pe"], 2), "pe_pct": None, "pb": round(iq.get("pb", 0), 2) or None, "pb_pct": None}

    recent_payload = {
        "generated_at": now_str,
        "categories": ETF_CATEGORIES,
        "groups": ETF_GROUPS,
        "universe": universe,
        "asset_buckets": asset_buckets,
        "valuations": valuations,
        "fallback_nav": fallback_nav,
        "kline_dates": etf_dates,
        "kline_days_count": len(etf_dates),
        "klines": packed_etf_klines,
        "share_date": share_dates[-1] if share_dates else "",
        "share_dates": share_dates,
        "share_days_count": len(share_dates),
        "shares": packed_shares,
        "date_bounds": {
            "min_date": etf_dates[0] if etf_dates else "",
            "max_date": etf_dates[-1] if etf_dates else "",
            "share_min": share_dates[0] if share_dates else "",
            "share_max": share_dates[-1] if share_dates else "",
        },
    }
    (out_dir / "recent.json").write_text(
        json.dumps(recent_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # 2. Build stocks.json matching STOCK_DATA schema
    stock_dates, packed_stock_klines = pack_klines(stock_kmap, use_code_key=True)
    snapshot = {}
    for code in stock_codes:
        tx = to_tx_code(code)
        q = quotes.get(tx)
        if not q:
            continue
        snapshot[code] = {
            "name": q["name"],
            "price": q["price"],
            "chg": q["chg"],
            "amount": q["amount_yuan"],
            "turnover": q["turnover"],
            "pe": q["pe"],
            "pb": q["pb"],
            "nmc": q["nmc_wan"],
        }

    stocks_payload = {
        "generated_at": now_str,
        "count": len(snapshot),
        "categories": STOCK_CATEGORIES,
        "groups": STOCK_GROUPS,
        "kline_dates": stock_dates,
        "klines": packed_stock_klines,
        "snapshot": snapshot,
    }
    (out_dir / "stocks.json").write_text(
        json.dumps(stocks_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # 3. Build market_summary.json for「早日发发发」workbench homepage
    ind_rank = []
    for g in STOCK_GROUPS:
        vals = [snapshot[c] for c in g["stocks"] if c in snapshot]
        if not vals:
            continue
        best = max(vals, key=lambda x: x["chg"])
        ind_rank.append({
            "industry": g["name"],
            "avg_pct": round(sum(x["chg"] for x in vals) / len(vals), 2),
            "leader": best["name"],
            "leader_pct": best["chg"],
        })
    ind_rank.sort(key=lambda x: x["avg_pct"], reverse=True)

    summary_payload = {
        "updated_at": now_str,
        "indices": [
            {"code": tx[2:], "name": quotes[tx]["name"], "price": quotes[tx]["price"], "pct": quotes[tx]["chg"], "amt_yi": quotes[tx]["amount_yi"]}
            for tx in ["sh000001", "sh000300", "sz399006", "sh000688"] if tx in quotes
        ],
        "breadth": {
            "up": sum(1 for x in snapshot.values() if x["chg"] > 0),
            "down": sum(1 for x in snapshot.values() if x["chg"] < 0),
            "total": len(snapshot),
        },
        "top_industries": ind_rank[:5],
        "bottom_industries": ind_rank[-3:],
    }
    (out_dir / "market_summary.json").write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[{now_str}] Generated recent.json ({len(etf_txs)} ETFs), stocks.json ({len(snapshot)} stocks), market_summary.json")


if __name__ == "__main__":
    main()
