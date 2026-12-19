"""Daily A-share quote index. Partial collection is explicitly labeled."""
import json,time
from pathlib import Path
from datetime import datetime
from update import get,number,BJ
ROOT=Path(__file__).resolve().parent
def main():
    quotes={}; seen_pages=set(); errors=0
    for page in range(1,101):
        url="https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData?"+f"page={page}&num=80&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=page"
        try:
            raw=get(url,"gb18030")
            rows=json.loads(raw[raw.index("["):raw.rindex("]")+1])
            if not rows: break
            fingerprint=tuple(str(r.get("code")) for r in rows)
            if fingerprint in seen_pages: break
            seen_pages.add(fingerprint); errors=0
            for r in rows:
                code=str(r.get("code","")).zfill(6); price=number(r.get("trade"))
                if len(code)!=6 or not code.isdigit() or price is None: continue
                quotes[code]=dict(code=code,name=str(r.get("name","")),price=price,
                    change=number(r.get("changepercent")),amount=number(r.get("amount")),
                    pe=number(r.get("per")),industry=str(r.get("industry") or ""))
            if len(rows)<80: break
        except Exception:
            errors+=1
            if errors>=3: break
        time.sleep(.25)
    if len(quotes)<500: raise RuntimeError("Quote index too small; retaining previous index")
    out=dict(fetchedAt=datetime.now(BJ).strftime("%Y-%m-%d %H:%M"),source="新浪 A 股报价",pages=len(seen_pages),
             scope="按页采集，可能存在缺失或停牌股票",quotes=list(quotes.values()))
    tmp=ROOT/"market.tmp"; tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(ROOT/"market.json")
    print("Market index",len(quotes),"quotes",len(seen_pages),"pages")
if __name__=="__main__": main()
