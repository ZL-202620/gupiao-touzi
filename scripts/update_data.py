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

def fetch_live_news(limit: int = 8):
    try:
        data = http_json(f"https://api-one-wscn.awtmt.com/apiv1/content/lives?channel=a-stock-channel&limit={limit}")
        items = data.get("data", {}).get("items", [])
        news = []
        for it in items:
            ts = it.get("display_time")
            t_str = datetime.fromtimestamp(ts, BJ_TZ).strftime("%m-%d %H:%M") if ts else ""
            text = (it.get("title") or it.get("content_text") or "").strip().replace("\n", " ")
            if text:
                news.append({"time": t_str, "text": text[:160]})
        return news
    except Exception:
        return []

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
    live_news = fetch_live_news(8)
    stocks = [fetch_kline(c, n, s) for c, n, s in DEFAULT_STOCKS]
    bj_now = datetime.now(BJ_TZ).strftime("%Y-%m-%d %H:%M")
    out = {"updatedAt": bj_now, "market": market, "liveNews": live_news, "stocks": stocks}
    out_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"Updated {out_path}: {len(stocks)} stocks, {len(market['indices'])} indices, {len(live_news)} news at {bj_now}")

if __name__ == "__main__":
    main()
