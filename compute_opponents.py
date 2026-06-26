"""Compute each team's Round-of-32 opponent distribution.

Inputs:
  data/sim.json          - Opta feed: per-team finishing-position distribution,
                           per-round reach probability, title odds
  data/bracket_map.json  - fixed R32 slots + 495-combination 3rd-place allocation
                           (FIFA Annex C, verified row-for-row)

Method: Monte Carlo, calibrated to Opta's published numbers. We DON'T re-simulate
matches (that needs scorelines and the full FIFA tiebreaker cascade incl.
head-to-head, neither of which is exposed). Instead each sample draws a group
ranking that reproduces Opta's finishing-position marginals exactly (Sinkhorn +
Birkhoff-von Neumann), and a set of exactly-8 qualifying thirds whose per-team
rate matches Opta's reach (conditional Bernoulli). Opta has already applied the
real ranking rules, so eliminated teams (e.g. Türkiye, 0%) stay out by
construction. The fixed FIFA allocation then resolves the bracket.

Validation: MC per-team reach-R32 vs Opta's published reach-R32 (target < 1pp).

Run: python3 compute_opponents.py [n_samples]
"""
import json, os, random, sys
from collections import defaultdict
from itertools import permutations

random.seed(42)
HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.join(HERE, "data", "sim.json")
BMAP = os.path.join(HERE, "data", "bracket_map.json")
OUT = os.path.join(HERE, "data", "r32_opponents.json")
GROUPS = list("ABCDEFGHIJKL")


def pct(s):
    return float(str(s).replace("%", "").strip()) / 100.0


def load():
    sim = json.load(open(SIM))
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
                    "p3": dist.get(3, 0.0), "p4": dist.get(4, 0.0), "reach_opta": 0.0,
                }
    ROUND = {"16th Finals": "R32", "8th Finals": "R16", "Quarter-finals": "QF",
             "Semi-finals": "SF", "Final": "Final"}
    for stage in sim["stages"]["stage"]:
        rn = ROUND.get(stage.get("name"))
        if not rn:
            continue
        for c in stage["contestants"]["contestant"]:
            if c["id"] not in teams:
                continue
            for p in c["predictions"][0]["predicted"]:
                if p["typeId"] == "1":
                    teams[c["id"]].setdefault("reach", {})[rn] = pct(p["value"])
                elif p["typeId"] == "2" and rn == "Final":
                    teams[c["id"]]["win"] = pct(p["value"])
    for t in teams.values():
        t["reach_opta"] = t.get("reach", {}).get("R32", 0.0)
        t["t3"] = max(0.0, t["reach_opta"] - t["p1"] - t["p2"])
        r = t.get("reach", {})
        t["strength"] = (1000 * t.get("win", 0) + 8 * r.get("Final", 0) + 4 * r.get("SF", 0)
                         + 2 * r.get("QF", 0) + r.get("R16", 0))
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
    n = len(M)
    M = [row[:] for row in M]
    out = []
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
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
    sim, teams = load()
    bmap = json.load(open(BMAP))
    alloc = bmap["third_place_allocation"]
    win_match = {k: int(v) for k, v in bmap["winner_third_slot_to_match"].items()}
    r32 = {int(k): v for k, v in bmap["r32"].items()}
    by_group = {g: [t for t in teams.values() if t["group"] == g] for g in GROUPS}

    # per-group ranking mixture (reproduces finishing-position marginals exactly)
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

    opp = defaultdict(lambda: defaultdict(int))
    role = defaultdict(lambda: [0, 0, 0])
    reach_cnt = defaultdict(int)
    slotocc = defaultdict(lambda: defaultdict(int))
    accepted = trials = 0
    while accepted < n:
        trials += 1
        first, second, third, contrib = {}, {}, {}, []
        for g in GROUPS:
            ranking, c = sample_group(g)
            first[g], second[g], third[g] = ranking[0], ranking[1], ranking[2]
            if random.random() < c:
                contrib.append(g)
        if len(contrib) != 8:
            continue
        accepted += 1
        assign = alloc["".join(sorted(contrib))]
        slot = {}
        for g in GROUPS:
            slot[f"W_{g}"] = first[g]
            slot[f"RU_{g}"] = second[g]
        for wg, tg in assign.items():
            slot[("3RD", win_match[wg])] = third[tg]
        for m, slots in r32.items():
            a = slot[slots["slot1"]] if isinstance(slots["slot1"], str) else slot[("3RD", m)]
            b = slot[slots["slot2"]] if isinstance(slots["slot2"], str) else slot[("3RD", m)]
            opp[a["id"]][b["id"]] += 1; opp[b["id"]][a["id"]] += 1
            reach_cnt[a["id"]] += 1; reach_cnt[b["id"]] += 1
            slotocc[(m, 1)][a["id"]] += 1; slotocc[(m, 2)][b["id"]] += 1
        for g in GROUPS:
            role[first[g]["id"]][0] += 1
            role[second[g]["id"]][1] += 1
        for g in contrib:
            role[third[g]["id"]][2] += 1

    out = {"generated_from": sim.get("lastUpdated"), "n_samples": n, "teams": {}}
    errs = []
    for tid, t in teams.items():
        reach_mc = reach_cnt[tid] / n
        errs.append(abs(reach_mc - t["reach_opta"]))
        opps = sorted(({"id": oid, "name": teams[oid]["name"], "prob": c / reach_cnt[tid]}
                       for oid, c in opp[tid].items()), key=lambda d: -d["prob"]) if reach_cnt[tid] else []
        r = role[tid]
        out["teams"][tid] = {
            "name": t["name"], "code": t["code"], "group": t["group"],
            "reach_opta": round(t["reach_opta"], 4), "reach_mc": round(reach_mc, 4),
            "as_winner": round(r[0] / n, 4), "as_runnerup": round(r[1] / n, 4),
            "as_third": round(r[2] / n, 4),
            "opponents": [{"id": o["id"], "name": o["name"], "prob": round(o["prob"], 4)} for o in opps],
        }

    def slot_label(s):
        if isinstance(s, str):
            kind, g = s.split("_")
            return ("Winner" if kind == "W" else "Runner-up") + f" Group {g}"
        return "3rd: " + "/".join(s["third_pool"])

    matches = []
    for m in sorted(r32):
        slots, entry = r32[m], {"match": m}
        for pos, skey in ((1, "slot1"), (2, "slot2")):
            dist = sorted(({"name": teams[tid]["name"], "code": teams[tid]["code"],
                            "group": teams[tid]["group"], "prob": round(c / n, 4)}
                           for tid, c in slotocc[(m, pos)].items()), key=lambda d: -d["prob"])
            entry[f"slot{pos}"] = {"label": slot_label(slots[skey]), "dist": dist}
        matches.append(entry)
    out["r32_matches"] = matches
    out["progression"] = bmap["progression"]

    # coherent "most likely" bracket: modal positions + the 8 likeliest thirds
    firsts = {g: max(by_group[g], key=lambda t: t["p1"]) for g in GROUPS}
    seconds = {g: max([t for t in by_group[g] if t is not firsts[g]], key=lambda t: t["p2"]) for g in GROUPS}
    third_team = {g: max(by_group[g], key=lambda t: t["t3"]) for g in GROUPS}
    contrib = {g: sum(t["t3"] for t in by_group[g]) for g in GROUPS}
    S = sorted(GROUPS, key=lambda g: -contrib[g])[:8]
    cassign = alloc["".join(sorted(S))]
    cslot = {}
    for g in GROUPS:
        cslot[f"W_{g}"] = firsts[g]
        cslot[f"RU_{g}"] = seconds[g]
    for wg, tg in cassign.items():
        cslot[("3RD", win_match[wg])] = third_team[tg]

    def round_of(m):
        return ("R32" if m <= 88 else "R16" if m <= 96 else "QF" if m <= 100
                else "SF" if m <= 102 else "Final")

    def cell(t, m, pos):
        hp = (slotocc[(m, pos)].get(t["id"], 0) / n) if m <= 88 else t.get("reach", {}).get(round_of(m), 0)
        return {"code": t["code"], "name": t["name"], "group": t["group"], "here": round(hp, 4)}

    prog = {int(k): v for k, v in bmap["progression"].items()}
    cwin, cmatch = {}, {}
    for m in sorted(r32):
        s = r32[m]
        a = cslot[s["slot1"]] if isinstance(s["slot1"], str) else cslot[("3RD", m)]
        b = cslot[s["slot2"]] if isinstance(s["slot2"], str) else cslot[("3RD", m)]
        cwin[m] = a if a["strength"] >= b["strength"] else b
        cmatch[m] = {"a": cell(a, m, 1), "b": cell(b, m, 2), "winner": "a" if cwin[m] is a else "b"}
    for m in [89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 104]:
        a, b = cwin[prog[m][0]], cwin[prog[m][1]]
        cwin[m] = a if a["strength"] >= b["strength"] else b
        cmatch[m] = {"a": cell(a, m, 1), "b": cell(b, m, 2), "winner": "a" if cwin[m] is a else "b"}
    out["coherent"] = {
        "matches": {str(m): cmatch[m] for m in cmatch},
        "champion": {"code": cwin[104]["code"], "name": cwin[104]["name"], "win": round(cwin[104].get("win", 0), 4)},
        "third_groups": sorted(S),
    }
    json.dump(out, open(OUT, "w"), indent=2)

    print(f"OK: wrote {OUT}  ({n:,} samples, accept {100*n/trials:.0f}%)")
    print(f"validation: mean |reach_mc - reach_opta| = {sum(errs)/len(errs)*100:.2f}pp (max {max(errs)*100:.2f})")
    for nm in ["Türkiye", "Czechia", "Bosnia-Herzegovina"]:
        t = next((x for x in out["teams"].values() if x["name"] == nm), None)
        if not t:
            continue
        top = t["opponents"][0] if t["opponents"] else None
        print(f"  {nm}: reach {t['reach_mc']*100:.1f}% [Opta {t['reach_opta']*100:.1f}%]"
              + (f"  top opp {top['name']} {top['prob']*100:.1f}%" if top else "  (out)"))


if __name__ == "__main__":
    main()
