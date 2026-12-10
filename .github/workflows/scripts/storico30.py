"""Serie extra per ricostruire 30 anni (1996-oggi) degli strumenti senza storico.
Oro prima del 2004, cambi prima dell'euro, India prima del 2012.
Ogni fonte ha un ripiego: se una fallisce le altre restano."""
import io, os, time, urllib.request
import pandas as pd

os.makedirs("data", exist_ok=True)
out, log = {}, []

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=25).read().decode()

def stooq(sym, name):
    try:
        t = get(f"https://stooq.com/q/d/l/?s={sym}&i=m")
        d = pd.read_csv(io.StringIO(t), index_col=0, parse_dates=True)
        s = d["Close"]; s.index = s.index.to_period("M").to_timestamp()
        out[name] = s; log.append(f"{name},stooq:{sym},{len(s)},{s.index[0].date()}")
    except Exception as e:
        log.append(f"{name},stooq:{sym},0,{e}")

def fred(sid, name):
    try:
        t = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")
        d = pd.read_csv(io.StringIO(t), index_col=0, parse_dates=True)
        s = pd.to_numeric(d.iloc[:, 0], errors="coerce").resample("MS").last().dropna()
        out[name] = s; log.append(f"{name},fred:{sid},{len(s)},{s.index[0].date()}")
    except Exception as e:
        log.append(f"{name},fred:{sid},0,{e}")

def yahoo(t, name):
    import yfinance as yf
    for k in range(3):
        try:
            d = yf.download(t, start="1990-01-01", interval="1mo", auto_adjust=True, progress=False)
            if len(d):
                c = d["Close"]; s = c.iloc[:, 0] if hasattr(c, "columns") else c
                out[name] = s; log.append(f"{name},yahoo:{t},{len(s)},{s.index[0].date()}"); return
        except Exception as e:
            print(t, e)
        time.sleep(3)
    log.append(f"{name},yahoo:{t},0,-")

def github_ds():
    """Dataset pubblici su GitHub (fonte FRED/LBMA, medie mensili): oro dal 1833, cambi dal 1971."""
    try:
        g = pd.read_csv(io.StringIO(get("https://raw.githubusercontent.com/datasets/gold-prices/main/data/monthly.csv")))
        s = g.set_index(pd.to_datetime(g["Date"]))["Price"]; out["ORO_USD_ds"] = s
        log.append(f"ORO_USD_ds,github:datasets/gold-prices,{len(s)},{s.index[0].date()}")
    except Exception as e:
        log.append(f"ORO_USD_ds,github,0,{e}")
    try:
        f = pd.read_csv(io.StringIO(get("https://raw.githubusercontent.com/datasets/exchange-rates/main/data/monthly.csv")))
        f["Date"] = pd.to_datetime(f["Date"])
        for paese, nome in [("Germany", "USDDEM_ds"), ("India", "USDINR_ds"), ("Euro", "EURperUSD_ds")]:
            s = f[f["Country"] == paese].set_index("Date")["Exchange rate"]; out[nome] = s
            log.append(f"{nome},github:datasets/exchange-rates,{len(s)},{s.index[0].date()}")
    except Exception as e:
        log.append(f"cambi_ds,github,0,{e}")

github_ds()
fred("DEXGEUS", "USDDEM_fred")
fred("DEXINUS", "USDINR_fred")
fred("DEXUSEU", "EURUSD_fred")
yahoo("GC=F", "ORO_USD_yahoo")
yahoo("^BSESN", "SENSEX_yahoo")
yahoo("INDA", "INDA")
yahoo("FLXI.L", "FLXI")
yahoo("WHCA.L", "WHCA_L")
yahoo("XDWX.L", "XDWX_L")
yahoo("^SP500TR", "SP500TR")

pd.DataFrame(out).sort_index().to_csv("data/extra30_mensili.csv")
with open("data/extra30_log.csv", "w") as f:
    f.write("serie,fonte,righe,inizio\n" + "\n".join(log) + "\n")
print("\n".join(log))
