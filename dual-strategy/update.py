"""Build a public research snapshot. Never reads user portfolios or credentials."""
import json, os, sys, time, socket, importlib.util
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BJ=timezone(timedelta(hours=8))
socket.setdefaulttimeout(15)
def get(url, encoding="utf-8"):
    req=Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://finance.qq.com/"})
    with urlopen(req,timeout=18) as r: return r.read().decode(encoding,errors="replace")
def number(v):
    try:
        x=float(v)
        return x if abs(x)<1e30 else None
    except (ValueError,TypeError): return None
def curated():
    spec=importlib.util.spec_from_file_location("existing",ROOT.parent/"scripts"/"update_data.py")
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    out={}
    for rule in mod.SECTOR_RULES:
        for group in [rule]+rule.get("sub_themes",[]):
            for stock in group.get("stocks",[]):
                code=stock["code"]
                out.setdefault(code,{"code":code,"name":stock["name"],"themes":[]})
                label=group.get("tag",rule.get("sectorLabel",""))
                if label not in out[code]["themes"]: out[code]["themes"].append(label)
    out.setdefault("002032",dict(code="002032",name="苏泊尔",themes=["小家电"]))
    return out,mod
def bars(code):
    prefix="bj" if code.startswith(("4","8","92")) else "sh" if code.startswith(("6","9")) else "sz"
    sym=prefix+code
    data=json.loads(get("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="+sym+",day,,,250,qfq"))
    node=data.get("data",{}).get(sym,{})
    rows=node.get("qfqday") or node.get("day") or []
    result=[]
    for r in rows:
        if len(r)<6: continue
        vals=[number(x) for x in r[1:6]]
        if any(x is None for x in vals): continue
        o,c,h,l,v=vals
        result.append(dict(date=r[0],open=o,close=c,high=h,low=l,volume=v))
    return result
def analyze(item,history):
    if len(history)<121: return None
    b=history[-1]; prev=history[-2]; prior=history[-121:-1]
    lo=min(x["low"] for x in prior); hi=max(x["high"] for x in prior)
    if hi<=lo or prev["close"]<=0: return None
    position=(prev["close"]-lo)/(hi-lo)
    avg=sum(x["volume"] for x in history[-21:-1])/20
    ratio=b["volume"]/avg if avg>0 else 0
    breakout=b["close"]>max(x["high"] for x in history[-21:-1])
    ma20=sum(x["close"] for x in history[-20:])/20
    ret=b["close"]/prev["close"]-1
    out={**item,"date":b["date"],"close":b["close"],"change":round(ret*100,2),
         "position":round(position*100,1),"volumeRatio":round(ratio,2),
         "breakout":breakout,"ma20":round(ma20,2),"history":history[-120:]}
    out["shortSignal"]=bool(breakout and ratio>=1.3 and ret>0)
    out["longSignal"]=bool(position<=0.4 and breakout and b["close"]>ma20)
    return out
def sina_universe():
    chosen={}
    for sort,asc in [("changepercent",0),("amount",0),("per",1)]:
        for page in range(1,2):
            try:
                url="https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData?"+f"page={page}&num=80&sort={sort}&asc={asc}&node=hs_a&symbol=&_s_r_a=page"
                raw=get(url,"gb18030")
                rows=json.loads(raw[raw.index("["):raw.rindex("]")+1])
                for r in rows[:60]:
                    code=str(r.get("code","")).zfill(6); name=str(r.get("name",""))
                    if len(code)!=6 or not code.isdigit() or "ST" in name.upper() or (number(r.get("amount")) or 0)<30000000: continue
                    pe=number(r.get("per"))
                    if sort=="per" and (pe is None or not 0<pe<30): continue
                    chosen[code]=dict(code=code,name=name,pe=pe,themes=[])
            except Exception: pass
    return chosen
def estimate_first(code):
    # Approximation only. Ex-rights and special price limits may differ.
    prefix="bj" if code.startswith(("4","8","92")) else "sh" if code.startswith(("6","9")) else "sz"
    sym=prefix+code
    data=json.loads(get("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="+sym+",day,,,25"))
    rows=data.get("data",{}).get(sym,{}).get("day") or []
    closes=[number(r[2]) for r in rows if len(r)>=3]
    if len(closes)<22 or any(x is None for x in closes): return False
    from decimal import Decimal,ROUND_HALF_UP
    limit="0.20" if code.startswith(("300","301","688","689")) else "0.30" if code.startswith(("4","8","92")) else "0.10"
    def hit(i):
        target=(Decimal(str(closes[i-1]))*(1+Decimal(limit))).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
        return Decimal(str(closes[i]))==target
    return hit(len(closes)-1) and not any(hit(i) for i in range(len(closes)-21,len(closes)-1))
def finance(code,ak):
    f=ak.stock_financial_analysis_indicator(symbol=code,start_year=str(datetime.now(BJ).year-1))
    if f is None or f.empty: return {}
    r=f.sort_values("日期").iloc[-1]
    return {"reportDate":str(r.get("日期",""))[:10],"roe":number(r.get("净资产收益率(%)")),
            "profitGrowth":number(r.get("净利润增长率(%)")),"cashPerShare":number(r.get("每股经营性现金流(元)"))}
def news(mod):
    out=[]
    for ch in ["a-stock-channel","global-channel"]:
        try:
            data=json.loads(get("https://api-one-wscn.awtmt.com/apiv1/content/lives?channel="+ch+"&limit=25"))
            for x in data.get("data",{}).get("items",[]):
                title=(x.get("title") or "").strip()
                uri=x.get("uri") or ""
                if not title: continue
                if not uri.startswith("https://"): uri="https://wallstreetcn.com/"
                ts=x.get("display_time") or 0
                category="未分类"
                try:
                    _,label,score,_=mod.classify_item(title)
                    if score>0: category=label
                except Exception: pass
                out.append(dict(title=title[:100],url=uri,category=category,time=datetime.fromtimestamp(ts,BJ).strftime("%m-%d %H:%M") if ts else "",source="华尔街见闻"))
        except Exception: pass
    return out[:30]
def main():
    base,mod=curated(); warnings=[]; universe=dict(base); boards=[]; ak=None
    market_path=ROOT/"market.json"
    if market_path.exists():
        try:
            index=json.loads(market_path.read_text(encoding="utf-8"))
            age=(datetime.now(BJ)-datetime.strptime(index["fetchedAt"],"%Y-%m-%d %H:%M").replace(tzinfo=BJ)).days
            rows=index["quotes"]
            if age<=5 and len(rows)>=500:
                valid=[r for r in rows if not r["name"].upper().startswith(("ST","*","N","C","退")) and (r.get("amount") or 0)>=30000000]
                picks=sorted(valid,key=lambda r:r.get("change") or 0,reverse=True)[:40]
                picks+=sorted([r for r in valid if 0<(r.get("pe") or 0)<30],key=lambda r:r.get("amount") or 0,reverse=True)[:40]
                picks+=sorted([r for r in valid if 0<(r.get("pe") or 0)<30],key=lambda r:r["pe"])[:20]
                for r in picks:
                    old=universe.get(r["code"],{})
                    universe[r["code"]]={**old,"code":r["code"],"name":r["name"],"pe":r.get("pe"),"themes":old.get("themes",[])}
                scope="新浪报价索引 "+str(len(rows))+" 只，日线抽样 "+str(len(universe))+" 只"
        except Exception: pass
    try:
        import akshare as ak
        q=ak.stock_zh_a_spot_em()
        if q.empty: raise ValueError("empty quotes")
        q=q.copy()
        q=q[~q["名称"].astype(str).str.contains("ST",case=False,na=False)]
        q=q[q["成交额"]>=30000000]
        picks=list(q.sort_values("涨跌幅",ascending=False).head(40).to_dict("records"))
        picks+=list(q[q["市盈率-动态"].between(0.01,30)].sort_values("成交额",ascending=False).head(40).to_dict("records"))
        for r in picks:
            code=str(r["代码"]).zfill(6)
            old=universe.get(code,{})
            universe[code]={**old,"code":code,"name":str(r["名称"]),"themes":old.get("themes",[]),"pe":number(r.get("市盈率-动态"))}
        scope="东方财富行情初筛后抽样 "+str(len(universe))+" 只"
    except Exception as e:
        fallback=sina_universe() if len(universe)==len(base) else {}
        universe.update(fallback)
        if len(universe)>len(base) and not fallback:
            warnings.append("东方财富行情不可用，使用新浪报价索引")
        elif fallback:
            scope="新浪行情抽样及参考股票池 "+str(len(universe))+" 只"
            warnings.append("东方财富行情不可用，使用新浪抽样")
        else:
            scope="公开接口失败，使用已有项目的参考股票池 "+str(len(universe))+" 只"
            warnings.append("全市场行情未取得，范围有限")
    try:
        if ak is None: import akshare as ak
        b=ak.stock_board_concept_name_em().sort_values("涨跌幅",ascending=False).head(8)
        for r in b.to_dict("records"):
            name=str(r["板块名称"]); boards.append(dict(name=name,change=number(r.get("涨跌幅"))))
            try:
                members=ak.stock_board_concept_cons_em(symbol=name)
                for code in members["代码"].astype(str).str.zfill(6):
                    if code in universe: universe[code].setdefault("hotThemes",[]).append(name)
            except Exception: warnings.append("部分题材成份获取失败")
    except Exception: warnings.append("概念板块热度暂不可用")
    first=set(); pooldate=""
    try:
        if ak is None: import akshare as ak
        today=datetime.now(BJ).date()
        for k in range(5):
            d=today-timedelta(days=k)
            if d.weekday()>=5: continue
            pool=ak.stock_zt_pool_em(date=d.strftime("%Y%m%d"))
            if len(pool):
                first=set(pool.loc[pool["连板数"]==1,"代码"].astype(str).str.zfill(6)); pooldate=d.isoformat(); break
    except Exception: warnings.append("首板数据暂不可用")
    results=[]; failures=0
    with ThreadPoolExecutor(max_workers=4) as ex:
        jobs={ex.submit(bars,code):item for code,item in universe.items()}
        for fut in as_completed(jobs):
            try:
                item=jobs[fut]; h=fut.result(); out=analyze(item,h)
                if out:
                    out["firstBoard"]=out["date"]==pooldate and out["code"] in first
                    out["firstBoardEstimated"]=False
                    if not pooldate and out["change"]>=8:
                        try: out["firstBoardEstimated"]=estimate_first(out["code"])
                        except Exception: pass
                    results.append(out)
            except Exception: failures+=1
    if not results: raise RuntimeError("No usable price history; retaining previous snapshot")
    if failures: warnings.append(str(failures)+" 只股票历史行情获取失败")
    long=[r for r in results if r["longSignal"]]
    # Financial checks remain unknown when the source is unavailable.
    for r in sorted(long,key=lambda x:x["position"])[:12]:
        try:
            if ak is None: import akshare as ak
            r["finance"]=finance(r["code"],ak)
        except Exception: r["finance"]={}
        time.sleep(.2)
    for r in long:
        f=r.get("finance") or {}
        vals=[f.get("roe"),f.get("profitGrowth"),f.get("cashPerShare")]
        r["financeStatus"]="待核实" if any(v is None for v in vals) else ("财务初筛通过" if vals[0]>=8 and vals[1]>=-10 and vals[2]>0 else "财务未通过")
    long=[r for r in long if r["financeStatus"]!="财务未通过"]
    short=[r for r in results if r["shortSignal"] or r["firstBoard"] or r.get("firstBoardEstimated")]
    short.sort(key=lambda r:(bool(r.get("hotThemes")),r["volumeRatio"],r["change"]),reverse=True)
    long.sort(key=lambda r:(not bool(r.get("finance",{}).get("roe") and r.get("finance",{}).get("roe",0)>=8),r["position"]))
    if not boards:
        buckets={}
        for r in results:
            for theme in r.get("themes",[]): buckets.setdefault(theme,[]).append(r["change"])
        boards=[dict(name=k+"（参考样本）",change=round(sum(v)/len(v),2)) for k,v in buckets.items() if len(v)>=2]
        boards=sorted(boards,key=lambda x:x["change"],reverse=True)[:8]
        if boards: warnings.append("题材热度为参考股票池样本均值")
    try: headlines=news(mod)
    except Exception: headlines=[]
    if not headlines: warnings.append("新闻源暂不可用")
    now=datetime.now(BJ)
    snapshot=dict(updatedAt=now.strftime("%Y-%m-%d %H:%M"),date=max(r["date"] for r in results),
                  scope=scope,checked=len(results),requested=len(universe),warnings=list(dict.fromkeys(warnings)),
                  boards=boards,news=headlines,short=short[:40],long=long[:40])
    path=ROOT/"data.json"; temp=ROOT/"data.tmp"
    temp.write_text(json.dumps(snapshot,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    temp.replace(path)
    # Keep dated signal prices for forward observation; no personal information.
    logpath=ROOT/"signals.json"
    try: log=json.loads(logpath.read_text(encoding="utf-8")) if logpath.exists() else []
    except Exception: log=[]
    by={(x["date"],x["code"],x["strategy"]):x for x in log}
    for strategy,arr in [("短线",short),("中长期",long)]:
        for r in arr:
            key=(r["date"],r["code"],strategy)
            by.setdefault(key,dict(date=r["date"],code=r["code"],name=r["name"],strategy=strategy,signalClose=r["close"]))
    log=sorted(by.values(),key=lambda x:x["date"],reverse=True)[:12000]
    logpath.write_text(json.dumps(log,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("Snapshot",snapshot["date"],len(results),"short",len(short),"long",len(long))
if __name__=="__main__": main()
