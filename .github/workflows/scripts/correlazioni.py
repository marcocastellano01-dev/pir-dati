"""
Test di correlazione: 5 ETF Paese (+ Indonesia) contro i "motori" del portafoglio.

Proxy USA a storico lungo (gli UCITS hanno storici brevi ma replicano lo stesso indice):
  Paesi:      INDA (India), EWZ (Brasile), EWW (Messico), VNM (Vietnam), EPOL (Polonia), EIDO (Indonesia)
  Portafoglio: SPY (S&P 500), QQQ (Nasdaq-100), SMH (semiconduttori), EFA (sviluppati ex-USA),
               EEM (emergenti), GLD (oro), DBMF (managed futures, dal 2019)

Tutti i rendimenti sono MENSILI, TOTAL RETURN, convertiti in EURO (quello che vede un investitore italiano).
Output in results/: correlazioni.md (leggibile da telefono) + CSV.
"""
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

PAESI = {"INDA": "India", "EWZ": "Brasile", "EWW": "Messico",
         "VNM": "Vietnam", "EPOL": "Polonia", "EIDO": "Indonesia"}
MOTORI = {"SPY": "S&P 500", "QQQ": "Nasdaq-100", "SMH": "Semiconduttori",
          "EFA": "Svil. ex-USA", "EEM": "Emergenti", "GLD": "Oro", "DBMF": "Managed fut."}
CINQUE = ["INDA", "EWZ", "EWW", "VNM", "EPOL"]
FX = "EURUSD=X"
OUT = "results"


def scarica():
    import time
    import yfinance as yf
    serie = {}
    for t in list(PAESI) + list(MOTORI) + [FX]:
        for k in range(3):
            try:
                d = yf.download(t, start="2008-01-01", interval="1mo",
                                auto_adjust=True, progress=False)
                if len(d):
                    c = d["Close"]
                    serie[t] = c.iloc[:, 0] if hasattr(c, "columns") else c
                    break
            except Exception as e:
                print(t, e)
            time.sleep(3)
        print(t, len(serie.get(t, [])), "mesi")
        time.sleep(1)
    raw = pd.DataFrame(serie)
    raw.index = pd.to_datetime(raw.index).to_period("M")
    raw = raw.groupby(level=0).last()
    oggi = pd.Period(date.today(), "M")
    raw = raw[raw.index < oggi]          # scarta il mese in corso (incompleto)
    os.makedirs(OUT, exist_ok=True)
    raw.to_csv(f"{OUT}/prezzi_paesi_mensili.csv")
    return raw


def in_euro(prezzi):
    fx = prezzi[FX]                         # USD per 1 EUR
    eur = prezzi.drop(columns=[FX]).div(fx, axis=0)
    return eur.pct_change(fill_method=None)


def metriche(r):
    r = r.dropna()
    if len(r) < 24:
        return dict(anni=np.nan, cagr=np.nan, vol=np.nan, sortino=np.nan, maxdd=np.nan)
    eq = (1 + r).cumprod()
    anni = len(r) / 12
    cagr = eq.iloc[-1] ** (1 / anni) - 1
    vol = r.std() * np.sqrt(12)
    down = r[r < 0]
    dd_dev = np.sqrt((down ** 2).sum() / len(r)) * np.sqrt(12)
    sortino = (r.mean() * 12) / dd_dev if dd_dev > 0 else np.nan
    maxdd = (eq / eq.cummax() - 1).min()
    return dict(anni=round(anni, 1), cagr=cagr, vol=vol, sortino=sortino, maxdd=maxdd)


def tabella_corr(rend, righe, colonne, mesi=None, min_obs=24):
    d = rend if mesi is None else rend.iloc[-mesi:]
    out = pd.DataFrame(index=righe, columns=colonne, dtype=float)
    for a in righe:
        for b in colonne:
            if a == b:
                out.loc[a, b] = 1.0
                continue
            pair = d[[a, b]].dropna()
            out.loc[a, b] = pair[a].corr(pair[b]) if len(pair) >= min_obs else np.nan
    return out


def md(df, fmt="{:.2f}", rinomina=True):
    df = df.copy()
    if rinomina:
        nomi = {**PAESI, **MOTORI, "PANIERE5": "Paniere 5"}
        df.index = [nomi.get(i, i) for i in df.index]
        df.columns = [nomi.get(c, c) for c in df.columns]
    head = "| | " + " | ".join(df.columns) + " |"
    sep = "|---" * (len(df.columns) + 1) + "|"
    rows = []
    for i, r in df.iterrows():
        cells = []
        for v in r:
            cells.append("–" if pd.isna(v) else (fmt.format(v) if isinstance(v, (float, np.floating)) else str(v)))
        rows.append(f"| **{i}** | " + " | ".join(cells) + " |")
    return "\n".join([head, sep] + rows)


def analizza(rend):
    os.makedirs(OUT, exist_ok=True)
    rend = rend.copy()
    rend["PANIERE5"] = rend[CINQUE].mean(axis=1, skipna=False)   # equipesato, ribil. mensile
    righe = list(PAESI) + ["PANIERE5"]
    col = list(MOTORI)

    fine = rend.dropna(how="all").index[-1]
    sezioni = [f"# Test di correlazione ETF Paese\n",
               f"Dati mensili total return **in EUR**, fino a **{fine}**. "
               f"Proxy USA (stesso indice degli UCITS). Generato il {date.today()}.\n",
               "Lettura: sotto 0,5 = buon diversificatore; 0,5–0,7 = parziale; sopra 0,7 = poco utile.\n"]

    for titolo, mesi in [("Tutto lo storico (dal 2010 circa)", None),
                         ("Ultimi 5 anni", 60), ("Ultimi 3 anni", 36)]:
        t = tabella_corr(rend, righe, col, mesi)
        t.to_csv(f"{OUT}/corr_{'full' if mesi is None else str(mesi) + 'm'}.csv")
        sezioni += [f"\n## Correlazione – {titolo}\n", md(t)]

    # correlazione nei mesi di crisi: mesi in cui SPY (in EUR) ha perso > 3%
    crisi = rend[rend["SPY"] < -0.03]
    t = tabella_corr(crisi, righe, ["SPY", "QQQ", "SMH"], min_obs=12)
    n = len(crisi)
    sezioni += [f"\n## Nei mesi di crisi (S&P 500 < −3% in EUR, n={n})\n",
                "Qui conta davvero: un diversificatore deve tenere quando gli USA scendono.\n",
                md(t)]
    media = crisi[righe + ["SPY", "SMH"]].mean().to_frame("Rend. medio").T
    sezioni += ["\nRendimento medio in quei mesi:\n", md(media, "{:.1%}")]

    # correlazione rolling 36 mesi vs SPY
    roll = pd.DataFrame({k: rend[k].rolling(36).corr(rend["SPY"]) for k in righe})
    stat = pd.DataFrame({"Min": roll.min(), "Media": roll.mean(),
                         "Max": roll.max(), "Ultima": roll.ffill().iloc[-1]})
    roll.to_csv(f"{OUT}/rolling36_vs_spy.csv")
    sezioni += ["\n## Correlazione mobile 36 mesi vs S&P 500\n",
                "Mostra quanto la correlazione è stabile nel tempo.\n", md(stat)]

    # correlazione interna tra i 5
    t = tabella_corr(rend, CINQUE, CINQUE)
    sezioni += ["\n## Correlazione tra i 5 Paesi (tutto lo storico)\n", md(t)]

    # metriche rischio/rendimento
    m = pd.DataFrame({k: metriche(rend[k]) for k in righe + col}).T
    m.to_csv(f"{OUT}/metriche.csv")
    mf = m.copy()
    for c in ["cagr", "vol", "maxdd"]:
        mf[c] = mf[c].map(lambda v: "–" if pd.isna(v) else f"{v:.1%}")
    mf["sortino"] = mf["sortino"].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
    mf["anni"] = mf["anni"].map(lambda v: "–" if pd.isna(v) else f"{v:.1f}")
    mf.columns = ["Anni", "CAGR", "Volatilità", "Sortino", "Max DD"]
    sezioni += ["\n## Rischio/rendimento (in EUR)\n", md(mf, rinomina=True)]

    # effetto su un portafoglio-proxy semplice
    base_w = {"SPY": 0.35, "QQQ": 0.15, "SMH": 0.05, "EFA": 0.25, "EEM": 0.10, "GLD": 0.10}
    base = sum(rend[k] * w for k, w in base_w.items())
    con = base * 0.94 + rend["PANIERE5"] * 0.06
    comune = pd.concat([base, con], axis=1).dropna()
    comune.columns = ["Base", "Base + 6% Paesi"]
    mm = pd.DataFrame({c: metriche(comune[c]) for c in comune}).T
    for c in ["cagr", "vol", "maxdd"]:
        mm[c] = mm[c].map(lambda v: f"{v:.2%}")
    mm["sortino"] = mm["sortino"].map(lambda v: f"{v:.3f}")
    mm["anni"] = mm["anni"].map(lambda v: f"{v:.1f}")
    mm.columns = ["Anni", "CAGR", "Volatilità", "Sortino", "Max DD"]
    sezioni += ["\n## Effetto su un portafoglio-proxy\n",
                "Base indicativa: 35% SPY, 15% QQQ, 5% SMH, 25% EFA, 10% EEM, 10% GLD "
                "(non sono i tuoi pesi esatti). Variante: 6% al paniere dei 5 Paesi, ribil. mensile.\n",
                md(mm, rinomina=False)]

    testo = "\n".join(sezioni) + "\n"
    with open(f"{OUT}/correlazioni.md", "w", encoding="utf-8") as f:
        f.write(testo)
    print(testo)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        # dati sintetici solo per verificare che lo script giri
        rng = np.random.default_rng(0)
        idx = pd.period_range("2008-01", "2026-11", freq="M")
        cols = list(PAESI) + list(MOTORI)
        mkt = rng.normal(0.008, 0.04, len(idx))
        data = {c: mkt * rng.uniform(0.3, 1.2) + rng.normal(0.003, 0.05, len(idx)) for c in cols}
        r = pd.DataFrame(data, index=idx)
        r.loc[:"2019-05", "DBMF"] = np.nan
        analizza(r)
    else:
        analizza(in_euro(scarica()))
