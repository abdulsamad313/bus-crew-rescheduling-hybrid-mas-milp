"""Tables, statistics and summary4.json for revision 4.
Run as: python analysis4.py RESULTS_DIR
The main runs of revision 3 (base_*.csv) are kept for every method except HYB-PG, whose rows are replaced
by the revision-4 rerun (hpg_*.csv), which adds the relaxed bound; CG-DDS-F and CG-DDS-F-WS (cgf_*.csv)
are added to design A."""
import glob, os, json, sys, platform
import numpy as np, pandas as pd, scipy
from scipy.stats import wilcoxon, rankdata

R_DIR = globals().get('R_DIR') or (sys.argv[1] if len(sys.argv) > 1 else '.')
ORDER = ['CRSMAS-MR', 'P-MILP', 'HYB-S', 'HYB-PG', 'CG-DDS', 'CG-DDS-WS', 'CG-DDS-F', 'CG-DDS-F-WS']
TYPES = ['LATE', 'DELAY', 'UNV', 'ABS']
rng = np.random.default_rng(2026)


def load(prefix):
    fs = sorted(f for f in glob.glob(f'{R_DIR}/{prefix}_*.csv') if os.path.getsize(f) > 0)
    if not fs:
        return pd.DataFrame()
    d = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    d['scen'] = d.instance + '|' + d.design + '|' + d.etype + '|' + d.rho.astype(str) + '|' + d.seed.astype(str)
    d['rec'] = 100 * d.coverage_coverable
    for c in ('planned_cancelled', 'trips_moved'):
        d[c] = d[c].fillna(0)
    return d


df = load('base')
hpg = load('hpg')
_k = ['scen', 'method']
_old = df[df.method == 'HYB-PG'].set_index('scen')
_new = hpg.set_index('scen')
SAME_HPG = dict(n=int(len(_new)), same_trips=int((_new.covered == _old.covered.reindex(_new.index)).sum()),
                same_cert=int((_new.certified == _old.certified.reindex(_new.index)).sum()))
df = pd.concat([df[df.method != 'HYB-PG'], hpg], ignore_index=True)
cgf = load('cgf')
df = pd.concat([df, cgf], ignore_index=True)
A = df[df.design == 'mixed'].copy(); B = df[df.design == 'single'].copy()
ORD_B = [m for m in ORDER if m in B.method.unique()]
out = dict(n_scen_total=int(df.scen.nunique()), nA=int(A.scen.nunique()), nB=int(B.scen.nunique()),
           env=dict(python=platform.python_version(), scipy=scipy.__version__, numpy=np.__version__),
           n_runs=int(len(df)))
out['complete'] = {m: int((df.method == m).sum()) for m in ORDER}

ds = pd.read_csv(f'{R_DIR}/duty_stats.csv')
out['instances'] = ds.to_dict('records')
out['duty_idle_mean'] = float(ds.idle_pct.mean()); out['duty_idle_min'] = float(ds.idle_pct.min())
out['duty_idle_max'] = float(ds.idle_pct.max())
out['tight_dutycut'] = float((100 * (1 - ds.n_duties_tight / ds.n_duties)).mean())
if os.path.exists(f'{R_DIR}/lead.json'):
    out['lead'] = json.load(open(f'{R_DIR}/lead.json'))

scA = A.drop_duplicates('scen')
out['evA'] = dict(total=int(scA.k.sum()), LATE=int(scA.n_late.sum()), DELAY=int(scA.n_delay.sum()),
                  UNV=int(scA.n_unv.sum()), ABS=int(scA.n_abs.sum()))
out['uncA'] = float(scA.n_unc.mean()); out['recA'] = float(100 * scA.n_coverable.sum() / scA.n_unc.sum())
out['coverableA'] = int(scA.n_coverable.sum()); out['coverableB'] = int(B.drop_duplicates('scen').n_coverable.sum())


def agg(g):
    q = g.rec.quantile([0.25, 0.75]).values
    return pd.Series(dict(pooled=100 * g.covered.sum() / g.n_coverable.sum(), smean=g.rec.mean(),
                          q1=q[0], q3=q[1], trips=g.covered.sum(), coverable=g.n_coverable.sum(),
                          reserves=g.reserves.mean(), changed=g.drivers_changed.mean(),
                          moved=g.trips_moved.mean(), lost=g.planned_cancelled.sum(),
                          lost_scen=int((g.planned_cancelled > 0).sum()),
                          cpu=g.cpu.mean(), cpu_med=g.cpu.median(), cpu_p95=g.cpu.quantile(0.95), cpu_max=g.cpu.max(),
                          viol=int(g.violations.sum() + g.duplicates.sum()), n=len(g)))


def table(D, keys, order):
    t = D.groupby(keys + ['method']).apply(agg).reset_index()
    return t[t.method.isin(order)]


ov = A.groupby('method').apply(agg).reindex([m for m in ORDER if m in set(A.method)])
ov.to_csv(f'{R_DIR}/table_overall_A.csv')
out['overall'] = ov.round(4).to_dict('index')
ovB = B.groupby('method').apply(agg).reindex(ORD_B)
ovB.to_csv(f'{R_DIR}/table_overall_B.csv')
out['overall_B'] = ovB.round(4).to_dict('index')
hp = A[A.method == 'HYB-PG']
out['hyb'] = dict(cpu_par_mean=float(hp.cpu_parallel.mean()), cpu_par_max=float(hp.cpu_parallel.max()),
                  rounds=float(hp.rounds.mean()), rounds_max=int(hp.rounds.max()), bids=float(hp.n_bids.mean()),
                  cpu_max_inst=hp.loc[hp.cpu.idxmax(), 'instance'], cpu_max_rho=float(hp.loc[hp.cpu.idxmax(), 'rho']),
                  cpu_max_rounds=int(hp.loc[hp.cpu.idxmax(), 'rounds']))

t = table(A, ['source', 'rho'], ORDER); t.to_csv(f'{R_DIR}/table_source_level.csv', index=False)
out['by_src_rho'] = {f'{r.source}|{r.rho}|{r.method}': dict(pooled=r.pooled, smean=r.smean, cpu=r.cpu) for r in t.itertuples()}
A['size'] = pd.cut(A.n_legs, [0, 500, 1200, 10**6], right=False, labels=['small', 'medium', 'large'])
t = table(A, ['size'], ORDER); t.to_csv(f'{R_DIR}/table_size.csv', index=False)
out['by_size'] = {f'{r.size}|{r.method}': dict(pooled=r.pooled, smean=r.smean, cpu=r.cpu, cpu_max=r.cpu_max) for r in t.itertuples()}
t = table(B, ['source', 'etype'], ORD_B); t.to_csv(f'{R_DIR}/table_eventtype.csv', index=False)
out['by_type_B'] = {f'{r.source}|{r.etype}|{r.method}': dict(pooled=r.pooled, smean=r.smean) for r in t.itertuples()}
t = table(B, ['etype'], ORD_B)
out['by_type_B_all'] = {f'{r.etype}|{r.method}': dict(pooled=r.pooled, smean=r.smean) for r in t.itertuples()}
t = table(A, ['instance', 'source', 'n_legs'], ORDER); t.to_csv(f'{R_DIR}/table_instance.csv', index=False)
out['by_instance'] = {f'{r.instance}|{r.method}': dict(pooled=r.pooled, cpu=r.cpu, changed=r.changed) for r in t.itertuples()}
out['by_src'] = {f'{r.source}|{r.method}': dict(pooled=r.pooled) for r in table(A, ['source'], ORDER).itertuples()}

# ---------------------------------------------------------------- certificates (Section 4.4)
def cert(D):
    h = D[D.method == 'HYB-PG'].copy()
    c = h.certified == 1
    ub = pd.to_numeric(h.ub_legs, errors='coerce')
    uba0 = pd.to_numeric(h['ub_legs_any'], errors='coerce') if 'ub_legs_any' in h else pd.Series(np.nan, index=h.index)
    relax_trip = (~c) & (h.covered >= uba0)          # trip-count certificate from the relaxed bound only
    trip = (c & (h.covered >= ub)) | relax_trip
    obj = c & (pd.to_numeric(h.obj_opt, errors='coerce') == 1)
    viol = int((pd.to_numeric(h.bound_violation, errors='coerce') == 1).sum())
    none = ~(trip | obj)
    gaps = (ub - h.covered)[c & none]
    uba = pd.to_numeric(h.get('ub_legs_any', pd.Series(np.nan, index=h.index)), errors='coerce')
    return dict(n=int(len(h)), bound_available=int(c.sum()), trip=int(trip.sum()), obj=int(obj.sum()), relaxed_trip=int(relax_trip.sum()),
                both=int((trip & obj).sum()), trip_only=int((trip & ~obj & c).sum()), obj_only=int((obj & ~trip).sum()),
                either=int((trip | obj).sum()), none=int(none.sum()), no_bound=int((~c & none).sum()),
                gap_trips=[int(x) for x in gaps.dropna()], violations=viol,
                none_cases=[dict(instance=r.instance, etype=r.etype, rho=float(r.rho), seed=int(r.seed), covered=int(r.covered),
                                 coverable=int(r.n_coverable), ub=(None if pd.isna(u) else int(u)), rounds=int(r.rounds),
                                 bound=bool(r.certified == 1), ub_any=(None if pd.isna(ua) else int(ua)),
                                 gap_any=(None if pd.isna(ua) else int(min(ua, u if not pd.isna(u) else 10**9) - r.covered)),
                                 n_legs=int(r.n_legs))
                            for r, u, ua in zip(h[none].itertuples(), ub[none], uba[none])],
                relaxed_le_cert=int(((uba >= ub) | ub.isna() | uba.isna()).sum()))


out['cert_A'] = cert(A); out['cert_B'] = cert(B)
out['cert_by_inst'] = {i: cert(g)['either'] for i, g in A.groupby('instance')}
out['hyb_cpu'] = dict(med=float(hp.cpu.median()), p95=float(hp.cpu.quantile(0.95)), over10=int((hp.cpu > 10).sum()),
                      over30=int((hp.cpu > 30).sum()), over10_uncert=int(((hp.cpu > 10) & (hp.certified != 1)).sum()),
                      par_p95=float(hp.cpu_parallel.quantile(0.95)))

# ---------------------------------------------------------------- P-MILP
pv = A.pivot_table(index='scen', columns='method', values='covered')
pm = A[A.method == 'P-MILP'].set_index('scen')
trivial = pm.n_vars.isna()
opt = pm.index[(pm.milp_status == 0) & ~trivial]; to = pm.index[(pm.milp_status == 1)]
hA = A[A.method == 'HYB-PG'].set_index('scen')
hproven = (hA.certified == 1) & ((hA.covered >= pd.to_numeric(hA.ub_legs, errors='coerce')) | (pd.to_numeric(hA.obj_opt, errors='coerce') == 1))
d1 = pv.loc[opt, 'HYB-PG'] - pv.loc[opt, 'P-MILP']; d2 = pv.loc[to, 'HYB-PG'] - pv.loc[to, 'P-MILP']
out['pmilp'] = dict(optimal=int(len(opt)), timeout=int(len(to)), trivial=int(trivial.sum()),
                    timeout_large=int((pm.loc[to, 'n_legs'] >= 1200).sum()),
                    opt_eq=int((d1 == 0).sum()), opt_hyb_more=int((d1 > 0).sum()), opt_hyb_less=int((d1 < 0).sum()),
                    opt_more_proven=int(((d1 > 0) & hproven.reindex(d1.index)).sum()),
                    to_more=int((d2 > 0).sum()), to_eq=int((d2 == 0).sum()), to_less=int((d2 < 0).sum()),
                    to_mean_extra=float(d2.mean()) if len(d2) else 0.0,
                    repaired=int(pm.repaired.fillna(0).sum()), repaired_scen=int((pm.repaired.fillna(0) > 0).sum()),
                    hyb_less_any=int((pv['HYB-PG'] < pv['P-MILP']).sum()))

pvB = B.pivot_table(index='scen', columns='method', values='covered')
hB = B[B.method == 'HYB-PG'].set_index('scen')
lessB = pvB.index[pvB['P-MILP'] > pvB['HYB-PG']]
out['pmilp_B'] = dict(hyb_less=int(len(lessB)), max_diff=int((pvB['P-MILP'] - pvB['HYB-PG']).max()),
                      less_uncert=int((hB.loc[lessB, 'certified'] != 1).sum()),
                      timeout=int((B[B.method == 'P-MILP'].milp_status == 1).sum()))
# ---------------------------------------------------------------- recomposition versus insertion
nc = hA.n_coverable
bins = pd.cut(nc, [-1, 10, 30, 60, 10**6], labels=['1-10', '11-30', '31-60', '>60'])
for m in ('CG-DDS', 'CG-DDS-WS'):
    g = A[A.method == m].set_index('scen')
    d = pv['HYB-PG'] - pv[m]
    out[m] = dict(hyb_more=int((d > 0).sum()), equal=int((d == 0).sum()), cg_more=int((d < 0).sum()),
                  cg_more_moves=int(((d < 0) & (g.trips_moved.reindex(d.index) > 0)).sum()),
                  net_trips_hyb_minus_cg=int(d.sum()),
                  by_bin={str(b): dict(n=int((bins == b).sum()), diff=int(d[bins == b].sum()),
                                       cg_more=int((d[bins == b] < 0).sum()), hyb_more=int((d[bins == b] > 0).sum()))
                          for b in bins.cat.categories},
                  hyb_more_slow=int(((d > 0) & (g.cpu.reindex(d.index) >= 14)).sum()),
                  at_limit=int((g.cpu > 29).sum()), core=float(g.core_size.mean()), expanded=int((g.expansions > 0).sum()),
                  cols=float(g.n_bids.mean()), lost_scen=int((g.planned_cancelled > 0).sum()), lost=int(g.planned_cancelled.sum()),
                  moved_scen=int((g.trips_moved > 0).sum()))
    dB = B.pivot_table(index='scen', columns='method', values='covered')
    if m in dB:
        dd = dB['HYB-PG'] - dB[m]
        out[m]['B'] = dict(hyb_more=int((dd > 0).sum()), equal=int((dd == 0).sum()), cg_more=int((dd < 0).sum()), net=int(dd.sum()))
_dr = {'n_coverable': nc, 'diff_cg': pv['HYB-PG'] - pv['CG-DDS'], 'diff_cgws': pv['HYB-PG'] - pv['CG-DDS-WS'], 'source': hA.source}
if 'CG-DDS-F' in pv:
    _dr.update(diff_cgf=pv['HYB-PG'] - pv['CG-DDS-F'], diff_cgfws=pv['HYB-PG'] - pv['CG-DDS-F-WS'])
pd.DataFrame(_dr).to_csv(f'{R_DIR}/diff_recomposition.csv')

# ---------------------------------------------------------------- statistics over instances (Section 5.6)
def inst_pooled(D, m):
    g = D[D.method == m].groupby('instance')
    return 100 * g.covered.sum() / g.n_coverable.sum()


def boot_diff(D, a, b, B_=10000):
    g = D[D.method.isin([a, b])].groupby(['instance', 'method'])[['covered', 'n_coverable']].sum().unstack('method')
    cov_a, cov_b, n = g['covered'][a].values, g['covered'][b].values, g['n_coverable'][a].values
    est = 100 * (cov_a.sum() - cov_b.sum()) / n.sum()
    src = D.drop_duplicates('instance').set_index('instance').source.reindex(g.index).values
    parts = []
    for s_ in np.unique(src):            # stratified by data source: 13 BDSP and 8 Rapid KL instances per resample
        pos = np.where(src == s_)[0]
        parts.append(pos[rng.integers(0, len(pos), size=(B_, len(pos)))])
    idx = np.concatenate(parts, axis=1)
    bs = 100 * (cov_a[idx].sum(1) - cov_b[idx].sum(1)) / n[idx].sum(1)
    return float(est), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def rb(x):
    x = np.asarray(x, float); x = x[x != 0]
    if not len(x):
        return 0.0
    r = rankdata(np.abs(x)); return float((r[x > 0].sum() - r[x < 0].sum()) / r.sum())


def holm(p):
    p = np.asarray(p, float); o = np.argsort(p); m = len(p); adj = np.empty(m); cur = 0
    for r, i in enumerate(o):
        cur = max(cur, min(1, (m - r) * p[i])); adj[i] = cur
    return adj


stats = {}
for name, D, order in (('A', A, ORDER), ('B', B, ORD_B)):
    rows = []
    pvs = D.pivot_table(index='scen', columns='method', values='covered')
    pch = D.pivot_table(index='scen', columns='method', values='drivers_changed')
    for m in order:
        if m == 'HYB-PG' or m not in set(D.method):
            continue
        di = (inst_pooled(D, 'HYB-PG') - inst_pooled(D, m)).dropna()
        try:
            p = wilcoxon(di).pvalue if (di != 0).any() else 1.0
        except ValueError:
            p = 1.0
        est, lo, hi = boot_diff(D, 'HYB-PG', m)
        sd = pvs['HYB-PG'] - pvs[m]; sc = pch[m] - pch['HYB-PG']
        rows.append(dict(vs=m, diff=est, lo=lo, hi=hi, p=float(p), r=rb(di), inst_win=int((di > 0).sum()),
                         inst_tie=int((di == 0).sum()), inst_loss=int((di < 0).sum()),
                         win=int((sd > 0).sum()), tie=int((sd == 0).sum()), loss=int((sd < 0).sum()),
                         ch_fewer=int((sc > 0).sum()), ch_tie=int((sc == 0).sum()), ch_more=int((sc < 0).sum())))
    adj = holm([r['p'] for r in rows])
    for r, a in zip(rows, adj):
        r['p_holm'] = float(a)
    stats[name] = rows
    pd.DataFrame(rows).to_csv(f'{R_DIR}/table_stats_{name}.csv', index=False)
out['stats'] = stats

# ---------------------------------------------------------------- robustness experiments
def pooled(D):
    return float(100 * D.covered.sum() / D.n_coverable.sum()) if len(D) else float('nan')


extra = {}
cg = load('cgtl')
if len(cg):
    sub = A[(A.method == 'CG-DDS-WS') & A.scen.isin(cg.scen)]
    hsub = A[(A.method == 'HYB-PG') & A.scen.isin(cg.scen)]
    extra['cgtl'] = dict(n=int(cg.scen.nunique()), hyb=pooled(hsub), tl30=pooled(sub), tl30_cpu=float(sub.cpu.mean()),
                         **{v: dict(pooled=pooled(g), cpu=float(g.cpu.mean()), at_limit=int((g.cpu > float(v[2:]) - 1).sum()),
                                    lost=int(g.planned_cancelled.sum()))
                            for v, g in cg.groupby('variant')})
# robustness experiments (ii)-(vi) were run on a second machine together with their own reference runs
dv = load('devbase')
dvA = dv[dv.design == 'mixed'] if len(dv) else dv
dvB = dv[dv.design == 'single'] if len(dv) else dv
if len(dv):
    dh = dvA[dvA.method == 'HYB-PG']
    out['devbase_check'] = {m: dict(dev=pooled(dvA[dvA.method == m]), main=pooled(A[A.method == m]),
                                    same_trips=int((dvA[dvA.method == m].set_index('scen').covered
                                                    == A[A.method == m].set_index('scen').covered.reindex(dvA[dvA.method == m].scen)).sum()))
                            for m in ('CRSMAS-MR', 'HYB-S', 'HYB-PG')}
se = load('sens')
if len(se):
    c0 = cert(dvA)
    rows = {'base': dict(pooled=pooled(dh), cpu=float(dh.cpu.mean()), cpu_max=float(dh.cpu.max()),
                         cert=c0['either'], bound=c0['bound_available'], bids=float(dh.n_bids.mean()), rounds=float(dh.rounds.mean()),
                         violations=c0['violations'])}
    for v, g in se.groupby('variant'):
        c = cert(g)
        rows[v] = dict(pooled=pooled(g), cpu=float(g.cpu.mean()), cpu_max=float(g.cpu.max()), cert=c['either'],
                       bound=c['bound_available'], bids=float(g.n_bids.mean()), rounds=float(g.rounds.mean()),
                       violations=c['violations'])
    extra['sens'] = rows
rs = load('reserve')
if len(rs):
    rows = {}
    for m in ('CRSMAS-MR', 'HYB-PG'):
        g0 = dvA[dvA.method == m]
        rows[f'res2|{m}'] = dict(pooled=pooled(g0), reserves=float(g0.reserves.mean()), pool=float(g0.n_res.mean()))
        for v, g in rs[rs.method == m].groupby('variant'):
            rows[f'{v}|{m}'] = dict(pooled=pooled(g), reserves=float(g.reserves.mean()), pool=float(g.n_res.mean()))
    extra['reserve'] = rows
ti = load('tight')
if len(ti):
    extra['tight'] = {m: dict(base=pooled(dvA[dvA.method == m]), tight=pooled(ti[ti.method == m]),
                              coverable_base=int(dvA[dvA.method == m].n_coverable.sum()),
                              coverable_tight=int(ti[ti.method == m].n_coverable.sum()))
                      for m in ti.method.unique()}
tr = load('travel')
if len(tr):
    Ar = dvA[dvA.source == 'RapidKL']
    extra['travel'] = {f'base|{m}': pooled(Ar[Ar.method == m]) for m in ('CRSMAS-MR', 'HYB-PG')}
    for (v, m), g in tr.groupby(['variant', 'method']):
        extra['travel'][f'{v}|{m}'] = pooled(g)
av = load('avail')
if len(av):
    extra['avail'] = {}
    for (e, m), g in av.groupby(['etype', 'method']):
        extra['avail'][f'{e}|{m}'] = dict(avail=pooled(g), base=pooled(dvB[(dvB.etype == e) & (dvB.method == m)]))
    for m in av.method.unique():
        extra['avail'][f'ALL|{m}'] = dict(avail=pooled(av[av.method == m]), base=pooled(dvB[dvB.method == m]))
bu = load('budget')
if len(bu):    # revision 4: the budget experiment ran on the main machine, so it is compared with the main run
    g0 = A[A.method == 'HYB-PG'].set_index('scen'); g1 = bu.set_index('scen')
    dtr = (g0.covered - g1.covered.reindex(g0.index)).dropna()
    c1 = cert(bu)
    extra['budget'] = dict(pooled=pooled(bu), base=pooled(g0), cpu_max=float(bu.cpu.max()), cpu_mean=float(bu.cpu.mean()),
                           base_cpu_max=float(g0.cpu.max()), cert=c1['either'], base_cert=cert(A)['either'],
                           over10=int((bu.cpu > 10).sum()), cpu_p95=float(bu.cpu.quantile(0.95)),
                           scen_fewer=int((dtr > 0).sum()), trips_fewer=int(dtr.clip(lower=0).sum()), scen_more=int((dtr < 0).sum()),
                           base_over10=int((g0.cpu > 10).sum()))
out['extra'] = extra

# ---------------------------------------------------------------- revision-4 experiments
V4_EXTRA = []
v4 = dict(same_hpg=SAME_HPG)
# relaxed bounds for the uncertified scenarios, both designs
rel = []
for nmD, D in (('A', A), ('B', B)):
    c = out['cert_A' if nmD == 'A' else 'cert_B']
    cases = [dict(r, design=nmD) for r in c['none_cases']]
    pvD = D.pivot_table(index='scen', columns='method', values='covered')
    for r in cases:
        key = f"{r['instance']}|{'mixed' if nmD == 'A' else 'single'}|{'MIX' if nmD == 'A' else r['etype']}|{r['rho']}|{r['seed']}"
        r['pmilp'] = int(pvD.loc[key, 'P-MILP']) if key in pvD.index else None
        others = [m for m in pvD.columns if m not in ('HYB-PG',) and not m.startswith('CG')]
        r['best_other_ins'] = int(pvD.loc[key, others].max()) if key in pvD.index else None
    rel += cases
    g = [r['gap_any'] for r in cases if r['gap_any'] is not None]
    v4['relaxed_' + nmD] = dict(n=len(cases), with_gap=len(g), gap_max=int(max(g)) if g else 0,
                                gap_median=float(np.median(g)) if g else 0.0, gap_sum=int(sum(g)),
                                cov_sum=int(sum(r['coverable'] for r in cases)),
                                rec_sum=int(sum(r['covered'] for r in cases)),
                                better_known=int(sum(1 for r in cases if r['best_other_ins'] is not None and r['best_other_ins'] > r['covered'])),
                                relaxed_ge_cert=c['relaxed_le_cert'])
pd.DataFrame(rel).to_csv(f'{R_DIR}/table_uncertified.csv', index=False)
v4['uncertified'] = rel
# P-MILP time-outs where HYB-PG is certified
pmA = A[A.method == 'P-MILP'].set_index('scen')
to_ = pmA.index[pmA.milp_status == 1]
v4['pmilp_to_cert'] = int(hproven.reindex(to_).fillna(False).sum())
v4['pmilp_to_cert_short'] = int((pv.loc[to_, 'HYB-PG'] - pv.loc[to_, 'P-MILP'])[hproven.reindex(to_).fillna(False).values].sum())
# full-pricing recomposition (design A)
if 'CG-DDS-F' in A.method.unique():
    for m in ('CG-DDS-F', 'CG-DDS-F-WS'):
        g = A[A.method == m].set_index('scen')
        d = pv['HYB-PG'] - pv[m]
        rb_ = pd.to_numeric(g.rec_ub_core, errors='coerce')
        v4[m] = dict(hyb_more=int((d > 0).sum()), equal=int((d == 0).sum()), cg_more=int((d < 0).sum()),
                     net_trips_hyb_minus_cg=int(d.sum()),
                     by_bin={str(b): dict(n=int((bins == b).sum()), diff=int(d[bins == b].sum())) for b in bins.cat.categories},
                     cg_more_moves=int(((d < 0) & (g.trips_moved.reindex(d.index) > 0)).sum()),
                     conv=int(rb_.notna().sum()), conv_opt=int((rb_.notna() & (g.covered >= rb_)).sum()),
                     at_limit=int((g.cpu > 29).sum()), core=float(g.core_size.mean()))
        if m == 'CG-DDS-F-WS':
            v4[m]['cpu_rec'] = float((g.cpu - g.cpu_hybpg).mean()); v4[m]['cpu_rec_max'] = float((g.cpu - g.cpu_hybpg).max())
    dd = pv['CG-DDS-F'] - pv['CG-DDS']
    v4['f_vs_old'] = dict(more=int((dd > 0).sum()), equal=int((dd == 0).sum()), fewer=int((dd < 0).sum()), net=int(dd.sum()))
    dd = pv['CG-DDS-F-WS'] - pv['CG-DDS-WS']
    v4['fws_vs_ws'] = dict(more=int((dd > 0).sum()), equal=int((dd == 0).sum()), fewer=int((dd < 0).sum()), net=int(dd.sum()))
# attribution of the gain over negotiation
o_ = out['overall']
v4['attrib'] = dict(bundles=o_['HYB-S']['pooled'] - o_['CRSMAS-MR']['pooled'], prices=o_['HYB-PG']['pooled'] - o_['HYB-S']['pooled'],
                    trips_bundles=int(o_['HYB-S']['trips'] - o_['CRSMAS-MR']['trips']), trips_prices=int(o_['HYB-PG']['trips'] - o_['HYB-S']['trips']))
dps = pv['HYB-PG'] - pv['HYB-S']
v4['attrib'].update(ps_more=int((dps > 0).sum()), ps_fewer=int((dps < 0).sum()))
# readiness margin
de = load('delta')
if len(de):
    V4_EXTRA.append(de)
    rows = {}
    for m in ('CRSMAS-MR', 'HYB-S', 'HYB-PG'):
        g0 = A[A.method == m]
        rows[f'delta5|{m}'] = dict(pooled=pooled(g0), coverable=int(g0.n_coverable.sum()), unc=int(g0.n_unc.sum()), cert=cert(A)['either'] if m == 'HYB-PG' else None)
        for v_, g in de[de.method == m].groupby('variant'):
            rows[f'{v_}|{m}'] = dict(pooled=pooled(g), coverable=int(g.n_coverable.sum()), unc=int(g.n_unc.sum()),
                                     cert=cert(g)['either'] if m == 'HYB-PG' else None, n=int(len(g)))
    v4['delta'] = rows
# further seeds
sd = load('seeds')
if len(sd):
    V4_EXTRA.append(sd)
    rows = []
    for inst, g in sd.groupby('instance'):
        g0 = A[A.instance == inst]
        allg = pd.concat([g0[g0.method.isin(['CRSMAS-MR', 'HYB-S', 'HYB-PG'])], g])
        r = dict(instance=inst, n_legs=int(g.n_legs.iloc[0]), seeds=int(allg.drop_duplicates('scen').scen.nunique() / 4))
        for m in ('CRSMAS-MR', 'HYB-S', 'HYB-PG'):
            r[f'{m}|5'] = pooled(g0[g0.method == m]); r[f'{m}|20'] = pooled(allg[allg.method == m])
        # scenario-cluster bootstrap of HYB-PG minus CRSMAS-MR over the 80 scenarios
        p_ = allg.pivot_table(index='scen', columns='method', values='covered')
        nc_ = allg.drop_duplicates('scen').set_index('scen').n_coverable.reindex(p_.index).values
        a_, b_ = p_['HYB-PG'].values, p_['CRSMAS-MR'].values
        ix = rng.integers(0, len(nc_), size=(10000, len(nc_)))
        bs = 100 * (a_[ix].sum(1) - b_[ix].sum(1)) / nc_[ix].sum(1)
        r['d20'] = float(100 * (a_.sum() - b_.sum()) / nc_.sum()); r['d20_lo'] = float(np.percentile(bs, 2.5)); r['d20_hi'] = float(np.percentile(bs, 97.5))
        hh = allg[allg.method == 'HYB-PG']; r['cert20'] = cert(hh.assign(method='HYB-PG'))['either']; r['n20'] = int(len(hh))
        rows.append(r)
    v4['seeds'] = rows
# second instance of each BDSP size group
i2 = load('inst2')
if len(i2):
    V4_EXTRA.append(i2)
    ord2 = ['CRSMAS-MR', 'HYB-S', 'HYB-PG']
    ov2 = i2.groupby('method').apply(agg).reindex(ord2)
    ov2.to_csv(f'{R_DIR}/table_overall_inst2.csv')
    c2 = cert(i2)
    rows2 = []
    for m in ord2:
        if m == 'HYB-PG':
            continue
        di = (inst_pooled(i2, 'HYB-PG') - inst_pooled(i2, m)).dropna()
        try:
            p = wilcoxon(di).pvalue if (di != 0).any() else 1.0
        except ValueError:
            p = 1.0
        p2 = i2.pivot_table(index='scen', columns='method', values='covered'); sd_ = p2['HYB-PG'] - p2[m]
        rows2.append(dict(vs=m, diff=float(100 * (i2[i2.method == 'HYB-PG'].covered.sum() - i2[i2.method == m].covered.sum()) / i2[i2.method == m].n_coverable.sum()),
                          p=float(p), inst_win=int((di > 0).sum()), inst_tie=int((di == 0).sum()), inst_loss=int((di < 0).sum()),
                          win=int((sd_ > 0).sum()), tie=int((sd_ == 0).sum()), loss=int((sd_ < 0).sum())))
    for r_, a_ in zip(rows2, holm([r['p'] for r in rows2])):
        r_['p_holm'] = float(a_)
    first = A[(A.source == 'BDSP')]
    v4['inst2'] = dict(n=int(i2.scen.nunique()), overall=ov2.round(4).to_dict('index'), cert=c2['either'], bound=c2['bound_available'],
                       stats=rows2, first={m: pooled(first[first.method == m]) for m in ord2},
                       viol=int(i2.violations.sum() + i2.duplicates.sum()),
                       by_inst={f'{r.instance}|{r.method}': dict(pooled=r.pooled, n_legs=int(r.n_legs)) for r in table(i2, ['instance', 'n_legs'], ord2).itertuples()})
# Section 6.4: does CG-DDS gain on lateness by moving planned trips? (design B, Rapid KL, lateness)
bl = B[(B.source == 'RapidKL') & (B.etype == 'LATE')]
pl = bl.pivot_table(index='scen', columns='method', values='covered')
mv = bl[bl.method == 'CG-DDS'].set_index('scen').trips_moved.reindex(pl.index)
gain = pl['CG-DDS'] > pl['HYB-PG']
v4['late_moves'] = dict(n=int(len(pl)), cg_more=int(gain.sum()), cg_more_moved=int((gain & (mv > 0)).sum()),
                        extra_trips=int((pl['CG-DDS'] - pl['HYB-PG'])[gain].sum()), moved=int(mv[gain].sum()))
out['v4'] = v4

# max total change cost over every HYB-PG run in every experiment
cm = [pd.to_numeric(d.cmax, errors='coerce') for d in (df, dv, se, rs, ti, tr, av, bu) + tuple(V4_EXTRA) if len(d) and 'cmax' in d]
allc = pd.concat(cm).dropna()
out['cmax_max'] = float(allc.max()); out['n_runs_cmax'] = int(len(allc))

v = pd.read_csv(f'{R_DIR}/pricing_validation.csv')
out['valid'] = dict(scen=int(len(v)), calls=int(v.checked.sum()), mismatch=int(v.mismatch.sum()),
                    incomplete=int(v.incomplete.sum()), violations=int(v.bound_violation.fillna(0).sum()),
                    maxdiff='below 10⁻⁹')
json.dump(out, open(f'{R_DIR}/summary4.json', 'w'), indent=1, default=float)
print('scenarios', out['n_scen_total'], 'A', out['nA'], 'B', out['nB'], 'runs', out['complete'])
print(ov[['pooled', 'smean', 'reserves', 'changed', 'moved', 'lost', 'cpu', 'cpu_p95', 'cpu_max', 'viol']].round(2).to_string())
print('cert A', {k: v for k, v in out['cert_A'].items() if k not in ('none_cases', 'gap_trips')})
print('cert B', {k: v for k, v in out['cert_B'].items() if k not in ('none_cases', 'gap_trips')})
