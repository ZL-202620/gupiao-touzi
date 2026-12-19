"""Small public intraday sample, with explicit source and collection time."""
import json
from datetime import datetime
from pathlib import Path
from update import get,number,curated,BJ,news
ROOT=Path(__file__).resolve().parent
def main():
    base,mod=curated()
    quotes={}
    for sort in ("changepercent","amount"):
        url="https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData?"+f"page=1&num=80&sort={sort}&asc=0&node=hs_a&symbol=&_s_r_a=page"
        try:
            raw=get(url,"gb18030")
            for r in json.loads(raw[raw.index("["):raw.rindex("]")+1]):
                code=str(r.get("code","")).zfill(6)
                name=str(r.get("name",""))
                price=number(r.get("trade")); change=number(r.get("changepercent")); amount=number(r.get("amount"))
                if len(code)!=6 or not code.isdigit() or "ST" in name.upper() or price is None or change is None or price<=0: continue
                quotes[code]=dict(code=code,name=name,price=price,change=change,amount=amount,
                    themes=base.get(code,{}).get("themes",[]))
        except Exception: pass
    if not quotes: raise RuntimeError("No quotes; retain previous snapshot")
    rows=sorted(quotes.values(),key=lambda x:x["change"],reverse=True)
    buckets={}
    for r in rows:
        for t in r["themes"]: buckets.setdefault(t,[]).append(r["change"])
    heat=[dict(name=t,count=len(v),change=round(sum(v)/len(v),2)) for t,v in buckets.items() if len(v)>=2]
    heat.sort(key=lambda x:x["change"],reverse=True)
    try: headlines=news(mod)
    except Exception: headlines=[]
    out=dict(news=headlines,fetchedAt=datetime.now(BJ).strftime("%Y-%m-%d %H:%M"),source="新浪行情涨幅与成交额前80名抽样",
             quotes=rows,heat=heat[:10])
    p=ROOT/"intraday.json"; tmp=ROOT/"intraday.tmp"
    tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8"); tmp.replace(p)
    print("Intraday sample",len(rows),out["fetchedAt"])
if __name__=="__main__": main()
