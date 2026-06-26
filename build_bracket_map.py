"""Build a validated 2026 FIFA World Cup knockout bracket map.

Sources the third-placed-team allocation table (495 combinations) from the
Wikipedia knockout-stage article and combines it with the fixed R32 slot
pairings and the bracket progression (R32 -> Final).

Output: data/bracket_map.json
Run: python3 build_bracket_map.py
"""
import re, json, os, urllib.request
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
HTML_CACHE = os.path.join(HERE, "data", "wc_ko.html")
OUT = os.path.join(HERE, "data", "bracket_map.json")
URL = "https://en.wikipedia.org/wiki/2026_FIFA_World_Cup_knockout_stage"

# --- Fixed structure (verified against the Wikipedia bracket diagram) ---
# R32 slots. Codes: W_x = winner group x, RU_x = runner-up group x,
# 3RD = a third-placed team from the listed pool of groups.
R32 = {
    73: {"slot1": "RU_A", "slot2": "RU_B"},
    74: {"slot1": "W_E",  "slot2": {"third_pool": ["A","B","C","D","F"]}},
    75: {"slot1": "W_F",  "slot2": "RU_C"},
    76: {"slot1": "W_C",  "slot2": "RU_F"},
    77: {"slot1": "W_I",  "slot2": {"third_pool": ["C","D","F","G","H"]}},
    78: {"slot1": "RU_E", "slot2": "RU_I"},
    79: {"slot1": "W_A",  "slot2": {"third_pool": ["C","E","F","H","I"]}},
    80: {"slot1": "W_L",  "slot2": {"third_pool": ["E","H","I","J","K"]}},
    81: {"slot1": "W_D",  "slot2": {"third_pool": ["B","E","F","I","J"]}},
    82: {"slot1": "W_G",  "slot2": {"third_pool": ["A","E","H","I","J"]}},
    83: {"slot1": "RU_K", "slot2": "RU_L"},
    84: {"slot1": "W_H",  "slot2": "RU_J"},
    85: {"slot1": "W_B",  "slot2": {"third_pool": ["E","F","G","I","J"]}},
    86: {"slot1": "W_J",  "slot2": "RU_H"},
    87: {"slot1": "W_K",  "slot2": {"third_pool": ["D","E","I","J","L"]}},
    88: {"slot1": "RU_D", "slot2": "RU_G"},
}
PROGRESSION = {
    89: [74, 77], 90: [73, 75], 91: [76, 78], 92: [79, 80],
    93: [83, 84], 94: [81, 82], 95: [86, 88], 96: [85, 87],
    97: [89, 90], 98: [93, 94], 99: [91, 92], 100: [95, 96],
    101: [97, 98], 102: [99, 100],
    103: [101, 102],  # third-place: losers
    104: [101, 102],  # final: winners
}
# Which R32 match each group-winner third-place slot lives in.
WIN_TO_MATCH = {"A": 79, "B": 85, "D": 81, "E": 74, "G": 82, "I": 77, "K": 87, "L": 80}
# Column order of the "1Xvs" headers in the allocation table.
WINNER_COLS = ["A", "B", "D", "E", "G", "I", "K", "L"]
POOLS = {g: set(R32[WIN_TO_MATCH[g]]["slot2"]["third_pool"]) for g in WINNER_COLS}


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []; self.t = None; self.r = None; self.c = None
        self.depth = 0; self.inc = False
    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1: self.t = []
        elif tag == "tr" and self.t is not None: self.r = []
        elif tag in ("td", "th") and self.r is not None: self.c = []; self.inc = True
    def handle_endtag(self, tag):
        if tag == "table":
            if self.depth == 1 and self.t is not None: self.tables.append(self.t); self.t = None
            self.depth -= 1
        elif tag == "tr" and self.r is not None: self.t.append(self.r); self.r = None
        elif tag in ("td", "th") and self.inc:
            self.r.append(" ".join("".join(self.c).split())); self.c = None; self.inc = False
    def handle_data(self, d):
        if self.inc: self.c.append(d)


def load_html():
    if os.path.exists(HTML_CACHE):
        return open(HTML_CACHE, encoding="utf-8").read()
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req).read().decode("utf-8")
    os.makedirs(os.path.dirname(HTML_CACHE), exist_ok=True)
    open(HTML_CACHE, "w", encoding="utf-8").write(html)
    return html


def parse_allocation(html):
    p = TableParser(); p.feed(html)
    table = p.tables[0]  # the 495-row allocation table
    alloc = {}
    for row in table[1:]:
        groups = [c for c in row if re.fullmatch(r"[A-L]", c)]
        thirds = [c for c in row if re.fullmatch(r"3[A-L]", c)]
        if len(groups) != 8 or len(thirds) != 8:
            raise ValueError(f"bad row: groups={groups} thirds={thirds}")
        key = "".join(sorted(groups))
        # thirds appear in WINNER_COLS column order
        alloc[key] = {WINNER_COLS[i]: thirds[i][1] for i in range(8)}
    return alloc


def validate(alloc):
    assert len(alloc) == 495, f"expected 495 combinations, got {len(alloc)}"
    for key, assign in alloc.items():
        quali = set(key)
        assert len(quali) == 8
        used = set(assign.values())
        assert used == quali, f"{key}: thirds {used} != qualifiers {quali}"
        for w, third in assign.items():
            assert third in POOLS[w], f"{key}: 1{w} vs 3{third} violates pool {POOLS[w]}"
            assert third != w, f"{key}: 1{w} would play its own group's third"
    return True


def main():
    html = load_html()
    alloc = parse_allocation(html)
    validate(alloc)
    out = {
        "tournament": "FIFA World Cup 2026",
        "source": URL,
        "r32": R32,
        "progression": PROGRESSION,
        "winner_third_slot_to_match": WIN_TO_MATCH,
        "third_pools": {g: sorted(POOLS[g]) for g in WINNER_COLS},
        "third_place_allocation": alloc,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), indent=2)
    print(f"OK: wrote {OUT}")
    print(f"  495-combination allocation table validated (all pool + uniqueness checks pass)")

    # Sanity teaser: which group-winner does a 3rd-from-A face, across all combos?
    from collections import Counter
    facing = Counter()
    for key, assign in alloc.items():
        if "A" not in key:
            continue
        w = next(win for win, third in assign.items() if third == "A")
        facing[w] += 1
    total = sum(facing.values())
    print(f"\n  3rd-from-Group-A opponent split across the {total} combinations where A qualifies:")
    for w, n in sorted(facing.items()):
        print(f"    plays Winner {w} (match {WIN_TO_MATCH[w]}): {n} combos ({100*n/total:.0f}%)")


if __name__ == "__main__":
    main()
