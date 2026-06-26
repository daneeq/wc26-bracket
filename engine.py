"""Knockout propagation engine.

Fits one strength rating per team so that propagating the bracket reproduces
Opta's published reach-round probabilities (R16/QF/SF/Final). No external Power
Rankings needed - the match model is DERIVED to be consistent with Opta.

P(A beats B) = logistic(rating_A - rating_B).  Bracket propagation is analytic
per sampled R32 realisation (a binary-tree DP over winner distributions), so the
only randomness is the group->R32 draw, which we average over.

Run: python3 engine.py [n_brackets] [iters]
"""
import json, os, random, sys, math
from itertools import permutations
from collections import defaultdict

random.seed(42)
HERE = os.path.dirname(os.path.abspath(__file__))
GROUPS = list("ABCDEFGHIJKL")
pct = lambda s: float(str(s).replace("%", "").strip()) / 100.0


def load():
    sim = json.load(open(os.path.join(HERE, "data", "sim.json")))
    teams = {}
    for stage in sim["stages"]["stage"]:
        if stage.get("name") != "Group Stage":
            continue
        for div in stage["division"]:
            g = div["groupName"].replace("Group ", "").strip()
            if g not in GROUPS:
                continue
            for r in div["ranking"]:
                dist = {}
                for blk in r["overallPredictions"][0]["predictions"]["predicted"]:
                    if blk["typeId"] == "5":
                        for d in blk["distribution"]:
                            dist[int(d["value"])] = pct(d["probability"])
                teams[r["contestantId"]] = {
                    "id": r["contestantId"], "name": r["contestantName"],
                    "code": r.get("contestantCode", ""), "group": g,
                    "p1": dist.get(1, 0.0), "p2": dist.get(2, 0.0),
                    "p3": dist.get(3, 0.0), "p4": dist.get(4, 0.0),
                }
    R = {"16th Finals": "R16", "8th Finals": "QF", "Quarter-finals": "SF",
         "Semi-finals": "Final", "Final": "Win"}
    # note: "reach 16th Finals" (=in R32) -> winning it puts you in R16, etc.
    for stage in sim["stages"]["stage"]:
        nm = stage.get("name")
        if nm == "16th Finals":
            for c in stage["contestants"]["contestant"]:
                if c["id"] in teams:
                    for p in c["predictions"][0]["predicted"]:
                        if p["typeId"] == "1":
                            teams[c["id"]]["reach_R32"] = pct(p["value"])
        rn = {"8th Finals": "R16", "Quarter-finals": "QF", "Semi-finals": "SF",
              "Final": "Final"}.get(nm)
        if rn:
            for c in stage["contestants"]["contestant"]:
                if c["id"] in teams:
                    for p in c["predictions"][0]["predicted"]:
                        if p["typeId"] == "1":
                            teams[c["id"]].setdefault("opta", {})[rn] = pct(p["value"])
                        elif p["typeId"] == "2" and rn == "Final":
                            teams[c["id"]]["opta_win"] = pct(p["value"])
    for t in teams.values():
        t.setdefault("reach_R32", 0.0)
        t["t3"] = max(0.0, t["reach_R32"] - t["p1"] - t["p2"])
    return sim, teams


def sinkhorn(M, iters=200):
    n = len(M)
    M = [[max(x, 1e-12) for x in row] for row in M]
    for _ in range(iters):
        for i in range(n):
            s = sum(M[i]) or 1
            M[i] = [x / s for x in M[i]]
        for k in range(n):
            s = sum(M[i][k] for i in range(n)) or 1
            for i in range(n):
                M[i][k] /= s
    return M


def birkhoff(M):
    n = len(M); M = [row[:] for row in M]; out = []
    for _ in range(n * n):
        match = next((c for c in permutations(range(n))
                      if all(M[i][c[i]] > 1e-9 for i in range(n))), None)
        if match is None:
            break
        w = min(M[i][match[i]] for i in range(n))
        if w <= 1e-9:
            break
        for i in range(n):
            M[i][match[i]] -= w
        out.append((match, w))
    return out


def main():
    M = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ITERS = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    sim, teams = load()
    bmap = json.load(open(os.path.join(HERE, "data", "bracket_map.json")))
    alloc = bmap["third_place_allocation"]
    win_match = {k: int(v) for k, v in bmap["winner_third_slot_to_match"].items()}
    r32 = {int(k): v for k, v in bmap["r32"].items()}
    prog = {int(k): v for k, v in bmap["progression"].items()}
    parent = {}
    for pm, kids in prog.items():
        for k in kids:
            parent[k] = pm
    # chain of matches each R32 match flows through: [R32, R16, QF, SF, Final]
    chain_for = {}
    for m in range(73, 89):
        ch = [m]
        for _ in range(4):
            ch.append(parent[ch[-1]])
        chain_for[m] = ch  # [m32, m16, mqf, msf, 104]

    by_group = {g: [t for t in teams.values() if t["group"] == g] for g in GROUPS}
    group_rk = {}
    for g in GROUPS:
        ts = by_group[g]
        D = sinkhorn([[t["p1"], t["p2"], t["p3"], t["p4"]] for t in ts])
        entries, cum = [], 0.0
        for perm, w in birkhoff(D):
            cum += w
            ranking = [None] * len(ts)
            for i in range(len(ts)):
                ranking[perm[i]] = ts[i]
            third = ranking[2]
            c = min(1.0, third["t3"] / third["p3"]) if third["p3"] > 1e-9 else 0.0
            entries.append((ranking, cum, c))
        group_rk[g] = entries

    def sample_group(g):
        x = random.random() * group_rk[g][-1][1]
        for ranking, cum, c in group_rk[g]:
            if x <= cum:
                return ranking, c
        return group_rk[g][-1][0], group_rk[g][-1][2]

    # --- pre-sample M R32 brackets ---
    brackets = []
    while len(brackets) < M:
        first, second, third, contrib = {}, {}, {}, []
        for g in GROUPS:
            ranking, c = sample_group(g)
            first[g], second[g], third[g] = ranking[0], ranking[1], ranking[2]
            if random.random() < c:
                contrib.append(g)
        if len(contrib) != 8:
            continue
        assign = alloc["".join(sorted(contrib))]
        slot = {}
        for g in GROUPS:
            slot[f"W_{g}"] = first[g]["id"]
            slot[f"RU_{g}"] = second[g]["id"]
        for wg, tg in assign.items():
            slot[("3RD", win_match[wg])] = third[tg]["id"]
        bm, tmap = {}, {}
        for m, s in r32.items():
            a = slot[s["slot1"]] if isinstance(s["slot1"], str) else slot[("3RD", m)]
            b = slot[s["slot2"]] if isinstance(s["slot2"], str) else slot[("3RD", m)]
            bm[m] = (a, b)
            tmap[a] = m; tmap[b] = m
        brackets.append((bm, tmap))

    rating_teams = set()
    for bm, _ in brackets:
        for m in bm:
            rating_teams.update(bm[m])
    ratings = {t: 0.0 for t in rating_teams}

    def propagate(bm):
        wd = {}
        for m in range(73, 89):
            a, b = bm[m]
            pa = 1.0 / (1.0 + math.exp(ratings[b] - ratings[a]))
            wd[m] = {a: pa, b: 1 - pa}
        for m in (89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 104):
            d1, d2 = wd[prog[m][0]], wd[prog[m][1]]
            dm = defaultdict(float)
            for a, pa in d1.items():
                ra = ratings[a]
                for b, pb in d2.items():
                    w = 1.0 / (1.0 + math.exp(ratings[b] - ra))
                    dm[a] += pa * pb * w
                    dm[b] += pa * pb * (1 - w)
            wd[m] = dm
        return wd

    ROUNDS = ["R16", "QF", "SF", "Final"]
    clamp = lambda p: min(1 - 1e-4, max(1e-4, p))
    logit = lambda p: math.log(clamp(p) / (1 - clamp(p)))

    def model_reach():
        acc = defaultdict(lambda: [0.0] * 5)  # team -> [R16,QF,SF,Final,Win] sums
        for bm, tmap in brackets:
            wd = propagate(bm)
            for t, m32 in tmap.items():
                ch = chain_for[m32]
                for i in range(5):
                    acc[t][i] += wd[ch[i]].get(t, 0.0)
        return {t: [v / M for v in acc[t]] for t in acc}

    # --- fit ratings to Opta reach ---
    lr = 0.6
    for it in range(ITERS):
        mr = model_reach()
        tot = 0.0
        for t in rating_teams:
            o = teams[t].get("opta", {})
            err = sum(logit(o.get(rn, 0)) - logit(mr[t][i]) for i, rn in enumerate(ROUNDS))
            ratings[t] += lr * err / len(ROUNDS)
            tot += abs(err)
        if it % 10 == 0 or it == ITERS - 1:
            err_pp = sum(abs(mr[t][i] - teams[t].get("opta", {}).get(rn, 0))
                         for t in rating_teams for i, rn in enumerate(ROUNDS)) / (len(rating_teams) * 4)
            print(f"  iter {it:2d}: mean reach error {err_pp*100:.2f}pp")

    mr = model_reach()
    print("\nvalidation — our propagation vs Opta, by round (mean abs error):")
    for i, rn in enumerate(ROUNDS):
        e = sum(abs(mr[t][i] - teams[t].get("opta", {}).get(rn, 0)) for t in rating_teams) / len(rating_teams)
        print(f"   {rn:6}: {e*100:.2f}pp")
    print("\nour champion odds vs Opta title odds (top 8):")
    champ = sorted(rating_teams, key=lambda t: -mr[t][4])[:8]
    for t in champ:
        print(f"   {teams[t]['name']:16} ours {mr[t][4]*100:4.1f}%   Opta {teams[t].get('opta_win',0)*100:4.1f}%")

    # sibling match (the source of a team's opponent at each round)
    sib = {}
    for m in range(73, 103):
        if m in parent:
            kids = prog[parent[m]]
            sib[m] = kids[0] if kids[1] == m else kids[1]

    def path_to_glory(team_name):
        tid = next(t for t in teams if teams[t]["name"] == team_name)
        rounds = ["R16", "QF", "SF", "Final"]
        opp = [defaultdict(float) for _ in range(4)]  # opponent dist conditional on reaching
        denom = [0.0] * 4  # P(reach that round)
        for bm, tmap in brackets:
            if tid not in tmap:
                continue
            wd = propagate(bm)
            ch = chain_for[tmap[tid]]
            for i in range(4):  # R16..Final opponent = winner of sibling of chain[i]
                reach = wd[ch[i]].get(tid, 0.0)  # P(team in the match where it meets this opp)
                denom[i] += reach
                for x, px in wd[sib[ch[i]]].items():
                    opp[i][x] += reach * px
        print(f"\n{team_name} — path to the title (opponent at each round, if they get there):")
        for i, rn in enumerate(rounds):
            if denom[i] < 1e-9:
                continue
            top = sorted(((x, p / denom[i]) for x, p in opp[i].items()), key=lambda z: -z[1])[:3]
            reach_p = mr[tid][i] * 100
            line = ", ".join(f"{teams[x]['name']} {p*100:.0f}%" for x, p in top)
            print(f"   {rn:6} (reach {reach_p:4.1f}%): {line}")

    path_to_glory("England")
    path_to_glory("Argentina")

    # export fitted ratings (keyed by team code) for the view's client-side propagation
    out = {
        "generated_from": sim.get("lastUpdated"),
        "ratings": {teams[t]["code"]: round(ratings[t], 4) for t in rating_teams},
        "champion_mc": {teams[t]["code"]: round(mr[t][4], 4) for t in rating_teams},
    }
    json.dump(out, open(os.path.join(HERE, "data", "engine.json"), "w"), indent=2)
    print(f"\nwrote data/engine.json ({len(out['ratings'])} ratings)")


if __name__ == "__main__":
    main()
