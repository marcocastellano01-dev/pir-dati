"""Serie extra per ricostruire 30 anni (1996-oggi) degli strumenti senza storico.
Oro prima del 2004, cambi prima dell'euro, India prima del 2012.
Ogni fonte ha un ripiego: se una fallisce le altre restano."""
import io, os, time, urllib.request
import pandas as pd

os.makedirs("data", exist_ok=True)
out, log = {}, []

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=60).read().decode()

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

stooq("xauusd", "ORO_USD_stooq")
stooq("eurusd", "EURUSD_stooq")
stooq("usddem", "USDDEM_stooq")
stooq("usdinr", "USDINR_stooq")
stooq("^sen", "SENSEX_stooq")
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
