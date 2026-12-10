"""
Test sulle alternative ai 5 ETF Paese: stessi controlli di correlazioni.py,
più l'effetto di un 6% di ciascun candidato su un portafoglio-proxy.

Proxy USA a storico lungo -> equivalente UCITS indicato in tabella.
Output: results/alternative.md (+ CSV).
"""
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import correlazioni as c  # noqa: E402

CANDIDATI = {
    "EMXC": "EM ex-Cina",
    "EEMS": "EM small cap",
    "DGS":  "EM small cap dividendi",
    "EEMV": "EM min volatilità",
    "EFV":  "Intl value",
    "SCZ":  "Intl small cap",
    "AVDV": "Intl small cap value",
    "EWJ":  "Giappone",
    "INDA": "India (rif.)",
}
UCITS = {
    "EMXC": "iShares MSCI EM ex-China Acc (IE00BMG6Z448)",
    "EEMS": "SPDR MSCI EM Small Cap / iShares MSCI EM Small Cap",
    "DGS":  "nessun UCITS identico (strategia WisdomTree)",
    "EEMV": "iShares Edge MSCI EM Min Vol Acc",
    "EFV":  "Xtrackers / iShares MSCI World Value",
    "SCZ":  "SPDR MSCI World Small Cap (ZPRS, già in portafoglio)",
    "AVDV": "Avantis Global Small Cap Value (AVWS, già valutato)",
    "EWJ":  "iShares / Xtrackers MSCI Japan Acc",
    "INDA": "Franklin FTSE India (IE00BHZRQZ17)",
}
BASE_W = {"SPY": 0.35, "QQQ": 0.15, "SMH": 0.05, "EFA": 0.25, "EEM": 0.10, "GLD": 0.10}
OUT = c.OUT


def scarica():
    import time
    import yfinance as yf
    serie = {}
    for t in list(CANDIDATI) + list(c.MOTORI) + [c.FX]:
        for _ in range(3):
            try:
                d = yf.download(t, start="2008-01-01", interval="1mo",
                                auto_adjust=True, progress=False)
                if len(d):
                    s = d["Close"]
                    serie[t] = s.iloc[:, 0] if hasattr(s, "columns") else s
                    break
            except Exception as e:
                print(t, e)
            time.sleep(3)
        print(t, len(serie.get(t, [])), "mesi")
        time.sleep(1)
    raw = pd.DataFrame(serie)
    raw.index = pd.to_datetime(raw.index).to_period("M")
    raw = raw.groupby(level=0).last()
    raw = raw[raw.index < pd.Period(date.today(), "M")]
    os.makedirs(OUT, exist_ok=True)
    raw.to_csv(f"{OUT}/prezzi_alternative_mensili.csv")
    return raw


def fmt_pct(v, d=1):
    return "–" if pd.isna(v) else f"{v:.{d}%}"


def analizza(rend):
    os.makedirs(OUT, exist_ok=True)
    c.PAESI.clear()
    c.PAESI.update(CANDIDATI)          # così md() usa i nomi giusti
    righe = list(CANDIDATI)
    col = list(c.MOTORI)
    fine = rend.dropna(how="all").index[-1]

    sez = ["# Alternative agli ETF Paese\n",
           f"Dati mensili total return **in EUR**, fino a **{fine}**. Proxy USA. "
           f"Generato il {date.today()}.\n",
           "Lettura correlazioni: sotto 0,5 buono; 0,5–0,7 parziale; sopra 0,7 poco utile.\n"]

    inizio = pd.DataFrame({k: [str(rend[k].first_valid_index())] for k in righe}, index=["Dal"]).T
    inizio["UCITS equivalente"] = [UCITS[k] for k in righe]
    sez += ["\n## Candidati\n", c.md(inizio)]

    for titolo, mesi in [("Tutto lo storico disponibile", None), ("Ultimi 5 anni", 60), ("Ultimi 3 anni", 36)]:
        t = c.tabella_corr(rend, righe, col, mesi)
        t.to_csv(f"{OUT}/alt_corr_{'full' if mesi is None else str(mesi) + 'm'}.csv")
        sez += [f"\n## Correlazione – {titolo}\n", c.md(t)]

    crisi = rend[rend["SPY"] < -0.03]
    t = c.tabella_corr(crisi, righe, ["SPY", "QQQ", "SMH"], min_obs=12)
    t["Rend. medio"] = [crisi[k].mean() for k in righe]
    t["N mesi"] = [int(crisi[k].notna().sum()) for k in righe]
    tt = t.copy()
    for k in ["SPY", "QQQ", "SMH"]:
        tt[k] = tt[k].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
    tt["Rend. medio"] = tt["Rend. medio"].map(fmt_pct)
    tt["N mesi"] = tt["N mesi"].astype(str)
    sez += [f"\n## Nei mesi di crisi (S&P 500 < −3% in EUR)\n",
            f"S&P 500 in quei mesi: {fmt_pct(crisi['SPY'].mean())}, "
            f"semiconduttori: {fmt_pct(crisi['SMH'].mean())}.\n", c.md(tt)]

    m = pd.DataFrame({k: c.metriche(rend[k]) for k in righe + col}).T
    m.to_csv(f"{OUT}/alt_metriche.csv")
    mf = m.copy()
    for k in ["cagr", "vol", "maxdd"]:
        mf[k] = mf[k].map(fmt_pct)
    mf["sortino"] = mf["sortino"].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
    mf["anni"] = mf["anni"].map(lambda v: "–" if pd.isna(v) else f"{v:.1f}")
    mf.columns = ["Anni", "CAGR", "Volatilità", "Sortino", "Max DD"]
    sez += ["\n## Rischio/rendimento (in EUR)\n", c.md(mf)]

    # effetto di un 6% di ciascun candidato, sulla finestra in cui esiste
    base = sum(rend[k] * w for k, w in BASE_W.items())
    rows = {}
    for k in righe:
        d = pd.concat([base, rend[k]], axis=1).dropna()
        d.columns = ["b", "x"]
        if len(d) < 24:
            continue
        con = d["b"] * 0.94 + d["x"] * 0.06
        mb, mc = c.metriche(d["b"]), c.metriche(con)
        rows[k] = {"Anni": f"{mb['anni']:.1f}",
                   "Δ CAGR": f"{(mc['cagr'] - mb['cagr']) * 100:+.2f} pp",
                   "Δ Vol": f"{(mc['vol'] - mb['vol']) * 100:+.2f} pp",
                   "Δ Sortino": f"{mc['sortino'] - mb['sortino']:+.3f}",
                   "Δ Max DD": f"{(mc['maxdd'] - mb['maxdd']) * 100:+.2f} pp"}
    eff = pd.DataFrame(rows).T
    eff.to_csv(f"{OUT}/alt_effetto_portafoglio.csv")
    sez += ["\n## Effetto di un 6% su un portafoglio-proxy\n",
            "Base indicativa: 35% SPY, 15% QQQ, 5% SMH, 25% EFA, 10% EEM, 10% GLD; "
            "variante 94% base + 6% candidato, ribil. mensile, sulla finestra in cui il candidato esiste. "
            "Δ positivo su CAGR/Sortino = meglio; Δ Max DD positivo = perdita massima più piccola.\n",
            c.md(eff)]

    testo = "\n".join(sez) + "\n"
    with open(f"{OUT}/alternative.md", "w", encoding="utf-8") as f:
        f.write(testo)
    print(testo)


if __name__ == "__main__":
    analizza(c.in_euro(scarica()))
