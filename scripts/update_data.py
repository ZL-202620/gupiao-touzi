import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

DEFAULT_STOCKS = [
    ("sz159928", "消费ETF", ["食品饮料", "白酒", "扩内需"]),
    ("sh512480", "半导体ETF", ["国产芯片", "AI算力", "自主可控"]),
    ("sh518880", "黄金ETF", ["贵金属", "避险资产", "降息预期"]),
    ("sh510310", "沪深300ETF易方达", ["核心宽基", "稳市机制", "大盘蓝筹"]),
    ("sh600519", "贵州茅台", ["白酒", "食品饮料", "大消费"]),
]

INDICES = [
    ("sh000001", "上证指数"),
    ("sz399001", "深证成指"),
    ("sz399006", "创业板指"),
]

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
BJ_TZ = timezone(timedelta(hours=8))

SIGNAL_RULES = [
    {
        "cat": "macro",
        "tag": "宏观政策 · 自动归类",
        "keywords": ["央行", "降准", "降息", "财政", "政策", "消费", "内需", "地产", "政治局", "发改委", "证监会", "国务院", "GDP", "PMI", "社融", "LPR", "通胀", "CPI", "关税", "贸易", "汇率", "人民币", "化债", "国债", "以旧换新"],
        "etfs": [
            {"code": "159928", "name": "消费ETF"},
            {"code": "510310", "name": "沪深300ETF"},
            {"code": "510880", "name": "红利ETF"},
        ],
        "stocks": [
            {"code": "600519", "name": "贵州茅台"},
            {"code": "000333", "name": "美的集团"},
            {"code": "601318", "name": "中国平安"},
        ],
        "warning": "政策与宏观催化易出现高开冲高，建议先核对对应 ETF 近 20 日分位，切忌情绪脉冲时追高。",
    },
    {
        "cat": "tech",
        "tag": "科技产业 · 自动归类",
        "keywords": ["AI", "人工智能", "算力", "芯片", "半导体", "GPU", "大模型", "机器人", "光模块", "CPO", "PCB", "华为", "昇腾", "英伟达", "OpenAI", "科技", "低空", "自动驾驶", "新能源", "锂电", "光伏", "储能", "消费电子", "苹果", "量子"],
        "etfs": [
            {"code": "512480", "name": "半导体ETF"},
            {"code": "159819", "name": "人工智能ETF"},
            {"code": "588200", "name": "科创芯片ETF"},
        ],
        "stocks": [
            {"code": "688981", "name": "中芯国际"},
            {"code": "300308", "name": "中际旭创"},
            {"code": "688041", "name": "海光信息"},
        ],
        "warning": "科技成长弹性高、日内振幅大，重点观察 5 日/20 日均线承接与量比变化，避免高位接飞刀。",
    },
    {
        "cat": "hedge",
        "tag": "避险/资金 · 自动归类",
        "keywords": ["黄金", "金价", "贵金属", "避险", "美联储", "非农", "美债", "美元", "原油", "油价", "地缘", "军工", "红利", "高股息", "银行", "煤炭", "电力", "有色", "铜", "稀土", "外资", "北向", "美股", "日经", "港股"],
        "etfs": [
            {"code": "518880", "name": "黄金ETF"},
            {"code": "510880", "name": "红利ETF"},
            {"code": "512660", "name": "军工ETF"},
        ],
        "stocks": [
            {"code": "600547", "name": "山东黄金"},
            {"code": "601899", "name": "紫金矿业"},
            {"code": "600900", "name": "长江电力"},
        ],
        "warning": "避险与红利方向适合作为底仓对冲波动，宜分批低吸或定投，不宜追涨单日大阳线。",
    },
]


def http_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_market():
    out = []
    for code, name in INDICES:
        try:
            data = http_json(f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={code},day,,,3,qfq")
            kl = data["data"][code].get("day") or data["data"][code].get("qfqday") or []
            if len(kl) >= 2:
                cur = float(kl[-1][2])
                prev = float(kl[-2][2])
                out.append({"code": code, "name": name, "price": round(cur, 2), "chg": round((cur - prev) / prev * 100, 2)})
        except Exception:
            pass
    avg_chg = sum(x["chg"] for x in out) / len(out) if out else 0.0
    if avg_chg >= 0.8:
        mood, tone = "多头活跃 · 顺势关注低位", "emerald"
    elif avg_chg <= -0.8:
        mood, tone = "弱势回调 · 管住手防接刀", "amber"
    else:
        mood, tone = "震荡分化 · 精选回踩买点", "sky"
    return {"indices": out, "mood": mood, "moodTone": tone}


def fetch_live_news(limit: int = 15):
    # Primary: WallstreetCN A-share live channel
    try:
        data = http_json(f"https://api-one-wscn.awtmt.com/apiv1/content/lives?channel=a-stock-channel&limit={limit}")
        items = data.get("data", {}).get("items", [])
        news = []
        for it in items:
            ts = it.get("display_time")
            t_str = datetime.fromtimestamp(ts, BJ_TZ).strftime("%m-%d %H:%M") if ts else ""
            title = (it.get("title") or "").strip().replace("\n", " ")
            content = (it.get("content_text") or "").strip().replace("\n", " ")
            text = f"【{title}】{content}" if title and title not in content else (content or title)
            if text:
                news.append({"time": t_str, "text": text[:180]})
        if news:
            return news
    except Exception:
        pass

    # Fallback: Sina Finance 7x24 live feed
    try:
        data = http_json(f"https://zhibo.sina.com.cn/api/zhibo/feed?page=1&page_size={limit}&zhibo_id=152&tag_id=0&dire=f&dpc=1")
        items = data.get("result", {}).get("data", {}).get("feed", {}).get("list", [])
        news = []
        for it in items:
            ct = str(it.get("create_time") or "")
            t_str = ct[5:16] if len(ct) >= 16 else ct
            text = (it.get("rich_text") or "").strip().replace("\n", " ")
            if text:
                news.append({"time": t_str, "text": text[:180]})
        return news
    except Exception:
        return []


def build_news_signals(live_news: list, date_str: str):
    signals = []
    used_indices = set()
    for rule in SIGNAL_RULES:
        best_idx = -1
        best_score = 0
        for idx, item in enumerate(live_news):
            if idx in used_indices:
                continue
            txt = item.get("text", "")
            score = sum(1 for kw in rule["keywords"] if kw.lower() in txt.lower())
            if score > best_score:
                best_score = score
                best_idx = idx
        if best_idx == -1:
            for idx in range(len(live_news)):
                if idx not in used_indices:
                    best_idx = idx
                    break
        if best_idx >= 0:
            used_indices.add(best_idx)
            chosen = live_news[best_idx]
            raw = chosen.get("text", "")
            title = raw[:36] + ("..." if len(raw) > 36 else "")
            logic = f"[{chosen.get('time', date_str[5:])}] {raw}"
        else:
            title = f"{date_str} 暂无显著新增催化，保持常规观察"
            logic = "当前时段未捕捉到高强度新催化，建议结合盘中实时快讯按钮随时刷新。"

        signals.append({
            "cat": rule["cat"],
            "tag": rule["tag"],
            "title": title,
            "logic": logic,
            "etfs": rule["etfs"],
            "stocks": rule["stocks"],
            "warning": rule["warning"],
        })
    return signals


def fetch_kline(code: str, name: str, sectors: list):
    data = http_json(f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={code},day,,,25,qfq")
    node = data["data"][code]
    klines = (node.get("qfqday") or node.get("day") or [])[-20:]
    dates = [k[0][5:] for k in klines]
    closes = [round(float(k[2]), 3) for k in klines]
    highs = [float(k[3]) for k in klines]
    lows = [float(k[4]) for k in klines]
    vols = [float(k[5]) if len(k) > 5 else 0.0 for k in klines]

    latest = closes[-1]
    prev = closes[-2] if len(closes) >= 2 else latest
    day_chg = round((latest - prev) / prev * 100, 2) if prev else 0.0
    hi20 = round(max(highs), 3)
    lo20 = round(min(lows), 3)
    ma5 = round(sum(closes[-5:]) / min(5, len(closes)), 3)
    ma20 = round(sum(closes) / len(closes), 3)
    pos = round((latest - lo20) / (hi20 - lo20) * 100, 1) if hi20 > lo20 else 50.0
    bias20 = round((latest - ma20) / ma20 * 100, 2) if ma20 else 0.0

    prev_vols = vols[-6:-1] if len(vols) >= 6 else vols[:-1]
    avg_vol5 = sum(prev_vols) / len(prev_vols) if prev_vols else 0.0
    vol_ratio = round(vols[-1] / avg_vol5, 2) if avg_vol5 > 0 else 1.0
    if vol_ratio >= 1.5 and day_chg >= 2:
        vol_signal = f"放量拉升(量比{vol_ratio})·勿追高"
    elif vol_ratio >= 1.5 and day_chg < 0.5:
        vol_signal = f"放量滞涨/出货(量比{vol_ratio})·警惕"
    elif vol_ratio <= 0.8 and abs(bias20) <= 2.5:
        vol_signal = f"缩量贴近均线(量比{vol_ratio})·洗盘观察"
    else:
        vol_signal = f"量比 {vol_ratio} · 温和震荡"

    if pos >= 80:
        stance, tone, score = "防追高 · 观望", "amber", 60
        risk = f"当前处于近 20 日 {pos}% 高位（偏离 20 日均线 {bias20:+.2f}%），切忌情绪最热时追高，耐心等回踩均线。"
    elif pos <= 45:
        stance, tone, score = "低位区间 · 分批", "emerald", 74
        risk = f"当前处于近 20 日 {pos}% 中低位，追高泡沫较小，注意分批建仓并预留现金防极端回调。"
    else:
        stance, tone, score = "等企稳 · 观望", "sky", 64
        risk = f"当前处于近 20 日 {pos}% 中位区间，建议观察 20 日均线（{ma20}）附近承接力度再决定。"

    return {
        "code": code[2:],
        "name": name,
        "score": score,
        "stance": stance,
        "stanceTone": tone,
        "latest": latest,
        "dayChg": day_chg,
        "hi20": hi20,
        "lo20": lo20,
        "ma5": ma5,
        "ma20": ma20,
        "pos": pos,
        "bias20": bias20,
        "volSignal": vol_signal,
        "sectors": sectors,
        "sniper": {
            "ideal": f"{min(ma5, ma20):.3f} - {max(ma5, ma20):.3f} 元",
            "idealNote": "回踩 5日/20日均线附近企稳时先建 20% 观察仓",
            "second": f"{lo20:.3f} - {round((lo20 + ma20) / 2, 3):.3f} 元",
            "secondNote": "若回调至近 20 日下半区，可分批补齐",
            "stop": f"跌破 {round(lo20 * 0.985, 3):.3f} 元",
            "stopNote": "有效跌破近 20 日低点下方则严格防守",
            "target": f"{hi20:.3f} - {round(hi20 * 1.05, 3):.3f} 元",
            "targetNote": "接近或突破近 20 日前高时逢高分批兑现",
        },
        "catalyst": f"已自动同步截至 {klines[-1][0]} 的最新 20 个交易日行情，结合「新闻传导」与「AI 问股」可随时拆解当日催化。",
        "risk": risk,
        "dates": dates,
        "closes": closes,
    }


def main():
    market = fetch_market()
    all_news = fetch_live_news(15)
    bj_dt = datetime.now(BJ_TZ)
    bj_now = bj_dt.strftime("%Y-%m-%d %H:%M")
    bj_date = bj_dt.strftime("%Y-%m-%d")
    live_news = all_news[:10]
    news_signals = build_news_signals(all_news, bj_date)
    stocks = [fetch_kline(c, n, s) for c, n, s in DEFAULT_STOCKS]
    out = {
        "updatedAt": bj_now,
        "date": bj_date,
        "market": market,
        "liveNews": live_news,
        "newsSignals": news_signals,
        "stocks": stocks,
    }
    out_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"Updated {out_path}: {len(stocks)} stocks, {len(market['indices'])} indices, {len(live_news)} news, {len(news_signals)} signals at {bj_now}")


if __name__ == "__main__":
    main()
