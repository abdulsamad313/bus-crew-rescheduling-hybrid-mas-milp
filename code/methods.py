"""Rescheduling methods compared in the paper.

  CRSMAS     Original CRSMAS (thesis, 2008): each event handled in its own window on a
             snapshot of the schedule, single round, nearest-match rule. Windows do not see
             each other's decisions, so double bookings (conflicts) can occur and are
             resolved afterwards by dropping later assignments.
  CRSMAS-MR  CRSMAS with the thesis' proposed modifications: shared crew 'Status' flag
             (sequential processing) and multiple matching rounds that split unmatched
             pieces into smaller parts (up to MAX_ROUNDS).
  MILP       Centralised leg-level MILP (HiGHS via scipy) with pairwise compatibility
             constraints and a driving-time capacity; break/span interactions involving
             three or more legs are not captured, so solutions are repaired afterwards.
  HYB        Proposed hybrid MAS + MILP: every available driver agent generates bids
             (bundles of uncovered legs it can feasibly take, checked against the full rule
             set locally); a coordinator solves a winner-determination set-packing MILP.
"""
import time
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import coo_matrix
from model import feasible, duty_times, link_time, MAX_DRIVE, bundle_status
import disrupt as DR

W_LEG, W_RES, W_REG = 1000.0, 10.0, 1.0
MAX_ROUNDS = 4
MILP_TL = 60.0


# --------------------------------------------------------------------------- context
class Ctx:
    def __init__(self, inst, duties, rem, unc, dis, t0, n_res, avail_events=None):
        """avail_events: events whose driver becomes available again after the event; that driver
        is then an agent that keeps its remaining trips and may take recoverable trips outside the
        unavailable window [t, t + dur + DR.READY)."""
        self.inst = inst; self.t0 = t0; self.unc = unc
        self.agents = []   # dict(kind, legs, on, block)
        for i, d in enumerate(rem):
            if i in dis or not duties[i]:
                continue
            on0 = duty_times(inst, duties[i])[0]
            self.agents.append(dict(kind='REG', idx=i, legs=list(d), on=min(on0, t0), block=None))
        for e in (avail_events or []):
            i = e['driver']
            on0 = duty_times(inst, duties[i])[0]
            self.agents.append(dict(kind='REG', idx=i, legs=list(rem[i]), on=min(on0, t0),
                                    block=(e['t'], e['t'] + e['dur'] + DR.READY)))
        for r in range(n_res):
            self.agents.append(dict(kind='RES', idx=-1 - r, legs=[], on=t0, block=None))
        # pieces: runs of uncovered legs of the same disrupted driver linked with zero link time
        by_drv = {}
        self.unc_ids = {l['id'] for l in unc}
        for i in dis:
            run = []
            for l in duties[i]:
                if l['id'] in self.unc_ids:
                    if run and link_time(inst, run[-1], l) == 0 and l['start'] - run[-1]['end'] < 30:
                        run.append(l)
                    else:
                        if run:
                            by_drv.setdefault(i, []).append(run)
                        run = [l]
                else:
                    if run:
                        by_drv.setdefault(i, []).append(run); run = []
            if run:
                by_drv.setdefault(i, []).append(run)
        self.pieces = sorted([p for v in by_drv.values() for p in v], key=lambda p: p[0]['start'])
        self.event_of = {}
        self.coverable = [l for l in unc if l['start'] >= t0 + DR.READY]

    def _blocked(self, a, l):
        b = a.get('block')
        return b is not None and l['start'] < b[1] and l['end'] > b[0]

    def can_take(self, a, S):
        if any(l['start'] < self.t0 + DR.READY or self._blocked(a, l) for l in S):
            return False
        return feasible(self.inst, sorted(a['legs'] + list(S), key=lambda x: x['start']), earliest_on=a['on'])

    def status(self, a, S):
        """(feasible, dead) for bundle S (ordered by start) added to agent a; see model.bundle_status."""
        l = S[-1]
        if l['start'] < self.t0 + DR.READY or self._blocked(a, l):
            return False, True
        return bundle_status(self.inst, sorted(a['legs'] + list(S), key=lambda x: x['start']),
                             l['start'], earliest_on=a['on'])

    def cand_ok(self, a, l):
        """Can trip l belong to some feasible bundle of agent a? False only if a violation exists
        that no added trip, earlier or later, can repair: overlap with a planned trip, R3 or R4."""
        if l['start'] < self.t0 + DR.READY or self._blocked(a, l):
            return False
        return not bundle_status(self.inst, sorted(a['legs'] + [l], key=lambda x: x['start']),
                                 -1e18, earliest_on=a['on'], any_insert=True)[1]

    def cands(self, a):
        if '_cands' not in a:
            a['_cands'] = sorted((l for l in self.coverable if self.cand_ok(a, l)), key=lambda x: x['start'])
        return a['_cands']

    def slack(self, a, P):
        prev = [l for l in a['legs'] if l['end'] <= P[0]['start']]
        if prev:
            p = prev[-1]
            return P[0]['start'] - (p['end'] + link_time(self.inst, p, P[0]))
        d = self.inst['dist']
        return P[0]['start'] - (max(a['on'], self.t0) + self.inst['sign_on'] + d[self.inst['depot'], P[0]['sp']])


def evaluate(ctx, assign, extra=None):
    """assign: dict agent_index -> list of legs added. Verifies feasibility and coverage."""
    covered = set(); res_used = 0; reg_changed = 0; viol = 0; dup = 0
    for ai, S in assign.items():
        if not S:
            continue
        a = ctx.agents[ai]
        if not ctx.can_take(a, S):
            viol += 1
        if a['kind'] == 'RES':
            res_used += 1
        else:
            reg_changed += 1
        for l in S:
            if l['id'] in covered:
                dup += 1
            covered.add(l['id'])
    n_unc = len(ctx.unc)
    out = dict(n_unc=n_unc, n_coverable=len(ctx.coverable), covered=len(covered),
               coverage=len(covered) / n_unc if n_unc else 1.0,
               coverage_coverable=len(covered) / len(ctx.coverable) if ctx.coverable else 1.0,
               reserves=res_used, drivers_changed=reg_changed, violations=viol, duplicates=dup)
    out.update(type_breakdown(ctx, covered))
    if extra:
        out.update(extra)
    return out


EVENT_TYPES = ('LATE', 'DELAY', 'UNV', 'ABS')


def type_breakdown(ctx, covered_ids):
    """Recoverable and recovered trips per event type (trip -> type of the event that uncovered it)."""
    lt = getattr(ctx, 'leg_type', {})
    out = {}
    for ty in EVENT_TYPES:
        cov_ids = [l['id'] for l in ctx.coverable if lt.get(l['id']) == ty]
        out[f'coverable_{ty}'] = len(cov_ids)
        out[f'covered_{ty}'] = sum(1 for i in cov_ids if i in covered_ids)
    return out


# --------------------------------------------------------------------------- CRSMAS
def _nearest_match(ctx, P, state, allowed=None):
    best = None
    for ai, a in enumerate(ctx.agents):
        if allowed is not None and ai not in allowed:
            continue
        S = state.get(ai, [])
        tmp = dict(a, legs=a['legs'] + S)
        if not ctx.can_take(tmp, P):
            continue
        s = ctx.slack(tmp, P)
        key = (0 if a['kind'] == 'REG' else 1, s)
        if best is None or key < best[0]:
            best = (key, ai)
    return None if best is None else best[1]


def crsmas(ctx, events):
    t = time.perf_counter()
    piece_event = {}
    for ei, e in enumerate(events):
        ids = set(e['legs'])
        for pi, P in enumerate(ctx.pieces):
            if P[0]['id'] in ids:
                piece_event[pi] = ei
    windows = []
    for ei in range(len(events)):
        state = {}   # each window starts from the same snapshot
        for pi, P in enumerate(ctx.pieces):
            if piece_event.get(pi) != ei:
                continue
            ai = _nearest_match(ctx, P, state)
            if ai is not None:
                state.setdefault(ai, []).extend(P)
        windows.append(state)
    # merge windows: conflicts arise when the same driver is booked by several windows
    final = {}; conflicts = 0
    for state in windows:
        for ai, S in state.items():
            cur = final.get(ai, [])
            if cur and not ctx.can_take(ctx.agents[ai], cur + S):
                conflicts += 1
                continue
            final[ai] = cur + S
    return evaluate(ctx, final, dict(conflicts=conflicts, cpu=time.perf_counter() - t))


def _mr_state(ctx):
    state = {}
    queue = [P for P in ctx.pieces]
    for rnd in range(MAX_ROUNDS):
        nxt = []
        for P in sorted(queue, key=lambda p: p[0]['start']):
            ai = _nearest_match(ctx, P, state)
            if ai is not None:
                state.setdefault(ai, []).extend(P)
            elif len(P) > 1:
                h = len(P) // 2
                nxt += [P[:h], P[h:]]
        queue = nxt
        if not queue:
            break
    return state


def crsmas_mr(ctx, events):
    t = time.perf_counter()
    state = _mr_state(ctx)
    return evaluate(ctx, state, dict(conflicts=0, cpu=time.perf_counter() - t))


# --------------------------------------------------------------------------- central MILP
def milp_central(ctx, events):
    t = time.perf_counter()
    L = ctx.coverable
    var = []                      # (agent, leg)
    for ai, a in enumerate(ctx.agents):
        for l in L:
            if ctx.can_take(a, [l]):
                var.append((ai, l))
    if not var:
        return evaluate(ctx, {}, dict(conflicts=0, cpu=time.perf_counter() - t, repaired=0))
    agents_used = sorted({ai for ai, _ in var})
    yidx = {ai: len(var) + k for k, ai in enumerate(agents_used)}
    nv = len(var) + len(agents_used)
    c = np.zeros(nv)
    for j, (ai, l) in enumerate(var):
        c[j] = -W_LEG
    for ai, k in yidx.items():
        c[k] = W_RES if ctx.agents[ai]['kind'] == 'RES' else W_REG
    rows, cols, vals, lb, ub = [], [], [], [], []
    r = 0
    # each leg at most once
    by_leg = {}
    for j, (ai, l) in enumerate(var):
        by_leg.setdefault(l['id'], []).append(j)
    for js in by_leg.values():
        for j in js:
            rows.append(r); cols.append(j); vals.append(1)
        lb.append(-np.inf); ub.append(1); r += 1
    by_ag = {}
    for j, (ai, l) in enumerate(var):
        by_ag.setdefault(ai, []).append(j)
    for ai, js in by_ag.items():
        a = ctx.agents[ai]
        drive_now = sum(l['end'] - l['start'] for l in a['legs'])
        # x <= y
        for j in js:
            rows += [r, r]; cols += [j, yidx[ai]]; vals += [1, -1]; lb.append(-np.inf); ub.append(0); r += 1
        # driving capacity
        for j in js:
            rows.append(r); cols.append(j); vals.append(var[j][1]['end'] - var[j][1]['start'])
        lb.append(-np.inf); ub.append(MAX_DRIVE - drive_now); r += 1
        # pairwise incompatibility
        for p in range(len(js)):
            for q in range(p + 1, len(js)):
                l1, l2 = var[js[p]][1], var[js[q]][1]
                if not ctx.can_take(a, [l1, l2]):
                    rows += [r, r]; cols += [js[p], js[q]]; vals += [1, 1]; lb.append(-np.inf); ub.append(1); r += 1
    A = coo_matrix((vals, (rows, cols)), shape=(r, nv)).tocsr()
    res = milp(c, constraints=LinearConstraint(A, lb, ub), integrality=np.ones(nv),
               bounds=Bounds(0, 1), options=dict(time_limit=MILP_TL, disp=False))
    x = np.round(res.x) if res.x is not None else np.zeros(nv)
    assign = {}
    for j, (ai, l) in enumerate(var):
        if x[j] > 0.5:
            assign.setdefault(ai, []).append(l)
    # repair: drop latest legs until each duty is feasible (triple interactions)
    repaired = 0
    for ai in list(assign):
        S = sorted(assign[ai], key=lambda x: x['start'])
        while S and not ctx.can_take(ctx.agents[ai], S):
            S.pop(); repaired += 1
        assign[ai] = S
    return evaluate(ctx, assign, dict(conflicts=0, cpu=time.perf_counter() - t, repaired=repaired,
                                      milp_status=int(res.status), n_vars=nv, n_cons=r))


# --------------------------------------------------------------------------- hybrid MAS + MILP
MAX_BUNDLE, MAX_BIDS, MAX_NODES = 8, 60, 4000


def agent_bids(ctx, a):
    """Each agent enumerates feasible bundles (DFS with monotone feasibility pruning)."""
    max_nodes = MAX_NODES * (5 if a['kind'] == 'RES' else 1)
    max_bids = MAX_BIDS * (3 if a['kind'] == 'RES' else 1)
    cand = ctx.cands(a)
    bids = []; nodes = [0]

    def dfs(start, S):
        if nodes[0] > max_nodes:
            return
        for i in range(start, len(cand)):
            l = cand[i]
            if S and l['start'] < S[-1]['end']:
                continue
            T = S + [l]
            nodes[0] += 1
            feas, dead = ctx.status(a, T)
            if dead:
                continue          # no extension of T can be feasible (model.bundle_status)
            if feas:
                bids.append(T)
            if len(T) < MAX_BUNDLE:
                dfs(i + 1, T)
    dfs(0, [])
    # keep the most valuable bids: larger bundles first, then same-bus continuity
    def score(T):
        same = sum(1 for i in range(1, len(T)) if T[i]['tour'] == T[i - 1]['tour'])
        return (len(T), same)
    bids.sort(key=score, reverse=True)
    singles = [T for T in bids if len(T) == 1]
    keep = bids[:max_bids]
    ids = {tuple(l['id'] for l in T) for T in keep}
    keep += [T for T in singles if (T[0]['id'],) not in ids]
    return keep


def hybrid(ctx, events):
    t = time.perf_counter()
    # negotiation round (CRSMAS-MR with status flags) gives each agent a seed bid
    seed = _mr_state(ctx)
    bids = [(ai, sorted(S, key=lambda x: x['start'])) for ai, S in seed.items() if S]
    agent_times = []
    for ai, a in enumerate(ctx.agents):
        ta = time.perf_counter()
        for T in agent_bids(ctx, a):
            bids.append((ai, T))
        agent_times.append(time.perf_counter() - ta)
    t_bid = time.perf_counter() - t
    if not bids:
        return evaluate(ctx, {}, dict(conflicts=0, cpu=time.perf_counter() - t, cpu_parallel=0, n_bids=0))
    nb = len(bids)
    c = np.zeros(nb)
    for j, (ai, T) in enumerate(bids):
        cost = W_RES if ctx.agents[ai]['kind'] == 'RES' else W_REG
        c[j] = -(W_LEG * len(T) - cost)
    rows, cols = [], []; r = 0
    leg_rows = {}; ag_rows = {}
    for j, (ai, T) in enumerate(bids):
        for l in T:
            if l['id'] not in leg_rows:
                leg_rows[l['id']] = r; r += 1
            rows.append(leg_rows[l['id']]); cols.append(j)
        if ai not in ag_rows:
            ag_rows[ai] = r; r += 1
        rows.append(ag_rows[ai]); cols.append(j)
    A = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(r, nb)).tocsr()
    tw = time.perf_counter()
    res = milp(c, constraints=LinearConstraint(A, -np.inf, 1), integrality=np.ones(nb),
               bounds=Bounds(0, 1), options=dict(time_limit=MILP_TL, disp=False))
    t_wdp = time.perf_counter() - tw
    x = np.round(res.x) if res.x is not None else np.zeros(nb)
    assign = {}
    for j, (ai, T) in enumerate(bids):
        if x[j] > 0.5:
            assign[ai] = list(T)
    return evaluate(ctx, assign, dict(conflicts=0, cpu=time.perf_counter() - t,
                                      cpu_parallel=max(agent_times) + t_wdp, t_bid=t_bid, t_wdp=t_wdp,
                                      n_bids=nb, milp_status=int(res.status)))


# ------------------------------------------------------- price-guided hybrid (column generation)
from scipy.optimize import linprog

CG_ROUNDS, PRICE_NODES, PRICE_KEEP = 25, 20000, 3
PRICE_BUDGET = None   # optional wall-clock budget (s) for the pricing rounds; None = no budget


def _wdp_matrix(ctx, bids):
    rows, cols = [], []; r = 0; leg_rows = {}; ag_rows = {}
    for j, (ai, T) in enumerate(bids):
        for l in T:
            if l['id'] not in leg_rows:
                leg_rows[l['id']] = r; r += 1
            rows.append(leg_rows[l['id']]); cols.append(j)
        if ai not in ag_rows:
            ag_rows[ai] = r; r += 1
        rows.append(ag_rows[ai]); cols.append(j)
    A = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(r, len(bids))).tocsr()
    c = np.array([-(W_LEG * len(T) - (W_RES if ctx.agents[ai]['kind'] == 'RES' else W_REG)) for ai, T in bids])
    return A, c, leg_rows, ag_rows


def _price_agent(ctx, ai, cand, pi, mu):
    """Agent best response to prices (pi, mu): up to PRICE_KEEP bundles with the largest reduced cost
    sum_l (W - pi_l) - c_a - mu_a, found by exact depth-first branch and bound over the agent's
    candidate trips in order of start time. Trips of zero or negative weight stay in the search,
    because they may be needed as a bridge (for example a trip on the same vehicle block that
    carries the driver to the next planned trip). A partial bundle is pruned only if it is dead
    (model.bundle_status) or if its value plus all remaining positive weights cannot beat the
    threshold. Returns (bundles with positive reduced cost, best reduced cost, search completed)."""
    a = ctx.agents[ai]
    cost = (W_RES if a['kind'] == 'RES' else W_REG) + mu
    w = [W_LEG - pi.get(l['id'], 0.0) for l in cand]
    suffix = np.concatenate([np.cumsum([max(0, x) for x in w][::-1])[::-1], [0.0]])
    best = []; nodes = [0]

    def dfs(start, S, val):
        for i in range(start, len(cand)):
            if nodes[0] > PRICE_NODES:
                return
            l = cand[i]
            if S and l['start'] < S[-1]['end']:
                continue
            nv = val + w[i]
            thr = best[-1][0] if len(best) >= PRICE_KEEP else cost + 1e-6
            if nv + suffix[i + 1] <= thr:
                continue
            T = S + [l]; nodes[0] += 1
            feas, dead = ctx.status(a, T)
            if dead:
                continue
            if feas and nv - cost > 1e-6:
                best.append((nv, T)); best.sort(key=lambda x: -x[0]); del best[PRICE_KEEP:]
            dfs(i + 1, T, nv)
    dfs(0, [], 0.0)
    complete = nodes[0] <= PRICE_NODES
    rc = (best[0][0] - cost) if best else 0.0   # none found and complete: r_a* <= 0
    if not complete:                            # valid over-estimate of r_a* (Eq. 9)
        rc = max(rc, relaxed_rc(ctx, ai, cand, pi, mu))
    return [T for _, T in best], rc, complete


def relaxed_rc(ctx, ai, cand, pi, mu):
    """Upper bound on the reduced cost r_a* that needs no search: the largest total weight
    sum_l max(0, W - pi_l) of candidate trips that do not overlap one another and whose total
    driving time fits within the agent's remaining driving time (R3), minus c_a + mu_a. Every
    feasible bundle satisfies both conditions, so the value is at least r_a*. Solved exactly as a
    weighted interval scheduling problem with a driving-time capacity (dynamic programming)."""
    a = ctx.agents[ai]
    cost = (W_RES if a['kind'] == 'RES' else W_REG) + mu
    cap = int(MAX_DRIVE - sum(l['end'] - l['start'] for l in a['legs']))
    items = [l for l in cand if W_LEG - pi.get(l['id'], 0.0) > 1e-9]
    if not items or cap <= 0:
        return -cost
    items = sorted(items, key=lambda l: l['end'])
    ends = [l['end'] for l in items]
    import bisect
    F = [np.zeros(cap + 1)]
    for j, l in enumerate(items):
        p = bisect.bisect_right(ends, l['start'], 0, j)   # items[0:p] end no later than l starts
        d = int(l['end'] - l['start']); wj = W_LEG - pi.get(l['id'], 0.0)
        take = np.full(cap + 1, -np.inf)
        if d <= cap:
            take[d:] = F[p][:cap + 1 - d] + wj
        F.append(np.maximum(F[-1], take))
    return float(F[-1][-1]) - cost


def hybrid_pg(ctx, events, static_bids=True):
    t = time.perf_counter()
    seed = _mr_state(ctx)
    bids = [(ai, sorted(S, key=lambda x: x['start'])) for ai, S in seed.items() if S]
    seen = {(ai, tuple(l['id'] for l in T)) for ai, T in bids}
    cands = {}
    t_par = 0.0
    tmax = 0.0
    for ai, a in enumerate(ctx.agents):
        ta = time.perf_counter()
        cands[ai] = ctx.cands(a)
        single = [l for l in cands[ai] if ctx.can_take(a, [l])]
        for l in single:
            key = (ai, (l['id'],))
            if key not in seen:
                seen.add(key); bids.append((ai, [l]))
        tmax = max(tmax, time.perf_counter() - ta)
    t_par += tmax
    if not bids:
        return evaluate(ctx, {}, dict(conflicts=0, cpu=time.perf_counter() - t, cpu_parallel=0, n_bids=0, rounds=0,
                                      bound=0.0, ub_legs=0, certified=1, obj_opt=1, bound_violation=0,
                                      ip_obj=0.0, cmax=0.0, bound_any=0.0, ub_legs_any=0, n_incomplete=0,
                                      _assign={}))
    rounds = 0
    bound = np.inf; bound_any = np.inf; n_incomplete = 0
    for rnd in range(CG_ROUNDS):
        A, c, leg_rows, ag_rows = _wdp_matrix(ctx, bids)
        tl = time.perf_counter()
        lp = linprog(c, A_ub=A, b_ub=np.ones(A.shape[0]), bounds=(0, 1), method='highs')
        t_par += time.perf_counter() - tl
        if lp.status != 0:
            break
        dual = -lp.ineqlin.marginals
        pi = {lid: dual[r] for lid, r in leg_rows.items()}
        new = 0; tmax = 0.0; extra = 0.0; cert = True
        for ai in range(len(ctx.agents)):
            if not cands[ai]:
                continue
            mu = dual[ag_rows[ai]] if ai in ag_rows else 0.0
            if PRICE_BUDGET is not None and time.perf_counter() - t > PRICE_BUDGET:
                # budget spent: this agent is not searched; its relaxed reduced cost keeps a valid bound
                cert = False; extra += max(0.0, relaxed_rc(ctx, ai, cands[ai], pi, mu)); n_incomplete += 1
                continue
            ta = time.perf_counter()
            Ts, rc, comp = _price_agent(ctx, ai, cands[ai], pi, mu)
            extra += max(0.0, rc); cert = cert and comp; n_incomplete += (not comp)
            for T in Ts:
                key = (ai, tuple(l['id'] for l in T))
                if key not in seen:
                    seen.add(key); bids.append((ai, T)); new += 1
            tmax = max(tmax, time.perf_counter() - ta)
        t_par += tmax
        rounds += 1
        # Eq. (7): (pi, mu + max(0, r)) is dual feasible for the full LP whenever r >= r*, so
        # sum(pi) + sum(mu) + sum(max(0, r)) bounds the optimum from above. With exact r* for all
        # agents this is the certified bound; with relaxed values for some agents it is still valid.
        bound_any = min(bound_any, float(dual.sum()) + extra)
        if cert:
            bound = min(bound, float(dual.sum()) + extra)
        if new == 0 or (PRICE_BUDGET is not None and time.perf_counter() - t > PRICE_BUDGET):
            break
    A, c, _, _ = _wdp_matrix(ctx, bids)
    tw = time.perf_counter()
    res = milp(c, constraints=LinearConstraint(A, -np.inf, 1), integrality=np.ones(len(bids)),
               bounds=Bounds(0, 1), options=dict(time_limit=MILP_TL, disp=False))
    t_wdp = time.perf_counter() - tw
    t_par += t_wdp
    x = np.round(res.x) if res.x is not None else np.zeros(len(bids))
    assign = {}
    for j, (ai, T) in enumerate(bids):
        if x[j] > 0.5:
            assign[ai] = list(T)
    ip_obj = float(-(c @ x))
    certified = int(np.isfinite(bound))
    # Any solution that recovers L trips has value >= W*L - min(W_RES*L, Cmax), where Cmax is the
    # total change cost if every agent changed. Hence L <= floor(UB/990) and L <= floor((UB+Cmax)/W).
    cmax = sum(W_RES if a['kind'] == 'RES' else W_REG for a in ctx.agents)
    if certified:
        ub_legs = min(len(ctx.coverable), int(np.floor(bound / (W_LEG - W_RES) + 1e-6)),
                      int(np.floor((bound + cmax) / W_LEG + 1e-6)))
        obj_opt = int(ip_obj >= bound - 1e-6)
        viol = int(ip_obj > bound + 1e-6)
        if viol:
            print('BOUND VIOLATION', ip_obj, bound, flush=True)
    else:
        ub_legs = ''; obj_opt = ''; viol = ''
    if np.isfinite(bound_any):
        ub_legs_any = min(len(ctx.coverable), int(np.floor(bound_any / (W_LEG - W_RES) + 1e-6)),
                          int(np.floor((bound_any + cmax) / W_LEG + 1e-6)))
        if ip_obj > bound_any + 1e-6:
            print('RELAXED BOUND VIOLATION', ip_obj, bound_any, flush=True); viol = 1
    else:
        ub_legs_any = ''
    return evaluate(ctx, assign, dict(conflicts=0, cpu=time.perf_counter() - t, cpu_parallel=t_par,
                                      n_bids=len(bids), rounds=rounds, t_wdp=t_wdp, milp_status=int(res.status),
                                      bound=bound if certified else '', ip_obj=ip_obj, ub_legs=ub_legs,
                                      certified=certified, obj_opt=obj_opt, bound_violation=viol, cmax=cmax,
                                      bound_any=bound_any if np.isfinite(bound_any) else '',
                                      ub_legs_any=ub_legs_any, n_incomplete=n_incomplete, _assign=assign))


# ------------------------------------------- literature baseline: CG with dynamic duty selection
CGD_TL, CGD_NODES, CGD_ROUNDS, CGD_KEEP, CGD_RC, CGD_CG_SHARE = 30.0, 20000, 25, 3, 50.0, 0.5
CGD_FULL = False   # True: price every task, including tasks of zero or negative dual (bridges)


def sel_cost(sel, core, free, unc_ids, ags):
    """Master objective of a selection of duties: W_LEG per trip left uncovered
    (recoverable or planned) plus the cost of each changed duty."""
    covered = {l['id'] for S in sel.values() for l in S}
    planned = {l['id'] for i in core for l in free[i]}
    z = W_LEG * (len(unc_ids - covered) + len(planned - covered))
    for i in core:
        if tuple(l['id'] for l in sel[i]) != tuple(l['id'] for l in free[i]):
            z += W_RES if ags[i]['kind'] == 'RES' else W_REG
    return z


def greedy_sel(core, free, unc, ok, ags):
    """Incumbent: keep all duties and insert recoverable trips one by one, in order of start time,
    into the duty that can take them (regular drivers before reserves, fewest added trips first)."""
    sel = {i: list(free[i]) for i in core}
    added = {i: 0 for i in core}
    for l in sorted(unc, key=lambda x: x['start']):
        best = None
        for i in core:
            S = sorted(sel[i] + [l], key=lambda x: x['start'])
            if ok(i, S):
                key = (0 if ags[i]['kind'] == 'REG' else 1, added[i] == 0, added[i])
                if best is None or key < best[0]:
                    best = (key, i, S)
        if best:
            sel[best[1]] = best[2]; added[best[1]] += 1
    return sel


def cg_dds(ctx, events, warm=None, tl=None, t_start=None, full=None):
    """Centralised column generation with dynamic duty selection, adapted from Huisman (2007) and
    Potthoff et al. (2010) to bus duties. Only the duties of a core set of drivers may change, but
    within the core a duty is recomposed completely after the decision epoch: planned trips may move
    between core drivers (swaps), and recoverable trips may be inserted. Master problem: set
    partitioning over trips of the core (a trip left uncovered costs W_LEG, planned trips included)
    with one duty per core driver; pricing per driver by depth-first branch and bound; integer
    solution by solving the master as a MILP over the generated duties (price and branch). The core
    starts from the reserves and the drivers best placed to take recoverable trips and is enlarged
    while recoverable trips stay uncovered and time remains. Time limit CGD_TL seconds in total."""
    t = time.perf_counter() if t_start is None else t_start
    TL = CGD_TL if tl is None else tl
    full = CGD_FULL if full is None else full
    lp_conv = None        # LP value of the last column generation phase that converged with complete pricing
    T0 = ctx.t0 + DR.READY
    ags = ctx.agents; n = len(ags)
    fixed = [[l for l in a['legs'] if l['start'] < T0] for a in ags]
    free = [[l for l in a['legs'] if l['start'] >= T0] for a in ags]
    base = [dict(a, legs=fixed[i]) for i, a in enumerate(ags)]
    unc = ctx.coverable
    unc_ids = {l['id'] for l in unc}
    srt = lambda S: sorted(S, key=lambda x: x['start'])
    ok = lambda i, S: ctx.can_take(base[i], srt(S))
    ccost = lambda i: W_RES if ags[i]['kind'] == 'RES' else W_REG
    ins = {i: [l for l in unc if ok(i, free[i] + [l])] for i in range(n)}
    swp = {i: {l['id'] for l in unc if ok(i, [l])} for i in range(n)}
    res_ids = [i for i in range(n) if ags[i]['kind'] == 'RES']
    reg = sorted((i for i in range(n) if ags[i]['kind'] == 'REG'),
                 key=lambda i: (-len(ins[i]), -len(swp[i])))
    reg = [i for i in reg if ins[i] or swp[i]]
    m0 = max(10, 2 * len(unc))
    core = list(res_ids) + reg[:m0]
    pool = reg[m0:]
    warm = {i: S for i, S in (warm or {}).items() if S}
    for i in warm:                       # drivers changed by the warm-start solution join the core
        if i not in core:
            core.append(i)
            if i in pool:
                pool.remove(i)
    cols = []; seen = set()

    def add_col(i, S):
        S = srt(S); key = (i, tuple(l['id'] for l in S))
        if key in seen:
            return False
        seen.add(key)
        orig = tuple(l['id'] for l in free[i]) == key[1]
        cols.append((i, S, 0.0 if orig else ccost(i)))
        return True

    def init_driver(i):
        add_col(i, free[i])
        for l in ins[i]:
            add_col(i, free[i] + [l])

    for i in core:
        init_driver(i)
    warm_sel = {i: srt(free[i] + list(warm.get(i, []))) for i in core}
    for i, S in warm.items():
        add_col(i, warm_sel[i])
    rounds = 0; expansions = 0; status = -1
    best_sel = dict(warm_sel) if warm else {i: free[i] for i in core}
    by_id = {l['id']: l for l in unc}

    def build():
        cs = set(core)
        tasks = {l['id']: l for l in unc}
        for i in core:
            for l in free[i]:
                tasks[l['id']] = l
        tid = {k: r for r, k in enumerate(tasks)}
        drow = {i: len(tid) + k for k, i in enumerate(core)}
        rows, cc, vals, cost = [], [], [], []
        idx = [j for j, (i, S, c) in enumerate(cols) if i in cs]
        for jj, j in enumerate(idx):
            i, S, c = cols[j]
            for l in S:
                rows.append(tid[l['id']]); cc.append(jj); vals.append(1.0)
            rows.append(drow[i]); cc.append(jj); vals.append(1.0)
            cost.append(c)
        nc = len(idx)
        for k, r in enumerate(tid.values()):          # slack: trip not covered
            rows.append(r); cc.append(nc + k); vals.append(1.0); cost.append(W_LEG)
        A = coo_matrix((vals, (rows, cc)), shape=(len(tid) + len(core), nc + len(tid))).tocsr()
        return A, np.array(cost), idx, tasks, tid, drow

    while True:
        # ---- column generation on the current core
        while rounds < CGD_ROUNDS and time.perf_counter() - t < CGD_CG_SHARE * TL:
            A, cost, idx, tasks, tid, drow = build()
            lp = linprog(cost, A_eq=A, b_eq=np.ones(A.shape[0]), bounds=(0, None), method='highs')
            if lp.status != 0:
                break
            y = lp.eqlin.marginals
            yt = {k: y[r] for k, r in tid.items()}
            cand_all = srt(tasks.values())
            new = 0; all_done = True
            for i in core:
                if time.perf_counter() - t > CGD_CG_SHARE * TL:
                    all_done = False
                    break
                yd = y[drow[i]]
                cand = cand_all if full else [l for l in cand_all if yt[l['id']] > 1e-9]
                w = [yt[l['id']] for l in cand]
                suffix = np.concatenate([np.cumsum([max(0.0, x) for x in w][::-1])[::-1], [0.0]])
                thr0 = ccost(i) - yd + 1e-6          # need sum(y) > c - y_d
                best = []; nodes = [0]
                orig = tuple(l['id'] for l in free[i])

                def dfs(start, S, val):
                    if nodes[0] > CGD_NODES:
                        return
                    for k in range(start, len(cand)):
                        l = cand[k]
                        if S and l['start'] < S[-1]['end']:
                            continue
                        nv = val + w[k]
                        thr = best[-1][0] if len(best) >= CGD_KEEP else thr0
                        if nv + suffix[k + 1] <= thr:
                            continue
                        T = S + [l]; nodes[0] += 1
                        feas, dead = ctx.status(base[i], T)
                        if dead:
                            continue
                        if feas and nv > thr0 and tuple(x['id'] for x in T) != orig:
                            best.append((nv, T)); best.sort(key=lambda z: -z[0]); del best[CGD_KEEP:]
                        dfs(k + 1, T, nv)
                dfs(0, [], 0.0)
                if nodes[0] > CGD_NODES:
                    all_done = False
                for _, T in best:
                    new += add_col(i, T)
            rounds += 1
            if new == 0:
                if full and all_done:
                    lp_conv = (float(lp.fun), list(core))
                break
        # ---- integer master over the generated duties (price and branch). As in the heuristic
        # integer phase of Potthoff et al. (2010), the master is restricted to duties whose LP
        # reduced cost is small, and a greedy insertion solution serves as incumbent.
        A, cost, idx, tasks, tid, drow = build()
        lp = linprog(cost, A_eq=A, b_eq=np.ones(A.shape[0]), bounds=(0, None), method='highs')
        nc = len(idx)
        keep = np.ones(len(cost), dtype=bool)
        if lp.status == 0:
            rc = cost - A.T @ lp.eqlin.marginals
            keep[:nc] = (rc[:nc] <= CGD_RC) | (cost[:nc] == 0)
        sub = np.where(keep)[0]
        tl = max(1.0, TL - (time.perf_counter() - t))
        res = milp(cost[sub], constraints=LinearConstraint(A[:, sub], 1, 1), integrality=np.ones(len(sub)),
                   bounds=Bounds(0, 1), options=dict(time_limit=tl, disp=False))
        status = int(res.status)
        cand_sols = [greedy_sel(core, free, unc, ok, ags)]
        if warm:
            cand_sols.append({i: warm_sel.get(i, free[i]) for i in core})
        if res.x is not None:
            x = np.zeros(len(cost)); x[sub] = np.round(res.x)
            sel = {}
            for jj, j in enumerate(idx):
                if x[jj] > 0.5:
                    sel[cols[j][0]] = cols[j][1]
            cand_sols.append({i: sel.get(i, free[i]) for i in core})
        cand_sols.append({i: best_sel.get(i, free[i]) for i in core})
        best_sel = min(cand_sols, key=lambda s: sel_cost(s, core, free, unc_ids, ags))
        covered_now = {l['id'] for S in best_sel.values() for l in S}
        left = [k for k in unc_ids if k not in covered_now]
        if not left or not pool or time.perf_counter() - t > CGD_CG_SHARE * TL:
            break
        # ---- dynamic duty selection: enlarge the core with drivers who could take a remaining trip
        lefts = set(left)
        pool.sort(key=lambda i: -len(swp[i] & lefts))
        add = [i for i in pool if swp[i] & lefts][:max(10, len(left))]
        if not add:
            break
        for i in add:
            pool.remove(i); core.append(i); init_driver(i); best_sel[i] = free[i]
        expansions += 1
    # ---- evaluate the recomposed duties
    covered = set(); viol = dup = 0; res_used = reg_changed = moved = 0
    for i in core:
        S = srt(best_sel[i])
        if not ok(i, S):
            viol += 1
        if tuple(l['id'] for l in S) != tuple(l['id'] for l in free[i]):
            if ags[i]['kind'] == 'RES':
                res_used += 1
            else:
                reg_changed += 1
        mine = {l['id'] for l in free[i]}
        moved += sum(1 for l in S if l['id'] not in mine and l['id'] not in unc_ids)
        for l in S:
            if l['id'] in covered:
                dup += 1
            covered.add(l['id'])
    planned = {l['id'] for i in core for l in free[i]}
    lost = len(planned - covered)
    cov_unc = covered & unc_ids
    n_cov = len(unc)
    out = dict(n_unc=len(ctx.unc), n_coverable=n_cov, covered=len(cov_unc) - lost,
               coverage=(len(cov_unc) - lost) / len(ctx.unc) if ctx.unc else 1.0,
               coverage_coverable=(len(cov_unc) - lost) / n_cov if n_cov else 1.0,
               reserves=res_used, drivers_changed=reg_changed, violations=viol, duplicates=dup,
               conflicts=0, cpu=time.perf_counter() - t, n_bids=len(cols), rounds=rounds,
               milp_status=status, core_size=len(core), expansions=expansions,
               planned_cancelled=lost, trips_moved=moved)
    # bound for recomposition restricted to the final core (only if column generation converged on
    # that core with complete pricing of every task): any integer selection has cost >= LP value,
    # and cost = W * (trips left uncovered) + change costs <= W * uncovered + C_core.
    rec_ub = ''
    if lp_conv is not None and set(lp_conv[1]) == set(core):
        c_core = sum(ccost(i) for i in core)
        rec_ub = len(unc) - int(np.ceil((lp_conv[0] - c_core) / W_LEG - 1e-6))
    out['rec_ub_core'] = rec_ub
    out.update(type_breakdown(ctx, cov_unc))
    return out


def cg_dds_ws(ctx, events, tl=None):
    """CG-DDS warm-started from the HYB-PG solution (revision 3); the time limit includes HYB-PG."""
    t = time.perf_counter()
    h = hybrid_pg(ctx, events)
    out = cg_dds(ctx, events, warm=h['_assign'], tl=tl, t_start=t)
    out['cpu'] = time.perf_counter() - t
    return out


def cg_dds_f(ctx, events, tl=None):
    return cg_dds(ctx, events, tl=tl, full=True)


def cg_dds_f_ws(ctx, events, tl=None):
    """CG-DDS-F warm-started from the HYB-PG solution. The time limit applies to the recomposition
    phase only, after HYB-PG; the reported time includes both."""
    t = time.perf_counter()
    h = hybrid_pg(ctx, events)
    t_h = time.perf_counter() - t
    out = cg_dds(ctx, events, warm=h['_assign'], tl=tl, full=True)
    out['cpu'] = time.perf_counter() - t
    out['cpu_hybpg'] = t_h
    return out


METHODS = {'CRSMAS-MR': crsmas_mr, 'P-MILP': milp_central, 'CG-DDS': cg_dds,
           'HYB-S': hybrid, 'HYB-PG': hybrid_pg, 'CG-DDS-WS': cg_dds_ws,
           'CG-DDS-F': cg_dds_f, 'CG-DDS-F-WS': cg_dds_f_ws}
