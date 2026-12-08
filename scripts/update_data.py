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

WSCN_CHANNELS = [
    ("global-channel", "全球", 35),
    ("us-stock-channel", "美股", 25),
    ("a-stock-channel", "A股", 35),
    ("tech-channel", "科技", 20),
]

IMPACT_BOOST_WORDS = [
    "涨停", "大涨", "大跌", "暴涨", "暴跌", "飙升", "异动", "拉升",
    "业绩", "预增", "净利润", "营收", "财报", "订单", "中标", "批量出货",
    "扩产", "产能", "量产", "交付", "突破", "获批", "受理", "临床",
    "并购", "重组", "回购", "增持", "减持", "定增", "分红",
    "降准", "降息", "补贴", "关税", "制裁", "出口管制", "目标价", "评级", "涨价",
]

SECTOR_RULES = [
    {
        "cat": "tech",
        "sectorLabel": "科技",
        "tag": "科技/机器人 · 全球映射",
        "keywords": ["马斯克", "Optimus", "人形机器人", "机器人", "具身智能", "灵巧手", "英伟达", "OpenAI", "Anthropic", "AI", "人工智能", "算力", "芯片", "半导体", "存储芯片", "光通信", "光模块", "CPO", "1.6T", "3.2T", "PCB", "交换机", "GPU", "大模型", "华为", "昇腾", "量子", "苹果", "台积电", "博通", "消费电子", "晶圆", "光刻机"],
        "sub_themes": [
            {
                "keywords": ["机器人", "人形机器人", "马斯克", "Optimus", "具身智能", "灵巧手"],
                "tag": "科技/机器人 · 马斯克映射",
                "etfs": [
                    {"code": "562500", "name": "机器人ETF"},
                    {"code": "159819", "name": "人工智能ETF"},
                    {"code": "515250", "name": "智能汽车ETF"},
                ],
                "stocks": [
                    {"code": "002050", "name": "三花智控"},
                    {"code": "601689", "name": "拓普集团"},
                    {"code": "688017", "name": "绿的谐波"},
                ],
                "warning": "机器人板块受海外催化弹性极大、日内波动剧烈，切忌大涨当日盲目追高，关注回踩 5 日/10 日均线机会。",
            },
            {
                "keywords": ["英伟达", "光通信", "光模块", "CPO", "1.6T", "3.2T", "PCB", "交换机", "存储芯片"],
                "tag": "科技/硬件 · 海外AI映射",
                "etfs": [
                    {"code": "515880", "name": "通信ETF"},
                    {"code": "512480", "name": "半导体ETF"},
                    {"code": "159819", "name": "人工智能ETF"},
                ],
                "stocks": [
                    {"code": "300308", "name": "中际旭创"},
                    {"code": "002463", "name": "沪电股份"},
                    {"code": "300502", "name": "新易盛"},
                ],
                "warning": "海外算力硬件链与美股高度联动，需防范美股夜盘波动带来的次日高开低走，结合量比与均线分批应对。",
            },
        ],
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
        "cat": "newenergy",
        "sectorLabel": "新能源",
        "tag": "新能源/智驾 · 锂电光伏",
        "keywords": ["新能源", "新能源汽车", "电动车", "特斯拉", "比亚迪", "宁德时代", "固态电池", "锂电", "锂电池", "动力电池", "光伏", "硅料", "组件", "储能", "风电", "自动驾驶", "智能驾驶", "智驾", "充电桩", "乘用车", "插混", "岚图", "蔚来", "理想", "小鹏", "问界"],
        "etfs": [
            {"code": "515030", "name": "新能源车ETF"},
            {"code": "561910", "name": "电池ETF"},
            {"code": "515790", "name": "光伏ETF"},
        ],
        "stocks": [
            {"code": "300750", "name": "宁德时代"},
            {"code": "002594", "name": "比亚迪"},
            {"code": "300274", "name": "阳光电源"},
        ],
        "warning": "新能源与智驾链条分化明显，优先看排产改善、固态电池与头部储能出海方向，规避产能过剩弱势股。",
    },
    {
        "cat": "medical",
        "sectorLabel": "医疗",
        "tag": "医疗医药 · 创新药/器械",
        "keywords": ["医药", "医疗", "创新药", "药监局", "国家药监局", "制药", "药品", "医保", "集采", "生物医药", "生物制药", "CXO", "医疗器械", "疫苗", "ADC", "GLP-1", "减肥药", "临床", "FDA", "医院", "中药", "注射液", "新药", "药企", "PhRMA"],
        "etfs": [
            {"code": "512170", "name": "医疗ETF"},
            {"code": "159992", "name": "创新药ETF"},
            {"code": "512010", "name": "医药ETF"},
        ],
        "stocks": [
            {"code": "600276", "name": "恒瑞医药"},
            {"code": "300760", "name": "迈瑞医疗"},
            {"code": "603259", "name": "药明康德"},
        ],
        "warning": "医药板块受政策审批、集采与海外临床数据影响大，脉冲行情后常有回踩，宜逢低分批关注龙头。",
    },
    {
        "cat": "consumer",
        "sectorLabel": "消费",
        "tag": "消费内需 · 品牌/零售",
        "keywords": ["消费", "白酒", "食品", "饮料", "家电", "以旧换新", "内需", "餐饮", "旅游", "免税", "零售", "社零", "电商", "外卖", "茅台", "五粮液", "促消费", "补贴", "酒企", "商超", "酒店", "文旅", "国补", "消费品"],
        "etfs": [
            {"code": "159928", "name": "消费ETF"},
            {"code": "512690", "name": "酒ETF"},
            {"code": "159996", "name": "家电ETF"},
        ],
        "stocks": [
            {"code": "600519", "name": "贵州茅台"},
            {"code": "000333", "name": "美的集团"},
            {"code": "000858", "name": "五粮液"},
        ],
        "warning": "消费板块易受政策补贴与节日数据脉冲驱动，注意核对近 20 日分位，切忌高开冲高时追买。",
    },
    {
        "cat": "finance",
        "sectorLabel": "金融",
        "tag": "金融政策 · 券商/银行/宏观",
        "keywords": ["央行", "降准", "降息", "财政", "证监会", "证券业协会", "券商", "证券", "银行", "保险", "并购重组", "国债", "社融", "LPR", "通胀", "CPI", "汇率", "人民币", "化债", "美联储", "非农", "欧央行", "日本央行", "政治局", "国务院", "发改委", "IPO", "两融", "融资余额", "金融", "利率", "资本市场", "公募", "基金"],
        "etfs": [
            {"code": "512880", "name": "证券ETF"},
            {"code": "512800", "name": "银行ETF"},
            {"code": "510310", "name": "沪深300ETF"},
        ],
        "stocks": [
            {"code": "600030", "name": "中信证券"},
            {"code": "300059", "name": "东方财富"},
            {"code": "601318", "name": "中国平安"},
        ],
        "warning": "金融与政策线节奏快、拉升集中，券商弹性高但持续性看成交额，银行保险宜作为稳健底仓。",
    },
    {
        "cat": "defense",
        "sectorLabel": "军工",
        "tag": "军工/低空/商业航天",
        "keywords": ["军工", "国防", "航母", "战斗机", "导弹", "无人机", "低空经济", "低空", "eVTOL", "商业航天", "航天", "火箭", "卫星", "星链", "SpaceX", "波音", "空客", "航空发动", "军贸", "地缘", "冲突", "停火"],
        "etfs": [
            {"code": "512660", "name": "军工ETF"},
            {"code": "512670", "name": "国防ETF"},
            {"code": "512810", "name": "军工龙头ETF"},
        ],
        "stocks": [
            {"code": "600760", "name": "中航沈飞"},
            {"code": "600893", "name": "航发动力"},
            {"code": "600118", "name": "中国卫星"},
        ],
        "warning": "军工与商业航天主题波动快、事件驱动特征强，忌在情绪高潮追板，关注有实质订单兑现的龙头。",
    },
    {
        "cat": "dividend",
        "sectorLabel": "红利",
        "tag": "央企红利 · 公用事业",
        "keywords": ["红利", "高股息", "分红", "央企", "国企改革", "国资委", "市值管理", "电力", "水电", "核电", "火电", "电网", "特高压", "运营商", "中国移动", "中国电信", "中国联通", "铁路", "高速公路", "公用事业"],
        "etfs": [
            {"code": "561580", "name": "央企红利ETF"},
            {"code": "510880", "name": "红利ETF"},
            {"code": "159611", "name": "电力ETF"},
        ],
        "stocks": [
            {"code": "600900", "name": "长江电力"},
            {"code": "600941", "name": "中国移动"},
            {"code": "601088", "name": "中国神华"},
        ],
        "warning": "央企红利与公用事业适合作为震荡市压舱石，宜在成长股亢奋、红利回调时逆向分批配置。",
    },
    {
        "cat": "hstech",
        "sectorLabel": "港股科技",
        "tag": "AI应用/传媒 · 恒生科技",
        "keywords": ["港股", "恒生科技", "恒指", "腾讯", "阿里", "阿里巴巴", "百度", "字节", "豆包", "快手", "京东", "美团", "小米", "滴滴", "斗鱼", "网易", "游戏版号", "游戏", "影视", "传媒", "短剧", "SaaS", "AI应用", "互联网", "中概股"],
        "etfs": [
            {"code": "513180", "name": "恒生科技ETF"},
            {"code": "512980", "name": "传媒ETF"},
            {"code": "159869", "name": "游戏ETF"},
        ],
        "stocks": [
            {"code": "300418", "name": "昆仑万维"},
            {"code": "002555", "name": "三七互娱"},
            {"code": "688111", "name": "金山办公"},
        ],
        "warning": "港股科技与 AI 应用受外资流动性与大厂财报影响显著，注意防范汇率与美债收益率波动。",
    },
    {
        "cat": "property",
        "sectorLabel": "地产基建",
        "tag": "地产/基建 · 稳增长链",
        "keywords": ["房地产", "地产", "楼市", "房价", "限购", "房贷", "城中村", "保障房", "土地出让", "土拍", "专项债", "基建", "水泥", "建材", "家居", "装修", "万科", "保利", "住建部", "二手房", "新房销售"],
        "etfs": [
            {"code": "512200", "name": "房地产ETF"},
            {"code": "516950", "name": "基建ETF"},
            {"code": "159745", "name": "建材ETF"},
        ],
        "stocks": [
            {"code": "600048", "name": "保利发展"},
            {"code": "000002", "name": "万科A"},
            {"code": "600585", "name": "海螺水泥"},
        ],
        "warning": "地产基建以政策博弈为主，脉冲持续性取决于销售与化债数据兑现，建议快进快出、控制仓位。",
    },
    {
        "cat": "cycle",
        "sectorLabel": "化工航运",
        "tag": "化工/航运 · 涨价出海",
        "keywords": ["化工", "涨价函", "涨价", "制冷剂", "磷化工", "化纤", "聚氨酯", "MDI", "TDI", "农药", "化肥", "航运", "集运", "SCFI", "欧线", "运费", "港口", "造船", "船舶", "出口", "出海", "工程机械", "挖掘机", "关税"],
        "etfs": [
            {"code": "159870", "name": "化工ETF"},
            {"code": "516020", "name": "化工龙头ETF"},
            {"code": "560280", "name": "工程机械ETF"},
        ],
        "stocks": [
            {"code": "600309", "name": "万华化学"},
            {"code": "601919", "name": "中远海控"},
            {"code": "600031", "name": "三一重工"},
        ],
        "warning": "顺周期涨价与航运出海需紧盯现货报价与运价高频拐点，避免在景气高点接盘。",
    },
    {
        "cat": "resource",
        "sectorLabel": "资源避险",
        "tag": "黄金/有色 · 资源避险",
        "keywords": ["黄金", "金价", "白银", "贵金属", "避险", "美债", "美元", "原油", "油价", "OPEC", "煤炭", "焦煤", "有色", "铜", "铜价", "铝", "稀土", "锂矿", "碳酸锂", "大宗商品", "外资", "北向", "美股", "日经", "Kospi", "摩根大通", "高盛"],
        "etfs": [
            {"code": "518880", "name": "黄金ETF"},
            {"code": "512400", "name": "有色金属ETF"},
            {"code": "515220", "name": "煤炭ETF"},
        ],
        "stocks": [
            {"code": "600547", "name": "山东黄金"},
            {"code": "601899", "name": "紫金矿业"},
            {"code": "603993", "name": "洛阳钼业"},
        ],
        "warning": "资源与贵金属受国际商品价格与美元周期影响大，适合作为组合对冲底仓，分批低吸不追单日大阳。",
    },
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


def classify_item(text: str):
    lower = text.lower()
    best_cat, best_label, best_score = "general", "", 0
    for rule in SECTOR_RULES:
        score = sum(1 for kw in rule["keywords"] if kw.lower() in lower)
        if score > best_score:
            best_score = score
            best_cat = rule["cat"]
            best_label = rule["sectorLabel"]
    impact = sum(1 for kw in IMPACT_BOOST_WORDS if kw.lower() in lower)
    return best_cat, best_label, best_score, impact


def fetch_live_news(limit: int = 80):
    merged = []
    seen = set()
    for ch, label, ch_limit in WSCN_CHANNELS:
        try:
            data = http_json(f"https://api-one-wscn.awtmt.com/apiv1/content/lives?channel={ch}&limit={ch_limit}")
            items = data.get("data", {}).get("items", [])
            for it in items:
                ts = it.get("display_time") or 0
                t_str = datetime.fromtimestamp(ts, BJ_TZ).strftime("%m-%d %H:%M") if ts else ""
                title = (it.get("title") or "").strip().replace("\n", " ")
                content = (it.get("content_text") or "").strip().replace("\n", " ")
                text = f"【{title}】{content}" if title and title not in content else (content or title)
                if not text:
                    continue
                dedup_key = text[:42]
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                cat, sec_label, sec_score, impact = classify_item(text)
                merged.append({
                    "ts": ts,
                    "time": t_str,
                    "channel": label,
                    "cat": cat,
                    "sector": sec_label,
                    "score": sec_score * 2 + impact,
                    "text": text[:180],
                })
        except Exception:
            pass

    if merged:
        impactful = [x for x in merged if x["score"] > 0]
        pool = impactful if len(impactful) >= 16 else merged
        pool.sort(key=lambda x: x["ts"], reverse=True)
        return pool[:limit]

    try:
        data = http_json(f"https://zhibo.sina.com.cn/api/zhibo/feed?page=1&page_size={limit}&zhibo_id=152&tag_id=0&dire=f&dpc=1")
        items = data.get("result", {}).get("data", {}).get("feed", {}).get("list", [])
        news = []
        for it in items:
            ct = str(it.get("create_time") or "")
            t_str = ct[5:16] if len(ct) >= 16 else ct
            text = (it.get("rich_text") or "").strip().replace("\n", " ")
            if text:
                cat, sec_label, sec_score, impact = classify_item(text)
                news.append({"ts": 0, "time": t_str, "channel": "全球", "cat": cat, "sector": sec_label, "score": sec_score * 2 + impact, "text": text[:180]})
        return news
    except Exception:
        return []


def build_news_signals(all_news: list, date_str: str):
    signals = []
    used_indices = set()
    for rule in SECTOR_RULES:
        best_idx = -1
        best_score = 0
        for idx, item in enumerate(all_news):
            if idx in used_indices:
                continue
            txt = item.get("text", "")
            lower = txt.lower()
            kw_hits = sum(1 for kw in rule["keywords"] if kw.lower() in lower)
            if kw_hits <= 0:
                continue
            impact_hits = sum(1 for kw in IMPACT_BOOST_WORDS if kw.lower() in lower)
            score = kw_hits * 3 + impact_hits
            if score > best_score:
                best_score = score
                best_idx = idx

        tag = rule["tag"]
        etfs = rule["etfs"]
        stocks = rule["stocks"]
        warning = rule["warning"]
        has_news = best_idx >= 0

        if has_news:
            used_indices.add(best_idx)
            chosen = all_news[best_idx]
            raw = chosen.get("text", "")
            ch_lbl = chosen.get("channel") or "快讯"
            title = raw[:36] + ("..." if len(raw) > 36 else "")
            logic = f"[{ch_lbl} · {chosen.get('time', date_str[5:])}] {raw}"
            for sub in rule.get("sub_themes", []):
                if any(kw.lower() in raw.lower() for kw in sub["keywords"]):
                    tag = sub["tag"]
                    etfs = sub["etfs"]
                    stocks = sub["stocks"]
                    warning = sub["warning"]
                    break
        else:
            title = f"{date_str} {rule['sectorLabel']}板块暂无高强度新催化"
            logic = f"本轮抓取的国内外快讯中暂未出现{rule['sectorLabel']}板块重大异动消息，可点「立即拉取最新快讯」随时刷新。"

        signals.append({
            "cat": rule["cat"],
            "tag": tag,
            "hasNews": has_news,
            "title": title,
            "logic": logic,
            "etfs": etfs,
            "stocks": stocks,
            "warning": warning,
        })

    # Place sectors with real matched news first
    signals.sort(key=lambda s: (0 if s["hasNews"] else 1))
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
    all_news = fetch_live_news(80)
    bj_dt = datetime.now(BJ_TZ)
    bj_now = bj_dt.strftime("%Y-%m-%d %H:%M")
    bj_date = bj_dt.strftime("%Y-%m-%d")
    live_news = [
        {"time": x["time"], "channel": x["channel"], "cat": x["cat"], "sector": x["sector"], "text": x["text"]}
        for x in all_news[:24]
    ]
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
    matched_cnt = sum(1 for s in news_signals if s.get("hasNews"))
    print(f"Updated {out_path}: {len(stocks)} stocks, {len(market['indices'])} indices, {len(live_news)} news, {len(news_signals)} sectors ({matched_cnt} matched today) at {bj_now}")


if __name__ == "__main__":
    main()
