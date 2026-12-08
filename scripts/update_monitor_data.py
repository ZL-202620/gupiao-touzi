#!/usr/bin/env python3
"""
GitHub Actions 全市场满血版盘后更新脚本（方案 A · 全网 5,600+ 只 A 股 + 1,800+ 只场内 ETF）
纯 Python 标准库，零外部依赖、零封 IP：
  1. 通达信官网全市场盘后包（tdx.com.cn/products/data/data/g4day/{ymd}.zip）→ 一次拿到沪深北全部 5,600+ A 股与 1,800+ ETF
  2. 腾讯实时行情（qt.gtimg.cn）→ 批量补齐实时价、涨跌幅、换手率、PE/PB、流通市值（不封 IP）
  3. 腾讯前复权日 K（web.ifzq.gtimg.cn）→ 拉取核心指数、20 大板块 200+ 头部 ETF 与活跃股 60 日 K 线
输出：
  - data/recent.json          全维度 20 板块 ETF 看板（200+ 头部 ETF K线 + 1,800+ 全网 ETF 索引）
  - data/stocks.json          全市场 5,600+ 只 A 股（含沪深京、自动行业分类、现价/涨跌/成交额/换手/PE/PB/市值）
  - data/market_summary.json  供「早日发发发」工作台首页读取的全市场涨跌宽度与行业强弱排行
"""
from __future__ import annotations

import io
import json
import re
import struct
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
CN_TZ = timezone(timedelta(hours=8))

ETF_CATEGORIES = [
    {"id": "broad", "name": "宽基指数"},
    {"id": "tech", "name": "科技AI/芯片"},
    {"id": "newenergy", "name": "新能源/军工"},
    {"id": "dividend", "name": "红利/银行/资源"},
    {"id": "finance", "name": "券商金融"},
    {"id": "consumer", "name": "消费医药"},
    {"id": "cross", "name": "跨境港美亚太"},
    {"id": "commodity", "name": "黄金/债券/商品"},
]

ETF_GROUP_RULES = [
    ("hs300", "沪深300", "broad", "core", "sh000300", ["沪深300", "300ETF"]),
    ("a500", "中证A500", "broad", "core", "sh000300", ["A500", "中证A50"]),
    ("sz50", "上证50/上证180", "broad", "core", "sh000016", ["上证50", "上证180", "上证指数"]),
    ("zz500", "中证500/1000/2000", "broad", "core", "sh000905", ["中证500", "500ETF", "中证1000", "1000ETF", "中证2000"]),
    ("cyb", "创业板", "broad", "satellite", "sz399006", ["创业板"]),
    ("kcb", "科创50/科创100", "broad", "satellite", "sh000688", ["科创50", "科创100", "科创200", "科创综指", "双创"]),
    ("semi", "芯片半导体", "tech", "satellite", "sh000688", ["芯片", "半导体", "集成电路"]),
    ("ai_comm", "AI人工智能/通信", "tech", "satellite", "sz399006", ["人工智能", "AI", "通信", "算力", "云计算", "软件", "大数据", "游戏", "传媒", "信创"]),
    ("robot_elec", "机器人/消费电子", "tech", "satellite", "sz399006", ["机器人", "消费电子", "电子", "科技", "物联网", "智能汽车"]),
    ("new_energy", "新能源/光伏/电池", "newenergy", "satellite", "sz399006", ["新能源", "光伏", "电池", "锂电", "储能", "风电", "电力", "电网", "碳中和"]),
    ("defense", "军工/航天/制造", "newenergy", "satellite", "sh000905", ["军工", "国防", "航天", "高端装备", "机械", "工业母机"]),
    ("soe_div", "红利/央企低波", "dividend", "defense", "sh000001", ["红利", "央企", "国企", "自由现金流", "高股息"]),
    ("bank", "银行/基建地产", "dividend", "defense", "sh000016", ["银行", "基建", "地产", "房地产", "建材", "钢铁"]),
    ("coal_metal", "煤炭/有色/油气", "dividend", "defense", "sh000001", ["煤炭", "有色", "稀土", "矿业", "油气", "能源", "化工"]),
    ("broker", "证券/金融科技", "finance", "satellite", "sh000001", ["证券", "券商", "金融", "保险"]),
    ("consumer", "白酒/消费/家电", "consumer", "satellite", "sh000300", ["酒", "食品", "饮料", "消费", "家电", "旅游", "畜牧", "农业"]),
    ("pharma", "医药/医疗/创新药", "consumer", "satellite", "sh000300", ["医药", "医疗", "创新药", "生物", "中药", "疫苗"]),
    ("hk_tech", "港股/恒生科技", "cross", "core", "sh000300", ["恒生", "港股", "香港", "H股", "中概"]),
    ("us_global", "纳指/标普/日经亚太", "cross", "core", "sh000300", ["纳指", "纳斯达克", "标普", "道琼斯", "日经", "沙特", "德国", "法国", "东南亚", "亚太", "中韩"]),
    ("gold_bond", "黄金/国债/转债", "commodity", "defense", "sh000001", ["黄金", "金ETF", "豆粕", "国债", "政金债", "城投债", "信用债", "可转债", "短融", "货币"]),
]

STOCK_CATEGORIES = [
    {"id": "sh_main", "name": "沪市主板"},
    {"id": "sz_main", "name": "深市主板"},
    {"id": "cyb", "name": "创业板"},
    {"id": "kcb", "name": "科创板"},
    {"id": "bj", "name": "北交所"},
]

# 高辨识度核心行业关键词（用于全市场 5,600+ 只股票无东财依赖时的快速精准归类）
STOCK_IND_RULES = [
    ("AI算力/通信", ["旭创", "新易盛", "天孚", "工业富联", "浪潮", "中科曙光", "寒武纪", "海光", "通信", "光迅", "算力", "数据", "网宿", "润泽", "移动", "联通", "电信", "烽火", "中兴"]),
    ("半导体/芯片", ["芯", "半导体", "微电", "电子", "北方华创", "中微", "韦尔", "兆易", "澜起", "圣邦", "卓胜微", "长电", "通富", "华天", "沪硅", "晶圆", "集成", "微"]),
    ("PCB/消费电子", ["沪电", "胜宏", "东山", "顺络", "立讯", "歌尔", "蓝思", "鹏鼎", "深南", "生益", "景旺", "世运", "崇达", "工业", "光电", "光学", "精密", "科技"]),
    ("人形机器人/自动化", ["谐波", "三花", "拓普", "汇川", "埃斯顿", "鸣志", "机器人", "减速", "伺服", "双环", "中大力德", "步科", "禾川", "智能", "机电", "自动", "数控", "装备"]),
    ("银行/金融", ["银行", "证券", "保险", "平安", "人寿", "太保", "新华", "东方财富", "同花顺", "中信", "华泰", "招商", "国泰", "海通", "广发", "申万", "信托", "期货", "金融"]),
    ("新能源/汽车", ["宁德", "比亚迪", "赛力斯", "阳光电源", "隆基", "通威", "赣锋", "天齐", "亿纬", "国轩", "光伏", "锂", "电池", "能源", "汽车", "车", "风电", "储能", "电气", "电网"]),
    ("医药生物", ["药", "医", "生物", "健康", "疫苗", "基因", "诊断", "器械", "迈瑞", "恒瑞", "片仔癀", "云南白药", "爱尔", "联影", "智飞", "康龙", "凯莱英", "泰格"]),
    ("食品消费/白酒", ["茅台", "五粮液", "泸州", "汾酒", "洋河", "古井", "酒", "食品", "饮料", "伊利", "海天", "牧原", "温氏", "乳业", "美的", "格力", "海尔", "家电", "百货", "免税", "旅游", "酒店", "零售", "餐饮", "服饰"]),
    ("有色/黄金/资源", ["黄金", "紫金", "金", "铜", "铝", "稀土", "钨", "钼", "锌", "铅", "锡", "矿", "有色", "煤炭", "煤", "神华", "陕煤", "石油", "石化", "油", "燃气", "钢铁", "钢"]),
    ("军工/航天", ["航发", "中航", "航天", "航空", "军工", "船舶", "重工", "雷达", "防务", "兵器", "光电", "卫星", "北斗"]),
    ("化工/新材料", ["化工", "化学", "万华", "石化", "新材", "材料", "塑", "纤", "胶", "涂料", "氟", "硅", "磷", "钾", "盐", "肥", "农药"]),
    ("电力/公用/交运", ["电力", "水电", "核电", "火电", "发电", "长江电力", "环保", "水务", "高速", "机场", "航空", "港口", "海运", "航运", "物流", "快递", "铁路", "公交", "地铁"]),
    ("地产/基建/建材", ["地产", "置业", "万科", "保利", "招商蛇口", "建工", "建设", "建筑", "中铁", "中建", "交建", "电建", "能建", "水泥", "玻璃", "建材", "装饰", "园林", "设计"]),
    ("传媒/软件/互联网", ["传媒", "影视", "游戏", "出版", "广告", "广电", "软件", "信息", "网络", "数据", "云", "数字", "金山", "用友", "科大讯飞", "三六零"]),
    ("机械/制造/纺织", ["机械", "制造", "泵", "阀", "轴承", "模具", "仪器", "仪表", "纺织", "服装", "鞋", "轻工", "包装", "造纸", "家具", "家居"]),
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


def num(v, default=0.0) -> float:
    if v in (None, "", "-", "--"):
        return default
    try:
        return float(v)
    except (ValueError, TypeError):
        return default


def fetch_tdx_latest_package() -> tuple[str, list[dict], list[dict]]:
    """下载最近交易日的通达信官网全市场盘后包，一次解析全网 A 股与全网 ETF。"""
    today = datetime.now(CN_TZ).date()
    for delta in range(0, 10):
        d = (today - timedelta(days=delta)).strftime("%Y%m%d")
        url = f"https://www.tdx.com.cn/products/data/data/g4day/{d}.zip"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=25).read()
            if not raw.startswith(b"PK"):
                continue
            zf = zipfile.ZipFile(io.BytesIO(raw))
            stocks, etfs = [], []
            for mkt in ("sh", "sz", "bj"):
                cod_name, md1_name = f"{mkt}{d[2:]}.cod", f"{mkt}{d[2:]}.md1"
                if cod_name not in zf.namelist():
                    continue
                cod = zf.read(cod_name)
                md1 = zf.read(md1_name)
                for off in range(0, len(cod), 150):
                    rec = cod[off : off + 150]
                    code = rec[0:6].rstrip(b"\x00 ").decode("ascii", "ignore")
                    if not re.fullmatch(r"\d{6}", code):
                        continue
                    seq = struct.unpack("<H", rec[32:34])[0]
                    blk = md1[seq * 512 : (seq + 1) * 512]
                    if len(blk) != 512:
                        continue
                    prev_close = struct.unpack("<d", blk[4:12])[0]
                    close = struct.unpack("<d", blk[36:44])[0]
                    amount = struct.unpack("<d", blk[72:80])[0]
                    if close <= 0:
                        continue
                    name = rec[40:72].split(b"\x00")[0].decode("gbk", "ignore").strip()
                    if not name:
                        continue
                    chg = round(((close - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
                    item = {
                        "code": code,
                        "tx": f"{mkt}{code}",
                        "name": name,
                        "price": round(close, 3),
                        "prev": round(prev_close, 3),
                        "chg": chg,
                        "amount": round(amount, 2),
                    }
                    if (mkt == "sh" and code.startswith(("51", "52", "56", "58"))) or (mkt == "sz" and code.startswith("159")):
                        etfs.append(item)
                    elif (
                        (mkt == "sh" and code.startswith(("60", "68")))
                        or (mkt == "sz" and code.startswith(("00", "30")))
                        or (mkt == "bj" and code.startswith(("4", "8", "92")))
                    ):
                        stocks.append(item)
            date_str = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            return date_str, stocks, etfs
        except Exception:
            continue
    raise RuntimeError("无法获取最近 10 天内的通达信盘后包")


def fetch_tencent_chunk(chunk: list[str]) -> dict[str, dict]:
    out = {}
    url = "https://qt.gtimg.cn/q=" + ",".join(chunk)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        raw = urllib.request.urlopen(req, timeout=12).read().decode("gbk", "replace")
        for line in raw.strip().split(";"):
            if "=" not in line or '"' not in line:
                continue
            key = line.split("=")[0].split("_")[-1].strip()
            vals = line.split('"')[1].split("~")
            if len(vals) < 47:
                continue
            price = num(vals[3])
            if price <= 0:
                continue
            out[key] = {
                "name": vals[1],
                "price": price,
                "chg": num(vals[32]),
                "amt_yuan": round(num(vals[37]) * 10000.0, 2),
                "amt_yi": round(num(vals[37]) / 10000.0, 3),
                "turnover": num(vals[38]),
                "pe": num(vals[39]),
                "nmc_wan": round(num(vals[44]) * 10000.0, 2),
                "nmc_yi": round(num(vals[44]), 2),
                "mcap_yi": round(num(vals[45]), 2),
                "pb": num(vals[46]),
            }
    except Exception:
        pass
    return out


def fetch_tencent_quotes_parallel(tx_codes: list[str], chunk_size: int = 60, workers: int = 10) -> dict[str, dict]:
    unique = list(dict.fromkeys(tx_codes))
    chunks = [unique[i : i + chunk_size] for i in range(0, len(unique), chunk_size)]
    out: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(fetch_tencent_chunk, ch) for ch in chunks]
        for fut in as_completed(futs):
            out.update(fut.result())
    return out


def fetch_kline_one(tx: str, count: int = 60) -> tuple[str, list[tuple[str, float, float]]]:
    for host in ("https://web.ifzq.gtimg.cn", "https://proxy.finance.qq.com/ifzqgtimg"):
        url = f"{host}/appstock/app/fqkline/get?param={tx},day,,,{count},qfq"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://gu.qq.com/"})
            raw = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "replace")
            js = json.loads(raw)
            node = (js.get("data") or {}).get(tx) or {}
            items = node.get("qfqday") or node.get("day") or []
            if not items:
                continue
            rows = []
            for it in items:
                if len(it) < 6:
                    continue
                d = str(it[0])[:10]
                close = float(it[2])
                vol = float(it[5])
                mult = 1.0 if tx[2:].startswith(("688", "689")) else 100.0
                amt_yi = round((vol * mult * close) / 1e8, 3) if close > 0 else 0.0
                rows.append((d, round(close, 4), amt_yi))
            return tx, rows
        except Exception:
            continue
    return tx, []


def fetch_klines_batch(tx_codes: list[str], count: int = 60, workers: int = 14) -> dict[str, list[tuple[str, float, float]]]:
    unique = list(dict.fromkeys(tx_codes))
    out: dict[str, list[tuple[str, float, float]]] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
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


def match_etf_group(name: str) -> tuple[str, str, str]:
    up = name.upper()
    for gid, gname, gcat, _, _, kws in ETF_GROUP_RULES:
        if any(kw.upper() in up for kw in kws):
            return gid, gname, gcat
    return "broad_other", "其他行业主题", "broad"


def classify_stock_industry(name: str) -> str:
    for ind, kws in STOCK_IND_RULES:
        if any(kw in name for kw in kws):
            return ind
    return "综合/其他"


def main() -> None:
    t0 = time.time()
    now_str = datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    out_dir = Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 从通达信官网盘后包一次拿全网 5,600+ A 股 + 1,800+ ETF
    pkg_date, raw_stocks, raw_etfs = fetch_tdx_latest_package()
    print(f"TDX package ({pkg_date}): {len(raw_stocks)} A-shares, {len(raw_etfs)} ETFs")

    # 按成交额降序排列
    raw_etfs.sort(key=lambda x: x["amount"], reverse=True)
    raw_stocks.sort(key=lambda x: x["amount"], reverse=True)

    # 2. 用腾讯批量实时行情覆盖更新全部 1,800+ ETF + 全部 5,600+ A 股 + 核心指数（不封 IP，多线程 ~10 秒）
    idx_txs = sorted({r[4] for r in ETF_GROUP_RULES if r[4]} | {"sh000001", "sz399001", "sz399006", "sh000688", "sh000300", "sh000905", "sh000016"})
    all_txs = idx_txs + [x["tx"] for x in raw_etfs] + [x["tx"] for x in raw_stocks]
    print(f"Fetching live Tencent quotes for {len(all_txs)} symbols...")
    live_q = fetch_tencent_quotes_parallel(all_txs, chunk_size=65, workers=12)
    print(f"  Got live quotes for {len(live_q)} symbols in {time.time() - t0:.1f}s")

    # 3. 构建全网 ETF 底库（20 大板块精选 200+ 活跃 ETF 带 60 日 K 线 + 全部 1,800+ ETF 写入 universe）
    group_members: dict[str, list[tuple[str, str, float]]] = {r[0]: [] for r in ETF_GROUP_RULES}
    universe = []
    fallback_nav = {}
    etf_scale_map = {}

    for item in raw_etfs:
        code, tx = item["code"], item["tx"]
        q = live_q.get(tx)
        name = (q["name"] if q and q.get("name") else item["name"]).strip()
        price = q["price"] if q and q["price"] > 0 else item["price"]
        amt = q["amt_yuan"] if q and q["amt_yuan"] > 0 else item["amount"]
        nmc_yi = q["nmc_yi"] if q and q["nmc_yi"] > 0 else round(amt / 1e7, 2)
        gid, gname, gcat = match_etf_group(name)
        universe.append([code, name, gid, gname, gcat])
        fallback_nav[code] = round(price, 4)
        etf_scale_map[code] = (price, nmc_yi)
        if gid in group_members:
            group_members[gid].append((code, name, amt))

    etf_groups = []
    selected_etf_txs = []
    for gid, gname, gcat, bucket, idx_code, _ in ETF_GROUP_RULES:
        mems = sorted(group_members[gid], key=lambda x: x[2], reverse=True)[:10]
        if not mems:
            continue
        etf_pairs = [[c, n] for c, n, _ in mems]
        for c, _, _ in mems:
            selected_etf_txs.append(to_tx_code(c))
        etf_groups.append({
            "id": gid,
            "name": gname,
            "category": gcat,
            "bucket": bucket,
            "index_code": idx_code,
            "index_name": (live_q.get(idx_code, {}).get("name") or gname),
            "etfs": etf_pairs,
        })

    print(f"Fetching 60d K-lines for {len(selected_etf_txs)} core ETFs + {len(idx_txs)} indices...")
    etf_kmap = fetch_klines_batch(selected_etf_txs + idx_txs, count=60, workers=14)
    etf_dates, packed_etf_klines = pack_klines(etf_kmap, use_code_key=False)

    share_dates = etf_dates[-20:] if len(etf_dates) >= 20 else etf_dates
    share_date_idx = {d: i for i, d in enumerate(share_dates)}
    packed_shares = {}
    for g in etf_groups:
        for code, _ in g["etfs"]:
            tx = to_tx_code(code)
            price, scale_yi = etf_scale_map.get(code, (0.0, 0.0))
            if price <= 0:
                continue
            shares_yi = round(scale_yi / price, 2) if scale_yi > 0 else 0.0
            rows = etf_kmap.get(tx, [])
            idxs, shs, scs, fls = [], [], [], []
            for d, close, _ in rows:
                if d in share_date_idx:
                    idxs.append(share_date_idx[d])
                    shs.append(shares_yi)
                    scs.append(round(shares_yi * close, 2))
                    fls.append(0.0)
            if idxs:
                packed_shares[code] = [idxs, shs, scs, fls]

    valuations = {}
    for g in etf_groups:
        iq = live_q.get(g["index_code"], {})
        if iq.get("pe", 0) > 0:
            valuations[g["id"]] = {"pe": round(iq["pe"], 2), "pe_pct": None, "pb": round(iq.get("pb", 0), 2) or None, "pb_pct": None}

    recent_payload = {
        "generated_at": now_str,
        "categories": ETF_CATEGORIES,
        "groups": etf_groups,
        "universe": universe,
        "asset_buckets": {g["id"]: {"bucket": g["bucket"]} for g in etf_groups},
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

    # 4. 构建全市场 5,600+ 只 A 股快照 + 活跃前 200 只 60 日 K 线
    snapshot = {}
    ind_buckets: dict[str, list[str]] = {}
    active_stock_txs = []

    for item in raw_stocks:
        code, tx = item["code"], item["tx"]
        q = live_q.get(tx)
        name = (q["name"] if q and q.get("name") else item["name"]).strip()
        price = q["price"] if q and q["price"] > 0 else item["price"]
        chg = q["chg"] if q else item["chg"]
        amt = q["amt_yuan"] if q and q["amt_yuan"] > 0 else item["amount"]
        turnover = q["turnover"] if q else 0.0
        pe = q["pe"] if q else 0.0
        pb = q["pb"] if q else 0.0
        nmc_wan = q["nmc_wan"] if q else 0.0

        snapshot[code] = {
            "name": name,
            "price": round(price, 2),
            "chg": round(chg, 2),
            "amount": round(amt, 2),
            "turnover": round(turnover, 2),
            "pe": round(pe, 2),
            "pb": round(pb, 2),
            "nmc": round(nmc_wan, 2),
        }
        ind = classify_stock_industry(name)
        ind_buckets.setdefault(ind, []).append(code)
        if len(active_stock_txs) < 200 and not code.startswith(("4", "8", "92")):
            active_stock_txs.append(tx)

    print(f"Fetching 60d K-lines for top {len(active_stock_txs)} active A-shares...")
    stock_kmap = fetch_klines_batch(active_stock_txs, count=60, workers=14)
    stock_dates, packed_stock_klines = pack_klines(stock_kmap, use_code_key=True)

    stock_groups = [
        {"id": f"ind_{i}", "name": ind_name, "stocks": codes}
        for i, (ind_name, codes) in enumerate(
            sorted(ind_buckets.items(), key=lambda kv: sum(snapshot[c]["amount"] for c in kv[1]), reverse=True)
        )
    ]

    stocks_payload = {
        "generated_at": now_str,
        "count": len(snapshot),
        "categories": STOCK_CATEGORIES,
        "groups": stock_groups,
        "kline_dates": stock_dates,
        "klines": packed_stock_klines,
        "snapshot": snapshot,
    }
    (out_dir / "stocks.json").write_text(
        json.dumps(stocks_payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # 5. 全市场温度摘要给「早日发发发」工作台首页
    ind_rank = []
    for g in stock_groups:
        if g["name"] == "综合/其他":
            continue
        vals = [snapshot[c] for c in g["stocks"] if c in snapshot]
        if len(vals) < 5:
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
            {"code": tx[2:], "name": live_q[tx]["name"], "price": live_q[tx]["price"], "pct": live_q[tx]["chg"], "amt_yi": live_q[tx]["amt_yi"]}
            for tx in ["sh000001", "sz399001", "sz399006", "sh000688"] if tx in live_q
        ],
        "breadth": {
            "up": sum(1 for x in snapshot.values() if x["chg"] > 0),
            "down": sum(1 for x in snapshot.values() if x["chg"] < 0),
            "total": len(snapshot),
        },
        "top_industries": ind_rank[:6],
        "bottom_industries": ind_rank[-3:],
    }
    (out_dir / "market_summary.json").write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[{now_str}] ALL DONE in {time.time() - t0:.1f}s: {len(universe)} ETFs ({len(selected_etf_txs)} core), {len(snapshot)} A-shares!")


if __name__ == "__main__":
    main()
