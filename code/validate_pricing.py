"""Brute-force validation of the agent pricing search (Section 4.2).

For every scenario of designs A and B on the instances with fewer than 500 trips, every pricing call
made by HYB-PG is repeated by exhaustive enumeration: all subsets of the recoverable trips, in order of
start time, are generated with no pruning except that two trips of a bundle may not overlap in time, and
each subset is checked with the full rule set. The best reduced cost found by enumeration must equal the
one returned by the agent's branch-and-bound search whenever that search reports itself complete.

Usage: python3 validate_pricing.py OUT.csv [INSTANCE [DESIGN]]
"""
import sys, os, csv, time
import methods as M
import run3
from model import build_baseline
from disrupt import make_scenario, apply

ENUM_CAP = 3_000_000
SMALL = {'realistic_10_1', 'realistic_20_6', 'realistic_30_11', 'realistic_40_16', 'rapidkl_R4',
         'rapidkl_R2'}

orig = M._price_agent
log = {'calls': 0, 'checked': 0, 'skipped': 0, 'mismatch': 0, 'incomplete': 0, 'maxdiff': 0.0}


def brute(ctx, ai, pi, mu):
    a = ctx.agents[ai]
    cost = (M.W_RES if a['kind'] == 'RES' else M.W_REG) + mu
    L = sorted(ctx.coverable, key=lambda x: x['start'])
    w = [M.W_LEG - pi.get(l['id'], 0.0) for l in L]
    best = [0.0]; nodes = [0]

    def rec(start, S, val):
        for i in range(start, len(L)):
            if nodes[0] > ENUM_CAP:
                return
            l = L[i]
            if S and l['start'] < S[-1]['end']:
                continue
            T = S + [l]; nodes[0] += 1
            v = val + w[i]
            if ctx.can_take(a, T):
                best[0] = max(best[0], v - cost)
            rec(i + 1, T, v)
    rec(0, [], 0.0)
    return best[0], nodes[0] <= ENUM_CAP


def wrapped(ctx, ai, cand, pi, mu):
    Ts, rc, comp = orig(ctx, ai, cand, pi, mu)
    log['calls'] += 1
    if not comp:
        log['incomplete'] += 1
        return Ts, rc, comp
    rb, ok = brute(ctx, ai, pi, mu)
    if not ok:
        log['skipped'] += 1
        return Ts, rc, comp
    log['checked'] += 1
    d = abs(max(rc, 0.0) - max(rb, 0.0))
    log['maxdiff'] = max(log['maxdiff'], d)
    if d > 1e-6:
        log['mismatch'] += 1
        print('MISMATCH', ctx.inst['name'], ai, rc, rb, flush=True)
    return Ts, rc, comp


def main(out, only=None, design_only=None):
    M._price_agent = wrapped
    M.MILP_TL = 30.0
    rows = []
    for ii, (src, ref) in enumerate(run3.instance_list()):
        I = run3.load(src, ref, {})
        if I['name'] not in SMALL or (only and I['name'] != only):
            continue
        D = build_baseline(I)
        for design, ets, rhos, seeds in [('mixed', [None], run3.RHOS, run3.SEEDS),
                                         ('single', run3.TYPES, [run3.RHO_B], run3.SEEDS_B)]:
            if design_only and design != design_only:
                continue
            for et in ets:
                if os.environ.get('VAL_ET') and et != os.environ['VAL_ET']:
                    continue
                for rho in rhos:
                    for sd in seeds:
                        if os.environ.get('VAL_SEED') and str(sd) != os.environ['VAL_SEED']:
                            continue
                        before = dict(log)
                        k = max(1, round(rho * len(D)))
                        sc = make_scenario(I, D, k, seed=sd, force_type=et)
                        rem, unc, dis = apply(I, D, sc)
                        ctx = M.Ctx(I, D, rem, unc, dis, sc['t0'], max(1, round(0.02 * len(D))))
                        r = M.hybrid_pg(ctx, sc['events'])
                        rows.append(dict(instance=I['name'], design=design, etype=et or 'MIX', rho=rho, seed=sd,
                                         n_coverable=r['n_coverable'], covered=r['covered'], ub_legs=r['ub_legs'],
                                         bound_violation=r['bound_violation'],
                                         calls=log['calls'] - before['calls'],
                                         checked=log['checked'] - before['checked'],
                                         mismatch=log['mismatch'] - before['mismatch'],
                                         skipped=log['skipped'] - before['skipped'],
                                         incomplete=log['incomplete'] - before['incomplete']))
        print(time.strftime('%H:%M:%S'), I['name'], dict(log), flush=True)
    with open(out, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print('TOTAL', dict(log), 'scenarios', len(rows))


if __name__ == '__main__':
    main(sys.argv[1], *(sys.argv[2:4]))
