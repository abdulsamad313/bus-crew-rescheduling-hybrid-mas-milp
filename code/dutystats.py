"""Planned-duty statistics (Table 3) and lead times of recoverable trips (Section 5.5).
Usage: python dutystats.py RESULTS_DIR   (writes duty_stats.csv and lead.json)"""
import sys, json
import numpy as np, pandas as pd
import run3
from model import build_baseline, consolidate, duty_times, link_time
from disrupt import make_scenario, apply, READY

R = sys.argv[1] if len(sys.argv) > 1 else '.'
rows, lead = [], []
for src, ref in run3.instance_list():
    I = run3.load(src, ref, {})
    D = build_baseline(I)
    Dt = consolidate(I, D)
    d = I['dist']; dep = I['depot']
    spreads, idles = [], []
    for du in D:
        on, off = duty_times(I, du)
        sp = off - on
        drive = sum(l['end'] - l['start'] for l in du)
        busy = d[dep, du[0]['sp']] + d[du[-1]['ep'], dep] + I['sign_on'] + I['sign_off']
        busy += sum(link_time(I, du[i - 1], du[i]) for i in range(1, len(du)))
        spreads.append(sp); idles.append(max(0.0, sp - drive - busy) / sp)
    rows.append(dict(instance=I['name'], source=I['source'], n_legs=len(I['legs']), n_tours=len({l['tour'] for l in I['legs']}),
                     n_duties=len(D), n_duties_tight=len(Dt), spread_h=np.mean(spreads) / 60, idle_pct=100 * np.mean(idles)))
    for rho in run3.RHOS:
        for sd in run3.SEEDS:
            sc = make_scenario(I, D, max(1, round(rho * len(D))), seed=sd)
            rem, unc, dis = apply(I, D, sc)
            lead += [l['start'] - sc['t0'] for l in unc if l['start'] >= sc['t0'] + READY]
ds = pd.DataFrame(rows)
ds['o'] = ds.source.map({'BDSP': 0, 'RapidKL': 1})
ds.sort_values(['o', 'n_legs']).drop(columns='o').to_csv(f'{R}/duty_stats.csv', index=False)
lead = np.array(lead)
json.dump(dict(n=int(len(lead)), p15=float(100 * (lead <= 15).mean()), p30=float(100 * (lead <= 30).mean()),
               p60=float(100 * (lead <= 60).mean()), median=float(np.median(lead))), open(f'{R}/lead.json', 'w'))
print('written', f'{R}/duty_stats.csv', f'{R}/lead.json')
