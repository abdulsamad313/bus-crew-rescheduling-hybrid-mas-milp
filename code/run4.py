"""Experiment runner for revision 4. Usage: python3 run4.py EXPERIMENT SHARD NSHARDS OUTCSV

New in revision 4
  hpg      HYB-PG rerun in designs A and B with the relaxed bound for incomplete pricing (bound_any)
  budget   HYB-PG with a 10-s pricing budget, design A, on the main machine
  delta    readiness margin 2, 10 and 15 min (base 5), design A, CRSMAS-MR, HYB-S, HYB-PG
  cgf      CG-DDS-F (prices every task) and CG-DDS-F-WS (warm-started; limit after HYB-PG), design A
  seeds    15 further seeds on four instances, design A, CRSMAS-MR, HYB-S, HYB-PG
  inst2    second BDSP instance of each size group, design A, CRSMAS-MR, HYB-S, HYB-PG
Experiments of revision 3 (base, cgtl, sens, reserve, avail, tight, travel, devbase) are unchanged.

Experiments
  base     Designs A (mixed, 420) and B (single type, 420); CRSMAS-MR, P-MILP, HYB-S, HYB-PG, CG-DDS;
           CG-DDS-WS (warm-started from HYB-PG) in design A
  cgtl     CG-DDS-WS with 60-s and 120-s limits, design A, 20% level, instances with >= 1200 trips
  sens     HYB-PG parameter sensitivity in design A: pricing nodes 5000/10000, bids per agent 1/5,
           rounds 10 (base: 20000 nodes, 3 bids, 25 rounds)
  budget   HYB-PG with a 10-s wall-clock budget for the pricing rounds, design A
  reserve  Reserve pool of 1%, 5% and 10% of planned duties (base 2%), design A, HYB-PG and CRSMAS-MR
  avail    Design B, lateness/delay/unavailability: the disrupted driver becomes available again
           after the event and may take recoverable trips (HYB-S, HYB-PG, CRSMAS-MR)
  tight    Planned duties tightened by the consolidation pass (model.consolidate), design A,
           CRSMAS-MR, HYB-S, HYB-PG
  travel   Rapid KL, design A, travel speed 15/25 km/h and change time 5/15 min, HYB-PG and CRSMAS-MR
  devbase  Reference runs for sens, reserve, avail, tight and travel on the machine that runs them:
           design A (CRSMAS-MR, HYB-S, HYB-PG) and design B lateness, delay, unavailability
"""
import sys, os, glob, csv, time
import methods as M
import disrupt as DR
from instances import load_bdsp, load_rapidkl
from model import build_baseline, consolidate
from disrupt import make_scenario, apply

M.MILP_TL = 30.0
M.CGD_TL = 30.0
RHOS = [0.02, 0.05, 0.10, 0.20]
SEEDS = [11, 22, 33, 44, 55]
SEEDS_B = [101, 202, 303, 404, 505]
RHO_B = 0.10
TYPES = ['LATE', 'DELAY', 'UNV', 'ABS']
RES_FRAC = 0.02

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
KEYS = ['n_unc', 'n_coverable', 'covered', 'coverage', 'coverage_coverable', 'reserves', 'drivers_changed',
        'violations', 'duplicates', 'conflicts', 'cpu', 'cpu_parallel', 'repaired', 'n_bids', 'rounds',
        'milp_status', 'n_vars', 'n_cons', 'bound', 'ip_obj', 'ub_legs', 'certified', 'obj_opt',
        'bound_violation', 'cmax', 'core_size', 'expansions', 'planned_cancelled', 'trips_moved',
        'bound_any', 'ub_legs_any', 'n_incomplete', 'rec_ub_core', 'cpu_hybpg'] + \
       [f'{a}_{t}' for t in TYPES for a in ('coverable', 'covered')]


SEEDS_X = [66, 77, 88, 99, 110, 121, 132, 143, 154, 165, 176, 187, 198, 209, 220]
SEED_INST = {'realistic_20_6', 'realistic_60_26', 'rapidkl_R1', 'rapidkl_R4'}


def instance_list(which=0):
    files = glob.glob(f'{BASE}/bdsp/collection/realistic_*.json')
    by_size = {}
    for f in files:
        sz = int(os.path.basename(f).split('_')[1])
        by_size.setdefault(sz, []).append(f)
    chosen = [sorted(v, key=lambda f: int(f.split('_')[-1][:-5]))[which] for _, v in sorted(by_size.items())]
    insts = [('BDSP', f) for f in chosen]
    if which == 0:
        insts += [('RapidKL', i) for i in range(8)]
    return insts


LARGE = {'realistic_150_51', 'realistic_200_56', 'realistic_250_61', 'rapidkl_R3', 'rapidkl_R8', 'rapidkl_R6'}


def variants(exp):
    """Yield (variant, inst_filter, design, etypes, rhos, seeds, methods, settings)."""
    A = ('mixed', ['MIX'], RHOS, SEEDS)
    B = ('single', TYPES, [RHO_B], SEEDS_B)
    if exp == 'base':
        yield ('base', None, *A, ['CRSMAS-MR', 'P-MILP', 'HYB-S', 'HYB-PG', 'CG-DDS', 'CG-DDS-WS'], {})
        yield ('base', None, *B, ['CRSMAS-MR', 'P-MILP', 'HYB-S', 'HYB-PG', 'CG-DDS'], {})
    elif exp == 'hpg':
        yield ('hpg', None, *A, ['HYB-PG'], {})
        yield ('hpg', None, *B, ['HYB-PG'], {})
    elif exp == 'delta':
        for d in (2, 10, 15):
            yield (f'delta{d}', None, *A, ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], dict(delta=d))
    elif exp == 'cgf':
        yield ('cgf', None, *A, ['CG-DDS-F', 'CG-DDS-F-WS'], {})
    elif exp == 'seeds':
        yield ('seeds', 'seeds', 'mixed', ['MIX'], RHOS, SEEDS_X, ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], {})
    elif exp == 'inst2':
        yield ('inst2', None, *A, ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], {})
    elif exp == 'devbase':
        # reference runs for the robustness experiments, made on the same machine as those experiments
        yield ('devbase', None, *A, ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], {})
        yield ('devbase', None, 'single', ['LATE', 'DELAY', 'UNV'], [RHO_B], SEEDS_B, ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], {})
    elif exp == 'cgtl':
        for tl in (60.0, 120.0):
            yield (f'tl{int(tl)}', 'large', 'mixed', ['MIX'], [0.20], SEEDS, ['CG-DDS-WS'], dict(cg_tl=tl))
    elif exp == 'sens':
        for nm, st in [('nodes5000', dict(nodes=5000)), ('nodes10000', dict(nodes=10000)),
                       ('keep1', dict(keep=1)), ('keep5', dict(keep=5)), ('rounds10', dict(rounds=10))]:
            yield (nm, None, *A, ['HYB-PG'], st)
    elif exp == 'budget':
        yield ('budget10', None, *A, ['HYB-PG'], dict(budget=10.0))
    elif exp == 'reserve':
        for f in (0.01, 0.05, 0.10):
            yield (f'res{int(f * 100)}', None, *A, ['CRSMAS-MR', 'HYB-PG'], dict(res=f))
    elif exp == 'avail':
        yield ('avail', None, 'single', ['LATE', 'DELAY', 'UNV'], [RHO_B], SEEDS_B,
               ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], dict(avail=True))
    elif exp == 'tight':
        yield ('tight', None, *A, ['CRSMAS-MR', 'HYB-S', 'HYB-PG'], dict(tight=True))
    elif exp == 'travel':
        for nm, st in [('v15', dict(speed=15.0)), ('v25', dict(speed=25.0)),
                       ('c5', dict(change=5)), ('c15', dict(change=15))]:
            yield (nm, 'rapidkl', *A, ['CRSMAS-MR', 'HYB-PG'], st)


def jobs(exp):
    out = []
    for ii, (src, ref) in enumerate(instance_list(1 if exp == 'inst2' else 0)):
        for var, filt, design, ets, rhos, seeds, meths, st in variants(exp):
            if filt == 'rapidkl' and src != 'RapidKL':
                continue
            for et in ets:
                for rho in rhos:
                    for sd in seeds:
                        out.append((ii, src, ref, var, filt, design, et, rho, sd, tuple(meths), st))
    return out


_rk = {}


def load(src, ref, st):
    if src == 'BDSP':
        return load_bdsp(ref)
    key = (st.get('speed', 20.0), st.get('change', 10))
    if key not in _rk:
        _rk[key] = load_rapidkl(f'{BASE}/gtfs', speed_kmh=key[0], change=key[1])
    return _rk[key][ref]


def main(exp, shard, nsh, out):
    jl = jobs(exp)[shard::nsh]
    done = set()
    # rows already written by this shard, or by any file matching $DONE_GLOB (used when a shard is split)
    for fn in sorted(set([out] + glob.glob(os.environ.get('DONE_GLOB', '').replace('{exp}', exp)))):
        if os.path.exists(fn) and fn:
            for r in csv.DictReader(open(fn)):
                done.add((r['variant'], r['instance'], r['design'], r['etype'], r['rho'], r['seed'], r['method']))
    fh = open(out, 'a', newline='')
    w = None
    cache = {}
    for ii, src, ref, var, filt, design, ety, rho, sd, meths, st in jl:
        nm = os.path.basename(ref)[:-5] if src == 'BDSP' else f'rapidkl_R{ref + 1}'
        if all((var, nm, design, ety, str(rho), str(sd), m) in done for m in meths):
            continue                      # finished: skip without loading the instance
        if filt == 'large' and nm not in LARGE:
            continue
        if filt == 'seeds' and nm not in SEED_INST:
            continue
        ck = (ii, st.get('speed'), st.get('change'), bool(st.get('tight')))
        if ck not in cache:
            cache.clear()
            I = load(src, ref, st)
            D = build_baseline(I)
            if st.get('tight'):
                D = consolidate(I, D)
            cache[ck] = (I, D)
        I, D = cache[ck]
        DR.READY = st.get('delta', 5)
        if filt == 'large' and I['name'] not in LARGE:
            continue
        k = max(1, round(rho * len(D)))
        sc = make_scenario(I, D, k, seed=sd, force_type=None if design == 'mixed' else ety)
        rem, unc, dis = apply(I, D, sc)
        types = [e['type'] for e in sc['events']]
        leg_type = {lid: e['type'] for e in sc['events'] for lid in e['legs']}
        av = [e for e in sc['events'] if e['type'] != 'ABS'] if st.get('avail') else None
        nres = max(1, round(st.get('res', RES_FRAC) * len(D)))
        for mname in meths:
            if (var, I['name'], design, ety, str(rho), str(sd), mname) in done:
                continue
            M.PRICE_NODES = st.get('nodes', 20000)
            M.PRICE_KEEP = st.get('keep', 3)
            M.CG_ROUNDS = st.get('rounds', 25)
            M.PRICE_BUDGET = st.get('budget')
            ctx = M.Ctx(I, D, rem, unc, dis, sc['t0'], nres, avail_events=av)
            ctx.leg_type = leg_type
            f = M.METHODS[mname]
            if mname in ('CG-DDS-WS', 'CG-DDS-F-WS') and 'cg_tl' in st:
                r = f(ctx, sc['events'], tl=st['cg_tl'])
            else:
                r = f(ctx, sc['events'])
            row = dict(exp=exp, variant=var, instance=I['name'], source=I['source'], n_legs=len(I['legs']),
                       n_tours=len({l['tour'] for l in I['legs']}), n_duties=len(D), n_res=nres,
                       design=design, etype=ety, rho=rho, seed=sd, k=len(sc['events']),
                       n_late=types.count('LATE'), n_delay=types.count('DELAY'), n_unv=types.count('UNV'),
                       n_abs=types.count('ABS'), n_agents=len(ctx.agents), method=mname)
            for key in KEYS:
                row[key] = r.get(key, '')
            if w is None:
                w = csv.DictWriter(fh, fieldnames=list(row.keys()))
                if fh.tell() == 0:
                    w.writeheader()
            w.writerow(row); fh.flush()
        print(time.strftime('%H:%M:%S'), exp, var, I['name'], design, ety, rho, sd, flush=True)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
