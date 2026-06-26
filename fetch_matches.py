"""Fetch pre-match win/draw/loss probabilities for the remaining group matches.

The match feed lists every fixture; per-match pre-match predictions come from the
matchlivewinprobability endpoint (the stable, strength-based W/D/L Opta shows on
the page). Output: data/match_preds.json — used to simulate the remaining group
results and resolve the third-place qualifying race properly.

Run: python3 fetch_matches.py
"""
import json, os, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "match_preds.json")
KEY = "1mjq6w6ezkxe611ykkj8rgz7f1"
TMCL = "873cbl9cd9butm4air0mugxzo"
HEADERS = {"User-Agent": "Mozilla/5.0", "Origin": "https://dataviz.theanalyst.com",
           "Referer": "https://dataviz.theanalyst.com/"}


def get(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS)).read().decode())


def main():
    feed = get(f"https://api.performfeeds.com/soccerdata/match/{KEY}"
               f"?tmcl={TMCL}&_rt=c&_fmt=json&live=yes&_pgSz=400")
    fixtures = []
    for m in feed["match"]:
        info = m["matchInfo"]
        if info["stage"]["name"] != "Group Stage":
            continue
        if m.get("liveData", {}).get("matchDetails", {}).get("matchStatus") != "Fixture":
            continue
        teams = {c["position"]: c for c in info["contestant"]}
        fixtures.append((info["id"], teams["home"], teams["away"]))

    out = []
    for mid, home, away in fixtures:
        try:
            wp = get(f"https://api.performfeeds.com/soccerdata/matchlivewinprobability/{KEY}/{mid}"
                     f"?_rt=c&_fmt=json")
            preds = {p["type"]: float(p["probability"]) / 100.0
                     for p in wp["liveData"]["preMatchPredictions"][0]["prediction"]}
        except Exception as e:
            print(f"  skip {home['name']} v {away['name']}: {e}")
            continue
        out.append({
            "id": mid, "home_id": home["id"], "home": home["name"],
            "away_id": away["id"], "away": away["name"],
            "p_home": round(preds.get("Home", 0), 4),
            "p_draw": round(preds.get("Draw", 0), 4),
            "p_away": round(preds.get("Away", 0), 4),
        })

    json.dump({"count": len(out), "matches": out}, open(OUT, "w"), indent=2)
    print(f"OK: wrote {OUT}  ({len(out)} remaining group matches with W/D/L)")
    for m in out:
        print(f"   {m['home']:>16} {m['p_home']*100:4.0f} / {m['p_draw']*100:4.0f}D / "
              f"{m['p_away']*100:4.0f}  {m['away']}")


if __name__ == "__main__":
    main()
