"""Figures 1-5 of the revised paper, in plain matplotlib.
Usage: python figures4.py RESULTS_DIR      (reads base_*.csv, hpg_*.csv and diff_recomposition.csv, writes RESULTS_DIR/fig4/*.png)"""
import sys, os, glob
import numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
from matplotlib.ticker import FuncFormatter

R = sys.argv[1] if len(sys.argv) > 1 else '.'
OUT = os.path.join(R, 'fig4'); os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({'font.size': 9, 'axes.labelsize': 9, 'axes.titlesize': 9, 'legend.fontsize': 8, 'xtick.labelsize': 7,
                     'ytick.labelsize': 7, 'axes.spines.top': False, 'axes.spines.right': False, 'legend.frameon': False,
                     'axes.titlelocation': 'left', 'savefig.dpi': 400, 'savefig.bbox': 'tight', 'xtick.direction': 'out',
                     'ytick.direction': 'out'})
BLUE, DARK = '#1b4f9c', '#333333'
ORD = ['CRSMAS-MR', 'P-MILP', 'HYB-S', 'CG-DDS', 'CG-DDS-WS', 'HYB-PG']
COL = {'CRSMAS-MR': '#5a7486', 'P-MILP': '#a8835f', 'HYB-S': '#4f7553', 'CG-DDS': '#8a5555', 'CG-DDS-WS': '#8e85a3', 'HYB-PG': BLUE}
MK = {'CRSMAS-MR': 's', 'P-MILP': 'D', 'HYB-S': 'v', 'CG-DDS': '^', 'CG-DDS-WS': 'P', 'HYB-PG': 'o'}
fs, ts = 8, 7


def letter(ax, s, dx):
    ax.text(dx, 1.02, s, transform=ax.transAxes, fontweight='bold', fontsize=10, va='bottom')


# ---------------------------------------------------------------- Fig. 1 architecture (schematic)
fig, ax = plt.subplots(figsize=(7.2, 3.1)); ax.set_xlim(0, 100); ax.set_ylim(0, 44); ax.axis('off')
def box(x, y, w, h, text, fc='#e9edf3', ec='#7a8597'):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.4,rounding_size=1.2', fc=fc, ec=ec, lw=0.8))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=fs, color=DARK, linespacing=1.25)
def arrow(x0, y0, x1, y1, text=None, tx=None, ty=None):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle='-|>', mutation_scale=8, lw=0.9, color=DARK))
    if text:
        ax.text(tx, ty, text, ha='center', va='center', fontsize=fs, color=DARK)
ax.text(16, 42.5, 'Driver agents (one per driver)', ha='center', va='center', fontweight='bold')
for y, lab in [(29, 'Agent 1'), (16, 'Agent 2'), (1.5, 'Agent n')]:
    box(1, y, 30, 10, f'{lab}\nown duty and labour rules\npricing search (Algorithm 2)')
ax.text(16, 13.6, '⋮', ha='center', va='center', fontsize=12)
ax.text(80, 42.5, 'Coordinator (no duties, no rules)', ha='center', va='center', fontweight='bold')
box(66, 29, 28, 9, 'Restricted master problem\n(LP over current bids)', fc='#dbe6f5', ec=BLUE)
box(66, 16, 28, 9, 'Upper bound UB, Eq. (6)\nfrom prices and r$^*_k$', fc='#dbe6f5', ec=BLUE)
box(66, 3, 28, 9, 'Winner determination\n(MILP over all bids)', fc='#dbe6f5', ec=BLUE)
arrow(80, 28.5, 80, 25.6); arrow(80, 15.5, 80, 12.6)
ax.text(81.5, 27, 'each round', fontsize=ts, color='#555555', va='center')
ax.text(81.5, 14, 'at the end', fontsize=ts, color='#555555', va='center')
arrow(65.5, 35.5, 32.5, 35.5, 'prices π (trips), μ (drivers)', 49, 37.4)
arrow(32.5, 30.5, 65.5, 30.5, 'bids, r$^*_k$, completion flag', 49, 28.6)
arrow(32.5, 21.0, 65.5, 21.0, 'seed bids', 49, 19.2)
arrow(65.5, 6.0, 32.5, 6.0, 'accepted bundle', 49, 7.9)
fig.savefig(f'{OUT}/fig1_architecture.png'); plt.close(fig)

# ---------------------------------------------------------------- Fig. 2 bridging example (schematic, illustrative times)
fig, axes = plt.subplots(3, 1, figsize=(7.2, 2.75), sharex=True)
def trip(ax, s, e, lab, col, rec=False):
    ax.add_patch(Rectangle((s, -0.32), e - s, 0.64, fc='white' if rec else col, ec=col, lw=1.1, hatch='////' if rec else None))
    ax.text((s + e) / 2, 0, lab, ha='center', va='center', fontsize=fs, color=DARK if rec else 'white', fontweight='bold',
            bbox=dict(fc='white', ec='none', pad=0.6) if rec else None)
rows = [('a', 'Plan of driver k; disrupted driver’s trips i, m'), ('b', 'Bundle {i}: infeasible (R1 before j)'), ('c', 'Bundle {i, m}: feasible, stays on bus B')]
for ax, (L, title) in zip(axes, rows):
    ax.set_ylim(-0.75, 0.75); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(axis='x', bottom=False)
    ax.text(475, 0.62, title, ha='left', va='bottom', fontsize=fs, color=DARK)
    ax.text(468, 0.0, L, fontweight='bold', ha='right', va='center')
    trip(ax, 480, 520, 'A', '#8c96a8'); trip(ax, 560, 610, 'j (B)', BLUE); trip(ax, 615, 650, 'B', BLUE)
    if L == 'a':
        for s0, e0, lab in [(525, 540, 'i'), (542, 558, 'm')]:
            ax.add_patch(Rectangle((s0, -0.32), e0 - s0, 0.64, fc='white', ec='#9aa3b2', lw=0.9, ls='--'))
            ax.text((s0 + e0) / 2, 0, lab, ha='center', va='center', fontsize=fs, color='#555555')
    if L == 'b':
        trip(ax, 525, 540, 'i', BLUE, rec=True)
        ax.annotate('', xy=(560, -0.45), xytext=(540, -0.45), arrowprops=dict(arrowstyle='<->', lw=0.8, color='#c0392b'))
        ax.text(550, -0.62, 'needs 30 min, has 20', ha='center', va='center', fontsize=ts, color='#c0392b')
    if L == 'c':
        trip(ax, 525, 540, 'i', BLUE, rec=True); trip(ax, 542, 558, 'm', BLUE, rec=True)
axes[-1].set_xlim(462, 655)
tk = [480, 510, 540, 570, 600, 630]
axes[-1].set_xticks(tk); axes[-1].set_xticklabels([f'{t // 60:02d}:{t % 60:02d}' for t in tk])
axes[-1].spines['bottom'].set_visible(True); axes[-1].tick_params(axis='x', bottom=True)
axes[-1].set_xlabel('Time of day (illustrative)')
fig.subplots_adjust(hspace=0.25); fig.savefig(f'{OUT}/fig2_bridge.png'); plt.close(fig)

# ---------------------------------------------------------------- data
d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f'{R}/base_*.csv'))], ignore_index=True)
d = pd.concat([d[d.method != 'HYB-PG']] + [pd.read_csv(f) for f in sorted(glob.glob(f'{R}/hpg_*.csv'))], ignore_index=True)   # revision-4 HYB-PG rerun
A = d[d.design == 'mixed']
rng = np.random.default_rng(7)


def pooled_ci(g, B_=4000):
    t = g.groupby('instance')[['covered', 'n_coverable']].sum()
    c, n = t.covered.values, t.n_coverable.values
    idx = rng.integers(0, len(n), size=(B_, len(n)))
    bs = 100 * c[idx].sum(1) / n[idx].sum(1)
    return 100 * c.sum() / n.sum(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


# ---------------------------------------------------------------- Fig. 3 recovery by disruption level (pooled, bootstrap over instances)
W = 6.3
SRC = [('BDSP', 'BDSP benchmark (13 instances)'), ('RapidKL', 'Rapid Bus KL (8 instances)')]
lev = sorted(A.rho.unique())
fig, axes = plt.subplots(1, 2, figsize=(W, 2.8), sharey=True)
for ax, (s, title) in zip(axes, SRC):
    for j, m in enumerate(ORD):
        est = [pooled_ci(A[(A.source == s) & (A.method == m) & (A.rho == r)]) for r in lev]
        mu = np.array([e[0] for e in est])
        x = np.arange(len(lev)) + (j - 2.5) * 0.07
        ax.errorbar(x, mu, yerr=[mu - np.array([e[1] for e in est]), np.array([e[2] for e in est]) - mu], color=COL[m], marker=MK[m],
                    ms=4.5 if m == 'HYB-PG' else 3.5, lw=1.6 if m == 'HYB-PG' else 0.9, elinewidth=0.7, capsize=0, label=m,
                    zorder=3 if m == 'HYB-PG' else 2)
    ax.set_xticks(range(len(lev))); ax.set_xticklabels([f'{int(round(100 * r))}%' for r in lev])
    ax.set_xlabel('Drivers disrupted'); ax.set_title(title); ax.margins(x=0.06)
axes[0].set_ylabel('Recoverable trips recovered (%)')
axes[1].legend(loc='lower left', ncol=2, columnspacing=0.8, handletextpad=0.3)
letter(axes[0], 'a', -0.24); letter(axes[1], 'b', -0.08)
fig.tight_layout(); fig.savefig(f'{OUT}/fig3_recovery_level.png'); plt.close(fig)

# ---------------------------------------------------------------- Fig. 5 (file fig4_recomposition) per-scenario differences
dr = pd.read_csv(f'{R}/diff_recomposition.csv')
fig, axes = plt.subplots(1, 2, figsize=(W, 2.6), sharey=True)
for ax, (col, title) in zip(axes, [('diff_cgf', 'HYB-PG minus CG-DDS-F'), ('diff_cgfws', 'HYB-PG minus CG-DDS-F-WS')]):
    for s, mk, c in [('BDSP', 'o', BLUE), ('RapidKL', '^', '#8c96a8')]:
        g = dr[dr.source == s]
        ax.scatter(g.n_coverable.clip(lower=1), g[col] + rng.uniform(-0.15, 0.15, len(g)), s=9, marker=mk, color=c, alpha=0.7, lw=0,
                   label='BDSP' if s == 'BDSP' else 'Rapid KL')
    ax.axhline(0, color='0.5', lw=0.8, zorder=0)
    ax.set_xscale('log'); ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f'{v:g}'))
    ax.set_xlabel('Recoverable trips in scenario'); ax.set_title(title); ax.margins(0.04)
axes[0].set_ylabel('Difference in recovered trips')
axes[0].legend(loc='upper left', handletextpad=0.2)
axes[1].text(0.02, 0.95, '↑ higher = HYB-PG recovers more', transform=axes[1].transAxes, fontsize=fs, color='#6B6B6B', va='top')
letter(axes[0], 'a', -0.22); letter(axes[1], 'b', -0.08)
fig.tight_layout(); fig.savefig(f'{OUT}/fig4_recomposition.png'); plt.close(fig)

# ---------------------------------------------------------------- Fig. 4 (file fig5_time_size) time against instance size
fig, ax = plt.subplots(figsize=(4.2, 3.3))
for m in ORD:
    g = A[A.method == m].groupby(['instance', 'n_legs']).cpu.mean().reset_index().sort_values('n_legs')
    ax.plot(g.n_legs, g.cpu.clip(lower=1e-3), color=COL[m], marker=MK[m], ms=4.5 if m == 'HYB-PG' else 3.2, lw=0, label=m,
            zorder=3 if m == 'HYB-PG' else 2)
g = A[A.method == 'HYB-PG'].groupby(['instance', 'n_legs']).cpu.max().reset_index()
ax.plot(g.n_legs, g.cpu, ls='', marker='o', mfc='none', mec=BLUE, ms=4.5, label='HYB-PG, longest run')
ax.set_yscale('log'); ax.axhline(30, color='0.5', ls='--', lw=0.8)
ax.text(30, 36, '30-s limit', color='0.35', fontsize=ts, ha='left')
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f'{v:g}'))
ax.set_xlabel('Trips in instance'); ax.set_ylabel('Computation time (s)'); ax.margins(0.04)
fig.legend(*ax.get_legend_handles_labels(), loc='lower center', ncol=4, handletextpad=0.2, columnspacing=0.7, bbox_to_anchor=(0.5, 0.0))
fig.tight_layout(rect=(0, 0.13, 1, 1)); fig.savefig(f'{OUT}/fig5_time_size.png'); plt.close(fig)
print('figures written to', OUT)
