"""Local prototype. No package installation required. Python 3.10+."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import csv, io, statistics
import json, os, re, math, datetime, threading, webbrowser

ROOT = Path(__file__).resolve().parent
from dotenv import load_dotenv
import time
load_dotenv(ROOT / ".env",encoding="utf-8-sig")
PORT = int(os.environ.get("PORT", "8765"))
SEARCH_API = "https://api.api.sh/99acres/v1/search"
MODEL_API = "https://openrouter.ai/api/v1/chat/completions"
CITIES = ["Mumbai", "Pune", "Noida", "Greater Noida", "Delhi", "Bangalore", "Hyderabad", "Chennai", "Kolkata", "Gurgaon", "Gurugram", "Ahmedabad", "Chandigarh", "Jaipur", "Lucknow", "Patna", "Indore", "Thane", "Navi Mumbai", "Faridabad", "Ghaziabad"]
DEFAULT_PLAN = {"city": "Mumbai", "purpose": "sale", "bedrooms": None, "budget_min": None, "budget_max": None, "area_min": None, "area_max": None, "area_basis": "carpet", "metric": "rate", "limit": 5, "locality": ""}
class UserError(Exception): pass

def number(v):
    if isinstance(v, bool): return None
    try:
        x=float(v)
        return x if math.isfinite(x) and x > 0 else None
    except (ValueError, TypeError, OverflowError): return None

def http_json(url, headers, payload=None, timeout=40):
    req=Request(url, data=None if payload is None else json.dumps(payload).encode(),
                headers={"Accept":"application/json", "Content-Type":"application/json", **headers})
    try:
        with urlopen(req, timeout=timeout) as res:
            raw=res.read(8_000_001)
            if len(raw)>8_000_000: raise UserError("Response too large")
            return json.loads(raw)
    except HTTPError as e:
        raise UserError(f"Upstream returned HTTP {e.code}. Check provider access, key, and quota.") from None
    except (OSError, ValueError):
        raise UserError("Upstream unavailable or response is not valid JSON.") from None

def valid_url(u):
    try:
        x=urlparse(str(u))
        return isinstance(u,str) and bool(x.path.strip("/")) and not x.username and "\\" not in u and x.scheme=="https" and (x.hostname=="99acres.com" or (x.hostname or "").endswith(".99acres.com"))
    except ValueError: return False

def money(value):
    if not isinstance(value,str): return number(value)
    m=re.fullmatch(r"(?:\u20b9|inr|rs\.?)?\s*(\d+(?:\.\d+)?)\s*(crores?|cr|lakhs?|lacs?|l|k)?",value.lower().strip().replace(",",""))
    if not m: return None
    unit=m[2] or ""
    scale=10000000 if unit.startswith("cr") else 100000 if unit.startswith("l") else 1000 if unit else 1
    return number(round(float(m[1])*scale,2))

def listing_image(row):
    for key in ("image","image_url","imageUrl","photo_url","thumbnail","cover_image","images","photos"):
        value=row.get(key)
        for entry in (value if isinstance(value,list) else [value]):
            if isinstance(entry,dict):
                entry=entry.get("url") or entry.get("src") or entry.get("image_url")
            if isinstance(entry,str) and re.match(r"^https://(?:[a-z0-9-]+\.)*99acres\.com/",entry,re.I):
                return entry
    return None

def normalize(row, provenance):
    if not isinstance(row,dict): return None
    if str(row.get("kind") or "property").lower()!="property": return None
    u=row.get("url") or row.get("propertyUrl") or row.get("portalUrl")
    if not valid_url(u): return None
    listing=re.search(r"-spid-([a-z]?\d+)/?$",urlparse(u).path,re.I)

    price=row.get("price") or row.get("priceInr") or row.get("price_inr") or row.get("total_price") or row.get("price_text")
    if row.get("currency") and str(row["currency"]).upper()!="INR": return None
    upper=row.get("price_max") or row.get("maxPrice")
    if isinstance(price,dict):
        upper=price.get("max",upper)
        price=price.get("min")
    p=money(price)
    if not p or (upper not in (None,"") and money(upper)!=p): return None
    status=row.get("availability") or row.get("status") or row.get("possession") or ""
    tags=row.get("tags")
    if isinstance(tags,list) and not status:
        status=next((t for t in tags if str(t).lower() in ("ready to move","under construction","new launch")),"")
    areas={
      "carpet":number(row.get("carpet_sqft") or row.get("carpetAreaSqft")),
      "builtup":number(row.get("builtup_sqft") or row.get("builtUpAreaSqft")),
      "super_builtup":number(row.get("super_builtup_sqft") or row.get("superBuiltupSqft"))
    }
    explicit=number(row.get("areaSqft") or row.get("area_sqft"))
    kind=str(row.get("areaType","")).lower().replace("-"," ")
    if explicit:
        if "super" in kind: areas["super_builtup"]=areas["super_builtup"] or explicit
        elif "carpet" in kind: areas["carpet"]=areas["carpet"] or explicit
        elif "built" in kind: areas["builtup"]=areas["builtup"] or explicit
    if not any(areas.values()): return None
    purpose=str(row.get("purpose") or row.get("listingType") or row.get("transactionType") or "sale").lower()
    if purpose=="buy": purpose="sale"
    if purpose not in ("sale","rent"): return None
    city=str(row.get("city") or "")
    title=str(row.get("title") or row.get("name") or row.get("property_name") or "Property")
    if row.get("society") and str(row["society"]).strip(): title=str(row["society"]).strip()+" - "+title
    return {"id":listing[1].upper() if listing else str(row.get("id") or u),
            "image":listing_image(row),"availability":str(status)[:80],"furnishing":str(row.get("furnishing") or "")[:80],
            "retrieved_at":row.get("retrieved_at") or row.get("fetched_at"),
            "title":title[:220],"url":u,"city":city[:100],"locality":str(row.get("locality") or "")[:100],
            "purpose":purpose,"type":str(row.get("type") or row.get("propertyType") or "")[:100],
            "price":p,"bedrooms":number(row.get("bedrooms") or row.get("bhk")),
            "areas":areas,"provenance":str(provenance),
            "evidence":str(row.get("evidence") or "")[:300],"posted":str(row.get("posted") or "")[:40]}

ACTIONS=("rank","compare","pair","larger","stats","frontier","explain","all","prices","similar")
DEFAULT_PLAN.update(action="rank",ready=False,strict=False,reference="")

def validate_plan(x, base):
    p=dict(base)
    if not isinstance(x,dict): return p
    if x.get("action") in ACTIONS: p["action"]=x["action"]
    for k in ("ready","strict"):
        if isinstance(x.get(k),bool): p[k]=x[k]
    for k in ("city","locality","reference"):
        if isinstance(x.get(k),str) and len(x[k])<=100: p[k]=x[k].strip()
    for k, options in {"purpose":["sale","rent"],"area_basis":["carpet","builtup","super_builtup"],"metric":["rate","price","area","highest_rate","highest_price"]}.items():
        if x.get(k) in options: p[k]=x[k]
    for k in ("bedrooms","budget_min","budget_max","area_min","area_max"):
        if k in x: p[k]=number(x[k])
    if "limit" in x and number(x["limit"]): p["limit"]=min(25,max(1,int(number(x["limit"]))))
    return p

def rules(question,base):
    p=dict(base); q=question.lower().replace(",","")
    if "reset" in q or "all retrieved" in q: p=dict(DEFAULT_PLAN)
    p.update(action="rank")
    if "all cities" in q: p.update(city="",locality="")

    for city in sorted(CITIES,key=len,reverse=True):
        if re.search(r"\b"+re.escape(city.lower())+r"\b",q):
            if p["city"].lower()!=city.lower():
                p.update(locality="",ready=False,strict=False,reference="")
                for k in ("bedrooms","budget_min","budget_max","area_min","area_max"): p[k]=None
            p["city"]=city; break
    if "all localities" in q: p["locality"]=""
    locality=re.search(r"\b(?:locality|sector)\s+([a-z0-9 -]+?)(?= under| below| with| in |$|[?.])",q)
    if locality and "by locality" not in q:
        p["locality"]=locality[0] if locality[0].startswith("sector") else locality[1]
    place=re.search(r"\bin ([a-z]+(?: [a-z]+)?)(?= which| that| under| with| below| for| by|[?.]|$)",q)
    if place and "locality" not in place[1] and place[1] not in ("my budget","the city","the area","all cities") and not any(c.lower() in place[1] for c in CITIES):
        p.update(city=place[1].title(),locality="")
    if "bengaluru" in q: p["city"]="Bangalore"
    if re.search(r"\b(any|all)\s+(bhk|bedrooms)",q): p["bedrooms"]=None
    bhk=re.search(r"(\d+)\s*bhk",q)
    if bhk:p["bedrooms"]=int(bhk.group(1))
    if re.search(r"\b(rent|rental|monthly)\b",q): p["purpose"]="rent"
    if re.search(r"\b(buy|sale|purchase)\b",q): p["purpose"]="sale"
    if "carpet" in q: p["area_basis"]="carpet"
    elif "super built" in q or "super built-up" in q: p["area_basis"]="super_builtup"
    elif "built" in q: p["area_basis"]="builtup"
    qrate=bool(re.search(r"per\s*(?:square\s*(?:feet|foot)|sq\.?\s*ft)|price/sqft|pps[fq]|unit price|value per|per sqft",q))
    if qrate: p["metric"]="highest_rate" if "highest" in q or "most expensive" in q else "rate"
    elif re.search(r"biggest|largest|most spacious",q):p["metric"]="area"
    elif "cheapest" in q or "lowest price" in q:p["metric"]="price"
    elif "most expensive" in q or "highest price" in q:p["metric"]="highest_price"
    for prefix,key in [(r"under|below|up to|less than|budget(?: of)?|within|at most","budget_max"),(r"over|above|at least|more than|min(?:imum)?","budget_min")]:
        m=re.search(r"(?:"+prefix+r")\s*(?:₹|rs\.?\s*)?\s*(\d+(?:\.\d+)?)\s*(crores?|cr\b|lakhs?|lacs?|l\b|k\b)",q)
        if m:
            unit=m.group(2); mul=10_000_000 if unit.startswith("cr") else 1000 if unit=="k" else 100_000
            p[key]=round(float(m.group(1))*mul,2)
            if key=="budget_max": p["strict"]=m[0].startswith(("under","below","less than"))
    for prefix,key in [(r"at least|above|over|minimum|more than","area_min"),(r"under|below|at most|maximum","area_max")]:
        m=re.search(r"(?:"+prefix+r")\s*(\d+(?:\.\d+)?)\s*(?:sq\.?\s*ft|square\s*(?:feet|foot))",q)
        if m:p[key]=float(m.group(1))
    m=re.search(r"(?:top|show|give)\s+(\d+)\b",q)
    if m:p["limit"]=min(25,max(1,int(m.group(1))))
    if re.search(r"ready[- _]to[- _]move",q): p["ready"]=True
    if "all statuses" in q: p["ready"]=False
    amount=re.search(r"(under|below|less than|up to|within|budget(?: of)?)\s*(?:\u20b9|inr|rs\.?)?\s*(\d{4,})\b(?!\s*(?:sq|cr|lac|lakh|k\b))",q)
    if amount:
        p.update(budget_max=number(amount[2]),strict=amount[1] in ("under","below","less than"))
    if "top five" in q: p["limit"]=5
    if "first two" in q or "first 2" in q: p["limit"]=2
    if "similar" in q and "locality" in q: p.update(action="similar",locality="",limit=5)
    elif "average" in q or "median" in q:
        p["action"]="stats" if "locality" in q or "rate" in q or qrate else "prices"
    elif re.search(r"more expensive|higher (?:total )?(?:price|cost)|costs more",q) and ("cheaper" in q or "lower" in q): p["action"]="pair"
    elif re.search("larger|bigger|more space",q) and re.search("lower|cheaper",q): p["action"]="larger"
    elif re.search("maximum space|pareto|most space",q): p.update(action="frontier",metric="area")
    elif re.search(r"\bwhy\b|explain",q): p["action"]="explain"
    elif "compare" in q: p["action"]="compare"
    elif re.search(r"\ball (?:retrieved|properties|listings)",q): p["action"]="all"
    ref=re.search(r"\b[a-z]\d{6,}\b",q)
    if ref: p["reference"]=ref[0].upper()
    return p

def plan(question, previous, model_key):
    base=validate_plan(previous,DEFAULT_PLAN)
    heuristic=rules(question,base)
    if not model_key: return heuristic,"Rule-based planner (no LLM key configured)",None
    prompt=("You are a real estate query planner, not a source of listings. Call search_and_analyze with only requested changes. "
      "Keep missing filters from the supplied prior state for follow-ups; reset location filters when city changes. "
      "Fields: city, locality, purpose=sale or rent, bedrooms (number or null), budget_min/budget_max in INR, "
      "area_min/area_max sqft, area_basis=carpet|builtup|super_builtup, metric=rate|price|area|highest_rate|highest_price, limit. "
      "For lowest price per square foot choose rate (NOT lowest total price); if budget/large size explicitly mentioned use filters. "
      "Select action=rank|compare|all|pair (higher total but lower rate)|larger (against reference ID)|stats (rates by locality)|prices (mean and median total prices)|similar (different locality)|frontier (maximum space)|explain. ready and strict (exclusive upper budget) are booleans. Preserve prior basis and filters unless changed. Never invent listings. Use the tool.")
    fields={k:{"type":["number","null"] if k in ("bedrooms","budget_min","budget_max","area_min","area_max","limit") else "boolean" if k in ("ready","strict") else "string"} for k in DEFAULT_PLAN if k!="reference"}
    fields["emphasis"]={"type":"string","enum":["space","unit_cost","total_cost"],"description":"Choose the most useful numerical explanation for this question."}
    fields["action"]["enum"]=list(ACTIONS)
    tool={"type":"function","function":{"name":"search_and_analyze","description":"Search listings, filter, calculate comparable INR per sqft and execute the requested analysis.","parameters":{"type":"object","properties":fields,"required":["action"],"additionalProperties":False}}}
    payload={"tools":[tool],"tool_choice":"required","model":os.getenv("OPENROUTER_MODEL","openrouter/free"),
       "messages":[{"role":"system","content":prompt},
                   {"role":"user","content":json.dumps({"question":question[:800],"prior":base})}],
       "temperature":0,"max_tokens":1500}
    try:
        r=http_json(MODEL_API,{"Authorization":"Bearer "+model_key},payload,timeout=40)
        call=r["choices"][0]["message"]["tool_calls"][0]["function"]
        if call["name"]!="search_and_analyze": raise ValueError()
        intent=json.loads(call["arguments"])
        if not isinstance(intent,dict) or intent.get("action") not in ACTIONS: raise ValueError()
        result=validate_plan(intent,heuristic)
        if heuristic["action"]!="rank": result["action"]=heuristic["action"]
        for k in ("city","bedrooms","budget_max","budget_min","strict","ready","metric","area_basis"):
            if heuristic[k]!=base[k]: result[k]=heuristic[k]
        # Do not let a model silently change the search scope.
        for k in ("ready","strict","area_basis","purpose","budget_max","budget_min","area_min","area_max","bedrooms"):
            result[k]=heuristic[k]
        if not re.search(r"\b(?:in|near|locality|sector)\b",question,re.I) or heuristic["action"]=="pair":
            result["locality"]=heuristic["locality"]
        if heuristic["city"] and heuristic["city"].lower() in question.lower() or not result["city"] or result["city"].lower() not in question.lower():
            result["city"]=heuristic["city"]
        if heuristic["metric"]!=base["metric"] or re.search(r"cheapest|lowest|largest|unit price|per square foot",question,re.I):
            result["metric"]=heuristic["metric"]
        result["reference"]=heuristic["reference"]
        result["limit"]=heuristic["limit"]
        if re.search("best value|largest|cheapest|lowest",question,re.I): result["action"]=heuristic["action"]
        if result["locality"] and result["locality"].lower() not in question.lower():
            result["locality"]=heuristic["locality"]
        if result["locality"].lower()==result["city"].lower(): result["locality"]=""
        if intent.get("emphasis") in ("space","unit_cost","total_cost"): result["emphasis"]=intent["emphasis"]
        return result,"LLM planner (OpenRouter)",None
    except Exception:
        return heuristic,"Rule-based fallback","LLM request failed; using deterministic intent parsing."

def fetch(plan, api_key, pages):
    rows=[]; total=None; complete=False; fetched=0; timestamps=[]; cached=[]; last_warning=None
    query={"city":city_name(plan["city"])}
    if plan["purpose"]=="rent": query["purpose"]="rent"
    if not plan["city"]: raise UserError("Choose one city for provider search.")
    if plan["ready"]: query["status"]="ready_to_move"
    if plan["locality"]:query["location"]=plan["locality"]
    if plan["bedrooms"]:query["bedrooms"]=int(plan["bedrooms"])
    # Apply area and budget locally for exact area basis consistency. Budget also safe to push down.
    for k in ("budget_min","budget_max"):
        if plan[k]:query[k]=int(plan[k])
    n=1
    total_pages=None
    for _ in range(min(3,pages)):
        try:
            params=query if n==1 else {**query,"page":n}
            data=http_json(SEARCH_API+"?"+urlencode(params),{"x-api-key":api_key},timeout=60)
            if not isinstance(data,dict) or not isinstance(data.get("results"),list):raise UserError("Unexpected provider response schema.")
        except UserError as ex:
            if not rows:raise
            last_warning=str(ex)+" Partial results retained.";break
        fetched+=1; total=data.get("total"); timestamps.append(data.get("fetched_at") or "not provided")
        cached.append(data.get("cached"))
        for row in data["results"]:
            if isinstance(row,dict):
                rows.append({**row,"retrieved_at":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})

        total_pages=number(data.get("total_pages")) or total_pages
        nxt=number(data.get("next_page"))
        if total_pages and n>=total_pages:
            complete=True
            break
        if not nxt and total_pages and "next_page" not in data: nxt=float(n+1)
        if not nxt:
            complete=not total_pages
            break
        if nxt<=n or not nxt.is_integer() or (total_pages and nxt>total_pages):
            last_warning="Invalid pagination pointer. Partial results retained."
            break
        n=int(nxt)
    stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    return rows,{"mode":"Provider response (99acres via API.SH)","total":total,"total_pages":total_pages,"pages":fetched,"complete":complete,"retrieved_at":stamp,"cached_pages":cached,"provider_timestamps":timestamps,"warning":last_warning}

def calculate_price_per_sqft(price,area):
    return price/area

def city_name(x):
    return x.lower().replace("gurugram","gurgaon").replace("bengaluru","bangalore")

def filter_properties(raw,p,provenance):
    norm=[normalize(r,provenance) for r in raw]
    seen=set(); matching=[]; rejected=0
    for r in norm:
        if not r:rejected+=1;continue
        identity=urlparse(r["url"]).path.rstrip("/").lower().split("-spid-")[-1]
        keys={("id",r["id"].lower()),("url",identity)}
        if keys & seen: rejected+=1;continue
        if p["ready"] and re.sub("[^a-z]","",r["availability"].lower())!="readytomove": continue
        if r["purpose"]!=p["purpose"]:continue
        city=city_name(r["city"] or r["locality"] or r["title"])
        target=city_name(p["city"])
        if target and not re.search(r"\b"+re.escape(target)+r"\b",city):continue
        if (target,city) in (("noida","greater noida"),("mumbai","navi mumbai")):continue
        if p["locality"] and p["locality"].lower().replace("-"," ") not in (r["locality"]+" "+r["title"]).lower().replace("-"," "):continue
        if p["bedrooms"] and r["bedrooms"]!=p["bedrooms"]:continue
        a=r["areas"].get(p["area_basis"])
        if not a:rejected+=1;continue
        price=r["price"]
        if p["budget_min"] and price<p["budget_min"]:continue
        if p["budget_max"] and (price>p["budget_max"] or p["strict"] and price==p["budget_max"]):continue
        if p["area_min"] and a<p["area_min"]:continue
        if p["area_max"] and a>p["area_max"]:continue
        if not math.isfinite(price/a): rejected+=1;continue
        seen.update(keys)
        matching.append({**r,"area":a,"area_basis":p["area_basis"],"rate":calculate_price_per_sqft(price,a)})
    return matching,rejected

def rank_properties(matching,p):
    metric=p["metric"]
    key={"rate":lambda r:(r["rate"],-r["area"],r["price"]),"price":lambda r:(r["price"],r["rate"]),"area":lambda r:(-r["area"],r["rate"]),"highest_rate":lambda r:(-r["rate"],r["price"]),"highest_price":lambda r:(-r["price"],r["rate"])}[metric]
    return sorted(matching,key=key)

def query_rows(raw,p,provenance):
    rows,rejected=filter_properties(raw,p,provenance)
    return rank_properties(rows,p),rejected

_recent={}
_search_lock=threading.Lock()

def search_properties(body,p):
    api_key=str(os.getenv("APISH_KEY","")).strip()
    mode=body.get("mode","live")
    if mode=="live":
        if not api_key:raise UserError("Set an API.SH key for live listing search. No listings were invented.")
        pages=max(1,min(3,int(number(body.get("pages")) or 3)))
        key=(pages,*(p[k] for k in ("city","purpose","ready","locality","bedrooms","budget_min","budget_max")))
        with _search_lock:
            previous=_recent.get(key)
            if previous and time.monotonic()-previous[0]<180 and not body.get("refresh"):
                return previous[1],dict(previous[2],reused=True)
            raw,meta=fetch(p,api_key,pages)
            if not meta["warning"]:
                if len(_recent)>=12: _recent.pop(next(iter(_recent)))
                _recent[key]=(time.monotonic(),raw,meta)
    elif mode=="import":
        supplied=body.get("imported")
        if isinstance(supplied,str):
            try: supplied=list(csv.DictReader(io.StringIO(supplied.lstrip("\ufeff")),strict=True))
            except csv.Error: raise UserError("Malformed CSV.")
        if isinstance(supplied,dict):
            if "results" not in supplied and "url" in supplied:
                supplied={"results":[supplied]}
            stamp=supplied.get("fetched_at")
            supplied=supplied.get("results")
            if isinstance(supplied,list):
                supplied=[dict(x,retrieved_at=x.get("retrieved_at") or stamp) for x in supplied if isinstance(x,dict)]
        if isinstance(supplied,list) and not 1<=len(supplied)<=10000: raise UserError("Import 1 to 10,000 rows.")
        if not isinstance(supplied,list):raise UserError("Import a JSON array or API response containing results.")
        raw=supplied[:10000]; meta={"mode":"User-imported listing data","complete":False,"total":None,"pages":None,"warning":"Imported rows are not independently verified or refreshed."}
    elif mode=="snapshot":
        raw=json.loads((ROOT/"real_source_snapshot.json").read_text(encoding="utf-8"))
        meta={"mode":"Historical source examples (not live)","complete":False,"total":None,"pages":None,"warning":"Previously published real-call examples, not current inventory. Availability is not verified."}
    else: raise UserError("Unknown data source.")
    return raw,meta

def answer(body):
    if not isinstance(body,dict): raise UserError("Expected JSON object.")
    question=str(body.get("question","")).strip()
    if not question:raise UserError("Enter a property question.")
    previous=body.get("previous")
    if not previous:
        previous={"city":"" if body.get("mode")=="import" else "Pune" if body.get("mode","live")=="live" else "Mumbai"}
    p,planner,warn=plan(question,previous,os.getenv("OPENROUTER_API_KEY","").strip())
    prior_ids=previous.get("shown",[]) if isinstance(previous,dict) else []
    if not isinstance(prior_ids,list): prior_ids=[]
    prior_ids=[x for x in prior_ids if isinstance(x,str)][:10000]
    first_two=bool(re.search(r"first (?:two|2)\b",question,re.I))
    use_shown=bool(re.search(r"\b(these|those|their|them|both)\b",question,re.I))
    if p["action"]=="similar":
        p["locality"]=""
    raw,meta=search_properties(body,p)
    # Require original property permalinks at the application boundary.
    verified=[]
    for row in raw:
        if not isinstance(row,dict): continue
        url=row.get("url") or row.get("propertyUrl") or row.get("portalUrl")
        if valid_url(url) and re.search(r"-spid-[a-z]?\d+/?$",urlparse(url).path,re.I):
            verified.append(row)
    projects=[]
    for row in raw:
        if not isinstance(row,dict) or "project" not in str(row.get("kind","")).lower(): continue
        project=row.get("project") if isinstance(row.get("project"),dict) else row
        url=project.get("url") or project.get("project_url")
        if valid_url(url):
            projects.append({"url":url,"title":str(project.get("title") or project.get("name") or project.get("project_name") or "Project"),"image":listing_image(project)})
    meta["project_cards"]=projects
    meta["projects"]=len(projects)
    matches,excluded=query_rows(verified,p,meta["mode"])
    by_id={x["id"]:x for x in matches}
    if first_two and prior_ids:
        if len(prior_ids)<2: raise UserError("Only one listing was shown. Request more listings to compare.")
        prior_ids=prior_ids[:2]
    if prior_ids and (first_two or (use_shown and p["action"] in ("prices","stats","compare"))):
        if any(i not in by_id for i in prior_ids): raise UserError("The earlier results changed. Refresh your search and try again.")
        matches=[by_id[i] for i in dict.fromkeys(prior_ids)]
    if p["action"]=="similar":
        ref=by_id.get(p["reference"] or (prior_ids[0] if prior_ids else ""))
        if not ref or not ref["locality"] or not ref["bedrooms"]:
            raise UserError("Choose a benchmark with a known locality and BHK from the current listings.")
        matches=[x for x in matches if x["locality"] and x["locality"].casefold()!=ref["locality"].casefold()
                 and x["bedrooms"]==ref["bedrooms"] and x["id"]!=ref["id"]]
        matches.sort(key=lambda x:abs(x["area"]-ref["area"])/ref["area"]+abs(x["price"]-ref["price"])/ref["price"])
        p["similar_to"]=ref["title"]
    selected=body.get("selected")
    if isinstance(selected,list) and len(selected)==2 and "compar" in question.lower() and "top" not in question.lower():
        matches=[x for x in matches if x["id"] in selected]
        if len(matches)!=2: raise UserError("Both selections must match the current filters and area basis.")
        p["action"]="compare"
        p["limit"]=2
    excluded+=len(raw)-len(verified)
    return generate_grounded_answer(matches,p,meta,len(raw),excluded,planner,warn)

def calculation(row):
    return (f"{row['title']} · ₹{row['price']:,.2f} ÷ {row['area']:,} "
            f"{row['area_basis'].replace('_',' ')} sq ft = ₹{row['rate']:,.2f}/sq ft")


def pareto(rows):
    frontier=[]
    for r in sorted(rows,key=lambda x:(x["rate"],-x["area"])):
        if not frontier or r["area"]>frontier[-1]["area"] or (
            r["area"]==frontier[-1]["area"] and r["rate"]==frontier[-1]["rate"]
        ):
            frontier.append(r)
    return frontier


def compare_properties(rows,p,frontier):
    action=p["action"]
    shown=rows[:p["limit"]]
    first=rows[0]
    if action=="similar":
        return shown,f"Alternatives to {p['similar_to']} in other localities with the same BHK, ranked by combined relative differences in area and asking price."
    if action=="prices":
        prices=[x["price"] for x in rows]
        return shown,f"Across {len(rows)} listings, the average asking price is ₹{statistics.mean(prices):,.2f} and the median is ₹{statistics.median(prices):,.2f}."
    if action=="pair":
        # Among strictly cheaper listings the highest rate is sufficient
        # to detect a trade-off. Higher total and lower rate imply more area.
        other=None
        for r in sorted(rows,key=lambda x:(x["price"],x["rate"])):
            if other and r["price"]>other["price"] and r["rate"]<other["rate"] and r["area"]>other["area"]:
                return [r,other], (f"{calculation(r)}\n{calculation(other)}\n"
                    f"The first costs ₹{r['price']-other['price']:,.2f} more and adds "
                    f"{r['area']-other['area']:,.2f} sq ft, reducing the unit rate by "
                    f"₹{other['rate']-r['rate']:,.2f}/sq ft "
                    f"({1-r['rate']/other['rate']:.2%} savings versus the second listing). "
                    f"Area increases by {r['area']/other['area']-1:.2%} while total price increases by {r['price']/other['price']-1:.2%}.")
            if not other or r["rate"]>other["rate"]: other=r
        return [],"No larger listing costs more overall while costing less per square foot in this set."
    if action=="larger":
        ref=next((r for r in rows if r["id"]==p["reference"]),None)
        if not ref: return [],"Select a matching listing in the table as your benchmark, then ask again."
        better=[r for r in rows if r["area"]>ref["area"] and r["rate"]<ref["rate"]]
        return better, f"{len(better)} listings have more space and a lower rate than {calculation(ref)}."
    if action=="stats":
        groups={}
        for r in rows:
            locality=r["locality"].strip() or "Unknown locality"
            groups.setdefault((r["city"],locality),[]).append(r["rate"])
        lines=[f"{loc} ({city}, n={len(v)}) · average ₹{statistics.mean(v):,.2f}, median ₹{statistics.median(v):,.2f}/sq ft"
               for (city,loc),v in sorted(groups.items())]
        return shown,"\n".join(lines)
    if action=="frontier":
        shown=sorted(frontier,key=lambda r:(-r["area"],r["rate"]))
        note="" if p["budget_max"] else "No budget ceiling set. "
        return shown,note+f"Maximum space among matches · {calculation(shown[0])}. Each option below is on the area versus unit rate Pareto frontier."
    if action=="compare" and len(shown)==2:
        a,b=shown
        return shown,calculation(a)+"\n"+calculation(b)+f"\nFirst minus second: \u20b9{a['price']-b['price']:+,.2f} total, {a['area']-b['area']:+,.2f} sq ft, \u20b9{a['rate']-b['rate']:+,.2f}/sq ft."
    if action=="compare":
        delta=""
        if len(shown)>1:
            delta=f" Unit rates differ by ₹{max(r['rate'] for r in shown)-min(r['rate'] for r in shown):,.2f}/sq ft across these listings."
        return shown,f"Comparing the top {len(shown)} of {len(rows)} matches.{delta}\n"+calculation(first)
    if action=="all": shown=rows
    label={"rate":"lowest unit rate","price":"lowest total price","area":"largest area",
           "highest_rate":"highest unit rate","highest_price":"highest total price"}[p["metric"]]
    summary=f"First of {len(rows)} by {label} · {calculation(first)}."
    if action=="explain":
        selected=next((r for r in rows if r["id"]==p["reference"]),None)
        if selected and selected!=first:
            summary=f"Your selection ranks #{rows.index(selected)+1}. "+summary
        if len(rows)>1:
            summary+="\nRunner-up · "+calculation(rows[1])
            summary+=". Ties favor "+("more space." if p["metric"]=="rate" else "lower total price." if p["metric"]=="highest_rate" else "lower unit rate.")
        else: summary+=" This is the only comparable listing."
    return shown,summary


def generate_grounded_answer(matches,p,meta,count,excluded,planner,warn):
    frontier=pareto(matches)
    trace=[planner,f"search_properties · {count} records",f"filter_properties · {len(matches)} comparable",
           f"calculate_price_per_sqft · INR / {p['area_basis']} sq ft",f"rank_properties · {p['metric']}"]
    if matches:
        results,summary=compare_properties(matches,p,frontier)
        trace.append("compare_properties · "+p["action"])
        if p["purpose"]=="rent": summary+=" Prices and rates are monthly."
    else:
        results=[]
        summary=f"No comparable {p['area_basis']} records match in {p['city'] or 'all cities'}. Check filters, area type and source coverage."
    p["shown"]=[x["id"] for x in results]
    if results and p["action"]=="rank" and p.get("emphasis") and len(matches)>1:
        key={"unit_cost":"rate","total_cost":"price","space":"area"}[p["emphasis"]]
        median=statistics.median(x[key] for x in matches)
        diff=results[0][key]/median-1
        label={"area":"area","price":"asking price","rate":"unit rate"}[key]
        summary+=f" Its {label} is {abs(diff):.2%} {'above' if diff>0 else 'below'} the matching median." if diff else f" Its {label} equals the matching median."
    trace.append("generate_grounded_answer")
    return {"answer":summary,"plan":p,"planner":planner,"planner_warning":warn,"meta":meta,
            "retrieved":count,"matches":len(matches),"excluded":excluded,"results":results,
            "tradeoffs":{"lowest_rate":min(matches,key=lambda x:(x["rate"],-x["area"]),default=None),
                         "largest_area":max(matches,key=lambda x:(x["area"],-x["rate"]),default=None),
                         "pareto_count":len(frontier),"frontier":frontier[:5]},"trace":trace}


class Handler(BaseHTTPRequestHandler):
    def send_json(self,obj,status=200):
        data=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path not in ("/","/index.html"):self.send_error(404);return
        data=(ROOT/"index.html").read_bytes()
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if self.path!="/chat":self.send_error(404);return
        try:
            if self.headers.get("Host","").split(":")[0] not in ("localhost","127.0.0.1"):
                raise UserError("Local requests only.")
            if self.headers.get_content_type()!="application/json": raise UserError("Expected JSON.")
            origin=self.headers.get("Origin")
            if origin and origin not in (f"http://127.0.0.1:{PORT}",f"http://localhost:{PORT}"):
                raise UserError("Local requests only.")
            n=int(self.headers.get("Content-Length",0))
            if n<=0 or n>5_000_000:raise UserError("Request exceeds allowed size.")
            b=json.loads(self.rfile.read(n))
            self.send_json(answer(b))
        except (UserError,ValueError,TypeError) as e: self.send_json({"error":str(e)},400)
        except Exception: self.send_json({"error":"Unexpected processing error. No fabricated results returned."},500)
    def log_message(self,fmt,*args):
        # Never log credentials or request contents.
        print(fmt % args)
if __name__=="__main__":
    print(f"PropertyLens running at http://127.0.0.1:{PORT}")
    if os.environ.get("NO_BROWSER")!="1":threading.Timer(.6,lambda:webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    ThreadingHTTPServer(("127.0.0.1",PORT),Handler).serve_forever()
