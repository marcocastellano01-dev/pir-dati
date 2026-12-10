"""Ricostruzione mensile in EUR 1996-oggi degli strumenti del portafoglio.
Regola: ETF reale (quotazione in EUR) da quando esiste; prima, l'ETF USA sullo stesso indice;
prima ancora, un fondo o un indice equivalente; dove nulla esiste, una sintesi dichiarata.
Ogni serie USD e convertita in EUR (prima del 1999 via marco tedesco, 1 EUR = 1,95583 DEM)."""
import numpy as np, pandas as pd, json, os
B = os.path.dirname(os.path.abspath(__file__)) + '/../../../'
P = pd.read_csv(B + 'data/portafoglio_mensili.csv', index_col=0, parse_dates=True)
S = pd.read_csv(B + 'data/storico_mensili.csv', index_col=0, parse_dates=True)
X = pd.read_csv(B + 'data/extra30_mensili.csv', index_col=0, parse_dates=True)
for d in (P, S, X): d.index = d.index.to_period('M').to_timestamp()
A = pd.concat([S, P.drop(columns=[c for c in P.columns if c in S.columns]), X], axis=1, sort=True)
A = A.loc['1990-01-01':'2026-11-01']
START, END = '1996-05-01', A.index[-1]

# ---------- cambio: USD per 1 EUR ----------
fx = pd.Series(np.nan, index=A.index)
for c in ['EURUSD_fred', 'DEXUSEU', 'EURUSD=X', 'EURUSD_stooq']:
    if c in A: fx = fx.fillna(A[c])
if 'EURperUSD_ds' in A: fx = fx.fillna(1 / A['EURperUSD_ds'])
for c in ['USDDEM_fred', 'USDDEM_ds']:
    if c in A: fx = fx.fillna(1.95583 / A[c])
fx = fx.ffill()
inr = A.get('USDINR_fred'); inr = A.get('USDINR_ds') if inr is None else inr.fillna(A.get('USDINR_ds'))

def ret(s): return s.pct_change(fill_method=None)
def eur(r_usd): return (1 + r_usd) * (fx.shift(1) / fx) - 1
R = {c: ret(A[c]) for c in A.columns}
U = lambda c: eur(R[c])             # rendimento in EUR di una serie in USD
E = lambda c: R[c].where(R[c].index >= '2016-01-01')   # ETF europei: dati Yahoo affidabili solo dal 2016
FEE = lambda pa: (1 - pa) ** (1 / 12) - 1

def chain(parts):
    """parts: lista (serie_rendimenti, etichetta) dalla piu recente alla piu vecchia."""
    out = pd.Series(np.nan, index=A.index); src = pd.Series('', index=A.index)
    for r, lab in parts:
        m = out.isna() & r.notna(); out[m] = r[m]; src[m] = lab
    return out, src

world_intl = U('EFA').fillna(U('VGTSX'))
spx = U('VFINX')
world = .62 * spx + .38 * world_intl

# oro in USD: future (fine mese) dal 2000; prima, e nei mesi mancanti, media mensile LBMA
_g = A['ORO_USD_yahoo'].pct_change(fill_method=None)
_g0 = A['ORO_USD_ds'].pct_change(fill_method=None)
_g = _g.where(_g.notna(), _g0)
GOLD_LVL = (1 + _g.fillna(0)).cumprod()

# ---------- managed futures sintetico (trend following 3-6-12 mesi, a parità di rischio) ----------
def tsmom():
    tb = (A['^IRX'] / 100 / 12).ffill()
    gold_usd = GOLD_LVL
    ex = pd.DataFrame({
        'azioni USA': R['VFINX'] - tb, 'azioni emergenti': R['VEIEX'] - tb, 'Treasury lunghi': R['VUSTX'] - tb,
        'Treasury medi': R['VFITX'] - tb, 'materie prime': R['^SPGSCI'], 'oro': gold_usd.pct_change(),
        'euro/dollaro': fx.pct_change()})
    lvl = (1 + ex.fillna(0)).cumprod().where(ex.notna())
    sig = sum(np.sign(lvl / lvl.shift(n) - 1) for n in (3, 6, 12)) / 3
    vol = ex.rolling(36, min_periods=12).std() * np.sqrt(12)
    w = (sig * (.10 / vol)).shift(1)                     # posizione decisa a fine mese precedente
    n = w.notna().sum(axis=1).replace(0, np.nan)
    raw = (w * ex).sum(axis=1, min_count=1) / n
    pv = raw.rolling(36, min_periods=12).std().shift(1) * np.sqrt(12)
    lev = (.11 / pv).clip(upper=3)
    usd = tb + lev * raw + FEE(.0085)
    return eur(usd), ex.columns.tolist()
mf_eur, MF_ASSETS = tsmom()

gold_usd_r = _g
sensex = None
for c in ['SENSEX_yahoo']:
    if c in A and A[c].notna().sum() > 50:
        sensex = A[c] if sensex is None else sensex.fillna(A[c])
india_proxy = None
if sensex is not None and inr is not None:
    r_inr = sensex.pct_change() + .013 / 12                         # + dividendi ~1,3% annuo
    india_proxy = (1 + r_inr) * (inr.shift(1) / inr) - 1            # INR -> USD
    india_proxy = eur(india_proxy)

INST = {}
INST['SXR8'] = chain([(E('SXR8.DE'), 'SXR8 (ETF reale)'), (spx, 'Vanguard 500 Index (VFINX)')])
INST['XDWX'] = chain([(U('EFA'), 'iShares MSCI EAFE (EFA)'), (U('VGTSX'), 'Vanguard Total Intl (VGTSX)')])
qual_syn = .70 * spx + .30 * world_intl
INST['QUALITY'] = chain([(E('IS3Q.DE'), 'IS3Q (ETF reale)'), (U('QUAL'), 'iShares MSCI USA Quality (QUAL)'),
                         (qual_syn, 'SINTESI: 70% S&P 500 + 30% sviluppati ex-USA')])
smallv = .6 * U('DFSVX') + .4 * U('DFISX').fillna(U('DFSVX'))
jp_syn = .60 * world + .20 * U('DFSVX') + .20 * U('DFISX').fillna(U('DFSVX'))
INST['JPGL'] = chain([(E('JPGL.DE'), 'JPGL (ETF reale)'), (jp_syn, 'SINTESI: 60% mondo + 40% small value (DFA)')])
INST['AVWS'] = chain([(E('AVWS.DE'), 'AVWS (ETF reale)'), (.6 * U('AVUV') + .4 * U('AVDV'), 'Avantis AVUV 60% + AVDV 40%'),
                      (smallv, 'DFA US Small Value 60% + Intl Small 40%')])
INST['XDEW'] = chain([(E('XDEW.DE'), 'XDEW (ETF reale)'), (U('RSP'), 'Invesco S&P 500 Equal Weight (RSP)'),
                      (.5 * spx + .5 * U('VEXMX'), 'SINTESI: 50% S&P 500 + 50% Extended Market')])
INST['PRAN'] = chain([(E('PRAM.DE'), 'PRAM (ETF reale)'), (U('EEM'), 'iShares MSCI EM (EEM)'), (U('VEIEX'), 'Vanguard EM Index (VEIEX)')])
ind = [(U('INDA'), 'iShares MSCI India (INDA)')]
if 'FLXI' in A and A['FLXI'].notna().sum() > 24: ind = [(eur(R['FLXI']), 'FLXI (ETF reale)')] + ind
if india_proxy is not None: ind.append((india_proxy, 'Sensex + dividendi 1,3%, convertito'))
ind.append((U('VEIEX'), 'Vanguard EM Index (VEIEX), prima del Sensex'))
INST['INDIA'] = chain(ind)
INST['VVSM'] = chain([(E('VVSM.DE'), 'VVSM (ETF reale)'), (U('SMH'), 'VanEck Semiconductor (SMH)'), (U('FSELX'), 'Fidelity Select Semicond. (FSELX)')])
INST['SGLD'] = chain([(E('SGLD.MI'), 'SGLD (ETC reale)'), (U('GLD'), 'SPDR Gold (GLD)'), (eur(gold_usd_r) + FEE(.004), 'Oro spot - 0,4% annuo')])
INST['DBMF'] = chain([(U('DBMF'), 'iMGP DBi Managed Futures (DBMF)'), (mf_eur, 'SINTESI: trend following 7 mercati')])
INST['XDWS'] = chain([(E('XDWS.DE'), 'XDWS (ETF reale)'), (U('XLP'), 'Consumer Staples Select (XLP)'), (U('FDFAX'), 'Fidelity Select Consumer Staples')])
whc = [(U('XLV'), 'Health Care Select (XLV)'), (U('VGHCX'), 'Vanguard Health Care (VGHCX)')]
INST['WHCA'] = chain(whc)
BENCH = {'S&P 500': INST['SXR8'][0], 'MSCI World (sintetico)': chain([(U('URTH'), 'URTH'), (world, 'sint')])[0]}

RR = pd.DataFrame({k: v[0] for k, v in INST.items()}).loc[START:END]
SRC = pd.DataFrame({k: v[1] for k, v in INST.items()}).loc[START:END]
miss = RR.isna().sum()
print('mesi', len(RR), RR.index[0].date(), RR.index[-1].date()); print('mancanti', miss[miss > 0].to_dict())
RR = RR.fillna(0)

# fasce di provenienza
FONTI = {}
for k in RR:
    s = SRC[k]; blocks = []; cur = None
    for d, v in s.items():
        if v != cur: blocks.append([v, d, d]); cur = v
        else: blocks[-1][2] = d
    FONTI[k] = [(b[0], b[1].strftime('%m/%Y'), b[2].strftime('%m/%Y')) for b in blocks]

# bontà delle sintesi sul periodo di sovrapposizione
def fit(real, proxy):
    m = real.notna() & proxy.notna()
    if m.sum() < 24: return None
    a, b = real[m], proxy[m]
    return dict(mesi=int(m.sum()), corr=float(a.corr(b)), te=float((a - b).std() * np.sqrt(12) * 100),
                diff=float(((1 + a).prod() ** (12 / m.sum()) - (1 + b).prod() ** (12 / m.sum())) * 100))
FIT = {'Quality: sintesi vs IS3Q reale': fit(E('IS3Q.DE'), qual_syn),
       'JPGL: sintesi vs JPGL reale': fit(E('JPGL.DE'), jp_syn),
       'XDEW: sintesi vs RSP reale': fit(U('RSP'), .5 * spx + .5 * U('VEXMX')),
       'AVWS: DFA vs Avantis': fit(.6 * U('AVUV') + .4 * U('AVDV'), smallv),
       'Managed fut.: sintesi vs DBMF reale': fit(U('DBMF'), mf_eur),
       'Managed fut.: sintesi vs KMLM reale': fit(U('KMLM'), mf_eur),
       'Oro: spot vs GLD': fit(U('GLD'), eur(gold_usd_r)),
       'Health Care: XLV vs VGHCX': fit(U('XLV'), U('VGHCX')),
       'India: Sensex conv. vs INDA': fit(U('INDA'), india_proxy) if india_proxy is not None else None,
       'EM: VEIEX vs EEM': fit(U('EEM'), U('VEIEX')),
       'Semicond.: FSELX vs SMH': fit(U('SMH'), U('FSELX'))}
FIT = {k: v for k, v in FIT.items() if v}
BR = pd.DataFrame(BENCH).loc[START:END].fillna(0)
pd.to_pickle(dict(RR=RR, BR=BR, FONTI=FONTI, FIT=FIT, MF_ASSETS=MF_ASSETS), '/tmp/ric30.pkl')
os.makedirs(B + 'results', exist_ok=True)
RR.to_csv(B + 'results/rendimenti_mensili_eur_1996.csv', float_format='%.6f')
for k, v in FIT.items(): print(k, {a: round(b, 2) for a, b in v.items()})
