"""Snapshot the Opta World Cup 2026 simulation feed to data/sim.json.

The feed is the same one theanalyst.com's prediction widget calls. It is
CORS-locked to the dataviz origin, so the request must send that Origin header
(server-side requests like this one are fine; in-browser cross-origin is not).

Run: python3 fetch_data.py
"""
import json, os, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "sim.json")

OUTLET_KEY = "1mjq6w6ezkxe611ykkj8rgz7f1"
TMCL = "873cbl9cd9butm4air0mugxzo"  # FIFA World Cup 2026 tournament calendar id
URL = (
    f"https://api.performfeeds.com/soccerdata/seasonandtournamentsimulations/"
    f"{OUTLET_KEY}?tmcl={TMCL}&_rt=c&_fmt=json"
)
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Origin": "https://dataviz.theanalyst.com",
    "Referer": "https://dataviz.theanalyst.com/",
}


def main():
    req = urllib.request.Request(URL, headers=HEADERS)
    data = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(data, open(OUT, "w"), indent=2)
    tc = data.get("tournamentCalendar", {}).get("name", "?")
    print(f"OK: wrote {OUT}")
    print(f"  {tc} — feed lastUpdated {data.get('lastUpdated')}")


if __name__ == "__main__":
    main()
