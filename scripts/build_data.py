"""FRED에서 지표를 받아 data.js를 만든다. GitHub Actions가 평일마다 돌린다.

출처
- FRED (세인트루이스 연방준비은행): 나스닥100, VIX, 국채 금리, 기준금리, 물가, PPI, 소매판매, 실업률
- 로버트 실러 교수 자료(GitHub datasets/s-and-p-500): S&P 500 기업 이익 (채점용)

로컬 테스트: python build_data.py <csv 폴더>   (폴더에 <시리즈>.csv, data.csv)
"""
import csv, io, json, math, statistics as st, sys, urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
SHILLER = "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"
SERIES = ["NASDAQ100", "VIXCLS", "DGS10", "DGS2", "T10Y2Y", "DFEDTARU", "DFEDTAR",
          "CPIAUCSL", "CPILFESL", "PPIFIS", "RSAFS", "UNRATE"]
START = "1990-01"
K = ["dd", "cpi", "cpiTrend", "y10", "vix"]          # 닮은 정도를 재는 5가지
W = {"dd": 2.0, "cpi": 1.5, "cpiTrend": 1.0, "y10": 1.0, "vix": 1.0}
N_NEAR = 40


def get(url, name):
    if len(sys.argv) > 1:
        return (Path(sys.argv[1]) / name).read_text()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (data refresh)"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode()
        except Exception:
            if i == 2:
                raise


def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def sh(m, k):
    x = int(m[:4]) * 12 + int(m[5:]) - 1 + k
    return f"{x // 12:04d}-{x % 12 + 1:02d}"


def mnum(m):
    return int(m[:4]) * 12 + int(m[5:])


# ---------- 원자료: 날짜별 값 ----------
daily = {}
for s in SERIES:
    rows = list(csv.reader(io.StringIO(get(FRED + s, s + ".csv"))))[1:]
    daily[s] = [(r[0], num(r[1])) for r in rows if len(r) > 1 and num(r[1]) is not None]


def monthly(s, how="mean"):
    out = {}
    for d, v in daily[s]:
        out.setdefault(d[:7], []).append(v)
    return {m: (sum(v) / len(v) if how == "mean" else v[-1]) for m, v in out.items()}


ndx = monthly("NASDAQ100")
vix, y10, y2, spr = monthly("VIXCLS"), monthly("DGS10"), monthly("DGS2"), monthly("T10Y2Y")
fed = {**monthly("DFEDTAR", "last"), **monthly("DFEDTARU", "last")}
cpi, core, ppi, ret, une = (monthly(s, "last") for s in ["CPIAUCSL", "CPILFESL", "PPIFIS", "RSAFS", "UNRATE"])

earn = {}
for r in csv.DictReader(io.StringIO(get(SHILLER, "data.csv"))):
    earn[r["Date"][:7]] = num(r["Earnings"])

peak, dd = 0, {}
for m in sorted(ndx):
    peak = max(peak, ndx[m])
    dd[m] = ndx[m] / peak * 100 - 100


def yoy(s, m, lag=0):
    a, b = s.get(sh(m, -lag)), s.get(sh(m, -lag - 12))
    return a / b * 100 - 100 if a and b else None


def fwd(m, k):
    a, b = ndx.get(m), ndx.get(sh(m, k))
    return b / a * 100 - 100 if a and b else None


def r1(x, n=1):
    return None if x is None else round(x, n)


# ---------- 월별 표 ----------
FIELDS = ["ndx", "dd", "cpi", "core", "ppi", "retail", "unrate", "fed", "y10", "y2", "spread", "vix", "f12"]
table = []
m = START
last = max(ndx)
while mnum(m) <= mnum(last):
    c, c3 = yoy(cpi, m), yoy(cpi, m, 3)
    table.append({"m": m, "ndx": r1(ndx.get(m), 1), "dd": r1(dd.get(m)), "cpi": r1(c, 2),
                  "cpiTrend": c - c3 if c is not None and c3 is not None else None,
                  "core": r1(yoy(core, m), 2), "ppi": r1(yoy(ppi, m), 1), "retail": r1(yoy(ret, m), 1),
                  "unrate": une.get(m), "fed": fed.get(m), "y10": r1(y10.get(m), 2), "y2": r1(y2.get(m), 2),
                  "spread": r1(spr.get(m), 2), "vix": r1(vix.get(m)), "f12": r1(fwd(m, 12))})
    m = sh(m, 1)
full = [r for r in table if all(r[k] is not None for k in K)]
now = full[-1]
hist = [r for r in full if r["f12"] is not None]


def nearest(target, pool, w=W, k=N_NEAR):
    sd = {c: st.pstdev([r[c] for r in pool]) or 1 for c in K}
    return sorted(pool, key=lambda r: sum(w[c] * ((r[c] - target[c]) / sd[c]) ** 2 for c in K))[:k]


def pct(xs, p):
    xs = sorted(xs)
    i = (len(xs) - 1) * p
    lo = math.floor(i)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (i - lo)


def summary(rs):
    f = [r["f12"] for r in rs]
    return {"n": len(f), "up": round(100 * sum(x > 0 for x in f) / len(f)), "med": round(st.median(f), 1),
            "p10": round(pct(f, .1), 1), "p90": round(pct(f, .9), 1), "worst": round(min(f), 1),
            "best": round(max(f), 1), "loss10": round(100 * sum(x < -10 for x in f) / len(f))}


cand = [r for r in hist if mnum(r["m"]) <= mnum(now["m"]) - 24]   # 최근 2년은 지금과 겹쳐서 뺌
near = nearest(now, cand)
base, nearS = summary(hist), summary(near)
alts = [W, {c: 1 for c in K}, {"dd": 3, "cpi": 1, "cpiTrend": .5, "y10": 1, "vix": 1},
        {"dd": 1, "cpi": 2, "cpiTrend": 1, "y10": 2, "vix": .5}]
ups = [summary(nearest(now, cand, w, k))["up"] for w in alts for k in (20, 40, 60)]
nearS["upMin"], nearS["upMax"] = min(ups), max(ups)

# 비슷한 달을 사건별로 묶기 (6개월 안에 붙은 달은 한 번)
eras = json.loads((HERE / "eras.json").read_text(encoding="utf-8"))
eps = []
for r in sorted(near, key=lambda r: r["m"]):
    if eps and mnum(r["m"]) - mnum(eps[-1]["to"]) <= 6:
        eps[-1]["to"] = r["m"]; eps[-1]["ms"].append(r)
    else:
        eps.append({"from": r["m"], "to": r["m"], "ms": [r]})
for e in eps:
    e["n"] = len(e["ms"])
    e["f12"] = round(st.median(x["f12"] for x in e["ms"]), 1)
    e["pick"] = min(e["ms"], key=lambda x: abs(x["f12"] - e["f12"]))["m"]   # 사건의 대표 결과와 가장 가까운 달
    del e["ms"]
    ov = lambda x: min(mnum(e["to"]), mnum(x["to"])) - max(mnum(e["from"]), mnum(x["from"]))
    hit = max((x for x in eras if ov(x) >= 0), key=ov, default=None)   # 가장 많이 겹치는 사건 이름
    e["name"] = hit["name"] if hit else None
    e["story"] = hit["story"] if hit else None

# 채점: 2000년부터 매달, 그때 알 수 있던 자료만으로 다시 계산
wf = []
for r in full:
    if r["m"] < "2000-01" or r["f12"] is None:
        continue
    pool = [x for x in full if x["f12"] is not None and mnum(x["m"]) <= mnum(r["m"]) - 12]
    p = 100 * sum(x["f12"] > 0 for x in nearest(r, pool)) / N_NEAR
    wf.append((p, r["f12"]))
low = [f for p, f in wf if p < 50]
test = {"n": len(wf), "lowN": len(low), "lowUp": round(100 * sum(f > 0 for f in low) / len(low)) if low else None}
eg = [(yoy(earn, r["m"], 3), r["f12"]) for r in hist]
eg = [x for x in eg if x[0] is not None]
pos, neg = [f for g, f in eg if g > 0], [f for g, f in eg if g <= 0]
test["earnUp"] = round(100 * sum(f > 0 for f in pos) / len(pos))
test["earnDownUp"] = round(100 * sum(f > 0 for f in neg) / len(neg))


def money(rs):
    out = []
    for r in rs:
        s, e = r["m"], sh(r["m"], 12)
        if ndx.get(s) and ndx.get(e):
            out.append((ndx[e] / ndx[s], sum(ndx[e] / ndx[sh(s, i)] for i in range(12)) / 12))
    return {"lumpMed": round(st.median(a for a, b in out), 3), "lumpWorst": round(min(a for a, b in out), 3),
            "dcaMed": round(st.median(b for a, b in out), 3), "dcaWorst": round(min(b for a, b in out), 3),
            "dcaBetter": round(100 * sum(b > a for a, b in out) / len(out))}


# 20% 넘게 빠졌던 때와 회복 (한 달 평균 기준)
downs, pk, pm, cur = [], 0, None, None
for m in sorted(ndx):
    v = ndx[m]
    if v >= pk:
        if cur and cur["low"] <= -20:
            cur["rec"] = m; downs.append(cur)
        pk, pm, cur = v, m, None
    else:
        x = v / pk * 100 - 100
        if cur is None:
            cur = {"peak": pm, "low": x, "lowm": m}
        elif x < cur["low"]:
            cur["low"], cur["lowm"] = x, m
open_down = cur if cur and cur["low"] <= -20 else None
downs = [{"peak": d["peak"], "low": round(d["low"]), "fall": mnum(d["lowm"]) - mnum(d["peak"]),
          "back": mnum(d["rec"]) - mnum(d["peak"])} for d in downs if d["peak"] >= "1987"]


# ---------- 지금 (날짜별 최신값) ----------
def latest(s):
    return daily[s][-1]


ath = max(v for d, v in daily["NASDAQ100"])
nd, nv = latest("NASDAQ100")
ath_d = max(daily["NASDAQ100"], key=lambda x: x[1])[0]


def lm(series, yo=True):
    mm = max(series)
    return {"m": mm, "v": r1(yoy(series, mm) if yo else series[mm], 2)}


live = {
    "date": nd, "ndx": round(nv, 1), "ndxDD": round(nv / ath * 100 - 100, 1), "ath": ath_d,
    "vix": {"d": latest("VIXCLS")[0], "v": latest("VIXCLS")[1]},
    "y10": {"d": latest("DGS10")[0], "v": latest("DGS10")[1]},
    "y2": {"d": latest("DGS2")[0], "v": latest("DGS2")[1]},
    "spread": {"d": latest("T10Y2Y")[0], "v": latest("T10Y2Y")[1]},
    "fed": {"d": latest("DFEDTARU")[0], "v": latest("DFEDTARU")[1]},
    "cpi": lm(cpi), "core": lm(core), "ppi": lm(ppi), "retail": lm(ret), "unrate": lm(une, False),
}

data = {
    "built": date.today().isoformat(),
    "now": {k: (round(now[k], 2) if isinstance(now[k], float) else now[k]) for k in ["m"] + K},
    "live": live,
    "fields": FIELDS,
    "months": {r["m"]: [r[f] for f in FIELDS] for r in table},
    "base": base, "near": nearS, "episodes": eps, "test": test,
    "money": {"base": money(hist), "near": money(near)},
    "downs": downs,
    "schedule": json.loads((HERE / "schedule.json").read_text(encoding="utf-8")),
}
(HERE.parent / "data.js").write_text("window.MACRO = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
print(json.dumps({k: data[k] for k in ["now", "live", "base", "near", "test", "money"]}, ensure_ascii=False))
print([(e["from"], e["to"], e["n"], e["f12"], e["name"], e["pick"]) for e in eps])
print(downs, open_down)
