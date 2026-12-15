"""월별 지표를 받아 data.js를 만든다.

출처 (모두 GitHub의 공개 데이터셋, 매달 갱신됨)
- S&P 500, 10년 국채 금리, 기업 이익: datasets/s-and-p-500 (로버트 실러 교수 자료)
- 소비자물가(CPI): datasets/cpi-us (미국 노동통계국 자료)
- VIX: datasets/finance-vix (CBOE 자료)

로컬 테스트: python build_data.py <csv 폴더>
"""
import csv, io, json, math, statistics as st, sys, urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = "https://raw.githubusercontent.com/datasets"
SRC = {
    "spx": f"{RAW}/s-and-p-500/main/data/data.csv",
    "cpi": f"{RAW}/cpi-us/main/data/cpiai.csv",
    "vix": f"{RAW}/finance-vix/main/data/vix-daily.csv",
}
START = "1990-01"
K = ["dd", "cpi", "cpiTrend", "rate", "vix"]
W = {"dd": 2.0, "cpi": 1.5, "cpiTrend": 1.0, "rate": 1.0, "vix": 1.0}
N_NEAR = 40


def get(url):
    if len(sys.argv) > 1:
        return (Path(sys.argv[1]) / url.rsplit("/", 1)[1]).read_text()
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode()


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


# ---------- 원자료 ----------
spx, rate, earn, cpi, vixd = {}, {}, {}, {}, {}
for r in csv.DictReader(io.StringIO(get(SRC["spx"]))):
    m = r["Date"][:7]
    spx[m], rate[m], earn[m] = num(r["SP500"]), num(r["Long Interest Rate"]), num(r["Earnings"])
for r in csv.DictReader(io.StringIO(get(SRC["cpi"]))):
    cpi[r["Date"][:7]] = num(r["Index"])
for r in csv.DictReader(io.StringIO(get(SRC["vix"]))):
    d, c = r.get("DATE") or r.get("Date"), num(r.get("CLOSE") or r.get("Close"))
    if d and c is not None:
        vixd.setdefault(d[:7], []).append(c)
vix = {m: sum(v) / len(v) for m, v in vixd.items()}

peak, dd = 0, {}
for m in sorted(spx):
    if spx[m]:
        peak = max(peak, spx[m])
        dd[m] = spx[m] / peak * 100 - 100


def yoy(s, m, lag=0):
    a, b = s.get(sh(m, -lag)), s.get(sh(m, -lag - 12))
    return a / b * 100 - 100 if a and b else None


def fwd(m, k):
    a, b = spx.get(m), spx.get(sh(m, k))
    return b / a * 100 - 100 if a and b else None


table = []
m = START
while m in spx:
    c, c3 = yoy(cpi, m), yoy(cpi, m, 3)
    table.append({"m": m, "dd": dd.get(m), "cpi": c, "cpiTrend": c - c3 if c is not None and c3 is not None else None,
                  "rate": rate.get(m), "vix": vix.get(m), "f12": fwd(m, 12)})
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
            "p10": round(pct(f, .1), 1), "p90": round(pct(f, .9), 1), "worst": round(min(f), 1), "best": round(max(f), 1),
            "loss10": round(100 * sum(x < -10 for x in f) / len(f))}


near = nearest(now, hist)
base = summary(hist)
nearS = summary(near)

# 셈법을 바꿔도 결과가 유지되는지: 표본 수와 가중치를 바꿔 본 범위
alts = [W, {c: 1 for c in K}, {"dd": 3, "cpi": 1, "cpiTrend": .5, "rate": 1, "vix": 1}, {"dd": 1, "cpi": 2, "cpiTrend": 1, "rate": 2, "vix": .5}]
ups = [summary(nearest(now, hist, w, k))["up"] for w in alts for k in (20, 40, 60)]
nearS["upMin"], nearS["upMax"] = min(ups), max(ups)

# 비슷한 달을 사건별로 묶기
eras = json.loads((HERE / "eras.json").read_text(encoding="utf-8"))
eps = []
for r in sorted(near, key=lambda r: r["m"]):
    if eps and mnum(r["m"]) - mnum(eps[-1]["to"]) <= 6:
        eps[-1]["to"] = r["m"]; eps[-1]["f"].append(r["f12"])
    else:
        eps.append({"from": r["m"], "to": r["m"], "f": [r["f12"]]})
for e in eps:
    e["n"] = len(e["f"]); e["f12"] = round(st.median(e["f"]), 1); del e["f"]
    hit = next((x for x in eras if x["from"] <= e["to"] and e["from"] <= x["to"]), None)
    e["name"] = hit["name"] if hit else None
    e["story"] = hit["story"] if hit else None

# 과거에 미리 계산했다면 맞았을까 (그 시점까지 알 수 있던 자료만 사용)
wf = []
for r in full:
    if r["m"] < "2000-01" or r["f12"] is None:
        continue
    pool = [x for x in full if x["f12"] is not None and mnum(x["m"]) <= mnum(r["m"]) - 12]
    p = 100 * sum(x["f12"] > 0 for x in nearest(r, pool)) / N_NEAR
    wf.append((p, r["f12"]))
low = [f for p, f in wf if p < 50]
high = [f for p, f in wf if p >= 70]
test = {"n": len(wf), "lowN": len(low), "lowUp": round(100 * sum(f > 0 for f in low) / len(low)) if low else None,
        "highN": len(high), "highUp": round(100 * sum(f > 0 for f in high) / len(high)) if high else None}

# 기업 이익 시험: 발표까지 3개월 늦게 알 수 있다고 보고, 늘던 때와 줄던 때를 비교
eg = [(yoy(earn, r["m"], 3), r["f12"]) for r in hist]
eg = [x for x in eg if x[0] is not None]
pos, neg = [f for g, f in eg if g > 0], [f for g, f in eg if g <= 0]
test["earnUp"] = round(100 * sum(f > 0 for f in pos) / len(pos))
test["earnDownUp"] = round(100 * sum(f > 0 for f in neg) / len(neg))


# 한 번에 사기 vs 12달 나눠 사기 (1년 뒤 평가액 / 투자금)
def money(rs):
    out = []
    for r in rs:
        s, e = r["m"], sh(r["m"], 12)
        if not (spx.get(s) and spx.get(e)):
            continue
        lump = spx[e] / spx[s]
        dca = sum(spx[e] / spx[sh(s, i)] for i in range(12)) / 12
        out.append((lump, dca))
    return {"lumpMed": round(st.median(a for a, b in out), 3), "lumpWorst": round(min(a for a, b in out), 3),
            "dcaMed": round(st.median(b for a, b in out), 3), "dcaWorst": round(min(b for a, b in out), 3),
            "dcaBetter": round(100 * sum(b > a for a, b in out) / len(out))}


# 15% 넘게 빠졌던 때와 회복까지 걸린 시간 (한 달 평균 기준)
downs, pk, pm, cur = [], 0, None, None
for m in sorted(spx):
    v = spx[m]
    if not v:
        continue
    if v >= pk:
        if cur and cur["low"] <= -15:
            cur["rec"] = m; downs.append(cur)
        pk, pm, cur = v, m, None
    else:
        x = v / pk * 100 - 100
        if cur is None:
            cur = {"peak": pm, "low": x, "lowm": m}
        elif x < cur["low"]:
            cur["low"], cur["lowm"] = x, m
downs = [{"peak": d["peak"], "low": round(d["low"]), "fall": mnum(d["lowm"]) - mnum(d["peak"]),
          "back": mnum(d["rec"]) - mnum(d["peak"])} for d in downs if d["peak"] >= "1987"]

data = {
    "built": date.today().isoformat(),
    "now": {k: (round(now[k], 2) if isinstance(now[k], float) else now[k]) for k in ["m"] + K},
    "base": base, "near": nearS, "episodes": eps, "test": test,
    "money": {"base": money(hist), "near": money(near)},
    "downs": downs,
    "schedule": json.loads((HERE / "schedule.json").read_text(encoding="utf-8")),
}
(HERE.parent / "data.js").write_text("window.MACRO = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
print(json.dumps({k: data[k] for k in ["now", "base", "near", "test", "money"]}, ensure_ascii=False))
print(eps)
print(downs)
