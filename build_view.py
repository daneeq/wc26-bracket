"""Assemble the self-contained index.html.

Post-group-stage model: the R32 field is fixed, so Opta now publishes exact
per-team reach odds for every round (R16/QF/SF/Final) plus title odds. We bake
those Opta marginals and drive ALL the unpinned numbers straight from them — so
the bracket, paths, projected champion and R32 match odds match theanalyst.com
exactly. The fitted-rating propagation engine is kept ONLY for the conditional
"pin a champion and recompute everyone" what-if.

Run: python3 build_view.py   (after compute_opponents.py + engine.py)
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
GROUPS = list("ABCDEFGHIJKL")
pct = lambda s: float(str(s).replace("%", "").strip()) / 100.0


def opta_reach(sim):
    """Per-team, per-round Opta odds, keyed by team code.
    R32=in knockouts, R16=won R32 tie, ..., W=win tournament. Within any R32
    tie the two teams' R16 reach sums to 1 -> that's the head-to-head match odd."""
    code_by_id = {}
    for stage in sim["stages"]["stage"]:
        if stage.get("name") == "Group Stage":
            for div in stage["division"]:
                for r in div["ranking"]:
                    code_by_id[r["contestantId"]] = r.get("contestantCode", "")
    RMAP = {"16th Finals": "R32", "8th Finals": "R16", "Quarter-finals": "QF",
            "Semi-finals": "SF", "Final": "Final"}
    raw = {}
    for stage in sim["stages"]["stage"]:
        rn = RMAP.get(stage.get("name"))
        if not rn:
            continue
        for c in stage["contestants"]["contestant"]:
            d = raw.setdefault(c["id"], {})
            for p in c["predictions"][0]["predicted"]:
                if p["typeId"] == "1":
                    d[rn] = pct(p["value"])
                elif p["typeId"] == "2" and rn == "Final":
                    d["W"] = pct(p["value"])
    out = {}
    for tid, d in raw.items():
        code = code_by_id.get(tid)
        if code:
            out[code] = {k: round(d.get(k, 0.0), 4) for k in ["R32", "R16", "QF", "SF", "Final", "W"]}
    return out


def build_model():
    opp = json.load(open(os.path.join(D, "r32_opponents.json")))
    eng = json.load(open(os.path.join(D, "engine.json")))
    sim = json.load(open(os.path.join(D, "sim.json")))
    teams = opp["teams"]
    reach = opta_reach(sim)

    # resolved R32 matchups: who each team actually plays
    loc = {}            # code -> opponent code
    bracket = {}        # match id -> [codeA, codeB]
    for mm in opp["r32_matches"]:
        a = mm["slot1"]["dist"][0]["code"]
        b = mm["slot2"]["dist"][0]["code"]
        bracket[mm["match"]] = [a, b]
        loc[a] = b
        loc[b] = a

    standings = {}
    for stage in sim["stages"]["stage"]:
        if stage.get("name") != "Group Stage":
            continue
        for div in stage["division"]:
            g = div["groupName"].replace("Group ", "").strip()
            if g not in GROUPS:
                continue
            for r in div["ranking"]:
                standings[r["contestantId"]] = {"rank": r["rank"], "played": r["matchesPlayed"],
                                                "points": r["points"]}

    groups = []
    for g in GROUPS:
        rows = []
        for tid, t in teams.items():
            if t["group"] != g:
                continue
            st = standings.get(tid, {})
            code = t["code"]
            opp_code = loc.get(code)
            rch = reach.get(code, {})
            rows.append({
                "code": code, "name": t["name"], "rank": st.get("rank", 9),
                "played": st.get("played", 0), "points": st.get("points", 0),
                "advance": rch.get("R32", 0.0),
                "winTie": rch.get("R16", 0.0),
                "oppCode": opp_code,
                "oppName": teams_name(teams, opp_code),
                "oppWinTie": reach.get(opp_code, {}).get("R16", 0.0) if opp_code else 0.0,
            })
        rows.sort(key=lambda r: r["rank"])
        groups.append({"name": g, "teams": rows})

    return {
        "meta": {"tournament": sim["tournamentCalendar"]["name"],
                 "updated": (sim.get("lastUpdated") or "")[:10]},
        "groups": groups,
        "bracket": {str(m): v for m, v in bracket.items()},
        "matches": opp["r32_matches"],
        "progression": opp["progression"],
        "ratings": eng["ratings"],
        "reach": reach,
    }


def teams_name(teams, code):
    if not code:
        return None
    for t in teams.values():
        if t["code"] == code:
            return t["name"]
    return code


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"><meta http-equiv="Pragma" content="no-cache">
<title>WC26 interactive bracket</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/flag-icons@7.2.3/css/flag-icons.min.css">
<style>
:root{--bg:#0f1115;--panel:#171a21;--panel2:#1e222b;--line:#2a2f3a;--txt:#e8eaed;--muted:#9aa0ab;--faint:#6b7280;--accent:#19a974;--pink:#e84a7f;--gold:#e0b341}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{display:flex;align-items:baseline;gap:16px;padding:18px 22px;border-bottom:1px solid var(--line);flex-wrap:wrap}
header h1{font-size:18px;font-weight:600;margin:0}
header .sub{color:var(--muted);font-size:12px}
.toggle{margin-left:auto;display:flex;gap:4px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:3px}
.toggle button{background:transparent;border:0;color:var(--muted);padding:6px 14px;border-radius:6px;cursor:pointer;font-size:13px}
.toggle button.on{background:var(--accent);color:#04130d;font-weight:600}
main{padding:18px 22px;max-width:1600px}
.hint{color:var(--muted);font-size:12px;margin:0 0 14px}
.fi{width:19px;height:14px;border-radius:2px;flex:none;box-shadow:0 0 0 .5px rgba(255,255,255,.15)}
.fis{width:15px;height:11px;border-radius:2px;flex:none}
.code{font:11px/1 ui-monospace,monospace;background:var(--panel2);border:1px solid var(--line);border-radius:5px;padding:3px 5px;color:var(--muted)}
.thru{color:var(--accent);font-weight:600}.out{color:var(--faint);font-style:italic;font-size:11px}
/* groups */
.gridgroups{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:14px}
.gcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.gcard h3{margin:0 0 8px;font-size:14px;font-weight:600;display:flex;justify-content:space-between}
.gcard h3 span{color:var(--faint);font-weight:400;font-size:11px}
.trow{display:grid;grid-template-columns:18px 1fr 30px 116px;gap:8px;align-items:center;padding:7px 0;border-top:1px solid var(--line);cursor:pointer}
.trow:first-of-type{border-top:0}
.rk{color:var(--faint);font-size:11px}.tm{display:flex;align-items:center;gap:7px;min-width:0}
.nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.qual{text-align:center}
.opp{font-size:12px;color:var(--muted);display:flex;align-items:center;gap:5px;min-width:0;overflow:hidden;justify-content:flex-end}.opp b{color:var(--txt);font-weight:500}
.opp .od{color:var(--faint);font-variant-numeric:tabular-nums}
.expand{grid-column:1/-1;padding:4px 0 8px;display:none}.expand.show{display:block}
.h2h{display:flex;align-items:center;gap:8px;font-size:12px;margin:6px 0;color:var(--muted)}
.h2h .bar2{flex:1;height:7px;border-radius:4px;overflow:hidden;display:flex;background:var(--panel2)}
.h2h .bar2 i{height:100%}.h2h .l{background:var(--accent)}.h2h .r{background:#3b82f6}
.elim{color:var(--faint);font-style:italic}
/* bracket */
.champ{font-size:14px;color:var(--muted);margin-bottom:6px;display:flex;align-items:center;gap:8px}.champ b{color:var(--txt);font-weight:600}
.pinbar{font-size:12px;color:var(--muted);margin:0 0 12px;min-height:20px}
.pinbar b{color:var(--gold)}.pinbar button{background:var(--panel);border:1px solid var(--line);color:var(--muted);border-radius:6px;padding:3px 9px;margin-left:8px;cursor:pointer;font-size:11px}
.bracket{display:flex;gap:10px;overflow-x:auto;padding-bottom:10px}
.col{display:flex;flex-direction:column;justify-content:space-around;gap:8px;min-width:172px}
.mtitle{font-size:10px;color:var(--faint);text-align:center;margin-bottom:2px}
.match{background:var(--panel);border:1px solid var(--line);border-radius:9px;overflow:hidden}
.slotlabel{font-size:9px;color:var(--faint);padding:2px 9px 0}
.slot{display:flex;align-items:center;gap:7px;padding:6px 9px;cursor:pointer}.slot+.slotlabel{border-top:1px solid var(--line)}
.slot .nm{flex:1;font-size:13px}.slot .p{font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums}
.slot.pinned{background:rgba(224,179,65,.12)}.slot.pinned .nm{color:var(--gold);font-weight:600}
.cand{display:none;background:var(--panel2);border-top:1px solid var(--line);padding:5px 9px;font-size:11px;color:var(--muted)}.cand.show{display:block}
.cand div{display:flex;justify-content:space-between;gap:8px;padding:3px 0;cursor:pointer}.cand div:hover{color:var(--gold)}
.cand .candhdr{color:var(--faint);font-size:10px;padding:1px 0 4px;cursor:default}.cand .candhdr:hover{color:var(--faint)}
.cand .l{display:inline-flex;align-items:center;gap:5px;min-width:0;overflow:hidden}
/* paths */
.pathwrap{max-width:980px}
.pathwrap select{background:var(--panel);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:14px}
.pathtop{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.modesw{display:flex;gap:3px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:3px}
.modesw button{background:transparent;border:0;color:var(--muted);padding:6px 12px;border-radius:6px;cursor:pointer;font-size:12px}
.modesw button.on{background:var(--accent);color:#04130d;font-weight:600}
.pwin{font-size:14px;color:var(--muted);margin-bottom:6px}.pwin b{color:var(--gold);font-weight:600}
.proute{display:grid;grid-template-columns:repeat(5,1fr) 52px;gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--line)}
.proute.phead{border-top:0;padding-bottom:2px}
.pcell{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--muted);min-width:0;white-space:nowrap;overflow:hidden}
.pcell b{color:var(--txt);font-weight:500}.pcell.me b{color:var(--gold)}
.pl{font-size:10px;color:var(--faint)}
.pprob{text-align:right;font-size:12px;font-weight:500;color:var(--muted);font-variant-numeric:tabular-nums}
/* paths — tree */
.tree{font-size:13px;margin-top:4px}
.tnode{padding:3px 0 3px 0}
.tnode>.tlab{display:inline-block;min-width:64px;color:var(--faint);font-size:10px;margin-right:6px}
.tnode>.tflag{margin-right:5px}
.tnode>b{color:var(--txt);font-weight:500}
.tnode>.tp{color:var(--muted);font-size:11px;margin-left:6px;font-variant-numeric:tabular-nums}
.tnode.me>b{color:var(--gold)}
.tkids{margin-left:14px;padding-left:14px;border-left:1px solid var(--line)}
.tnode.tmore{color:var(--faint);font-style:italic}.tnode.tmore .tp{color:var(--faint)}
</style>
</head>
<body>
<header>
  <h1>FIFA World Cup 2026 — interactive bracket</h1>
  <div class="sub" id="meta"></div>
  <div class="toggle">
    <button id="bGroups" class="on" onclick="show('groups')">Groups</button>
    <button id="bBracket" onclick="show('bracket')">Bracket</button>
    <button id="bPaths" onclick="show('paths')">Paths</button>
  </div>
</header>
<main>
  <p class="hint" id="hint"></p>
  <div id="groups"></div>
  <div id="bracket" style="display:none"></div>
  <div id="paths" style="display:none" class="pathwrap"></div>
</main>
<script>
const DATA = __DATA__;
const RAT = DATA.ratings;
const REACH = DATA.reach;
const ISO = {MEX:'mx',KOR:'kr',CZE:'cz',RSA:'za',CAN:'ca',SUI:'ch',BIH:'ba',QAT:'qa',BRA:'br',MAR:'ma',SCO:'gb-sct',HAI:'ht',USA:'us',AUS:'au',PAR:'py',TUR:'tr',GER:'de',CIV:'ci',ECU:'ec',CUW:'cw',NED:'nl',JPN:'jp',SWE:'se',TUN:'tn',EGY:'eg',IRN:'ir',BEL:'be',NZL:'nz',ESP:'es',URU:'uy',CPV:'cv',KSA:'sa',FRA:'fr',NOR:'no',SEN:'sn',IRQ:'iq',ARG:'ar',AUT:'at',ALG:'dz',JOR:'jo',COL:'co',POR:'pt',COD:'cd',UZB:'uz',ENG:'gb-eng',GHA:'gh',CRO:'hr',PAN:'pa'};
const flag = (c,sm) => ISO[c] ? '<span class="fi fi-'+ISO[c]+(sm?' fis':'')+'"></span>' : '';
// pc: slot/occupancy % — BLANK when certain (>=99.95%) or impossible, to cut 100%-spam
const pc = x => { if(x>=0.9995||x<=0) return ''; const p=x*100; if(p>=99)return'99%'; if(p<1)return'<1%'; return Math.round(p)+'%'; };
// pco: an odd we always want to show (match/title odds)
const pco = x => { if(x<=0)return'0%'; if(x>=0.9995)return'100%'; if(x<0.01)return'<1%'; return Math.round(x*100)+'%'; };
const pcr = x => { const p=x*100; if(p>=10)return Math.round(p)+'%'; if(p>=1)return p.toFixed(0)+'%'; if(p>=0.1)return p.toFixed(1)+'%'; if(p>0)return '<0.1%'; return '0%'; };
const fade = x => (0.30 + 0.70*x).toFixed(2);
const NAME = {};
for(const g of DATA.groups) for(const t of g.teams){ NAME[t.code]=t.name; if(t.oppCode) NAME[t.oppCode]=t.oppName; }

/* ---------- bracket structure ---------- */
const BR={}; for(const k in DATA.bracket) BR[+k]=DATA.bracket[k];           // R32 match id -> [codeA,codeB]
const PROG={}; for(const k in DATA.progression) PROG[+k]=DATA.progression[k];
const PARENT={}; for(const m in PROG){ if(+m===103)continue; for(const c of PROG[m]) PARENT[c]=+m; }
const SIB={}; for(const m in PROG){ if(+m===103)continue; const[a,b]=PROG[m]; SIB[a]=b; SIB[b]=a; }
const MById={}; for(const m of DATA.matches) MById[m.match]=m;
const R32IDS=[]; for(let i=73;i<=88;i++) R32IDS.push(i);
const INNER=[89,90,91,92,93,94,95,96,97,98,99,100,101,102,104];
const ALLM=R32IDS.concat(INNER);
// which round a match's SLOT occupant has reached, and which round its WINNER reaches
const SLOTROUND = m => m<=88?'R32': m<=96?'R16': m<=100?'QF': m<=102?'SF':'Final';
const NEXTROUND = m => m<=88?'R16': m<=96?'QF': m<=100?'SF': m<=102?'Final':'W';
function teamsUnder(node){ return node<=88 ? BR[node].slice() : teamsUnder(PROG[node][0]).concat(teamsUnder(PROG[node][1])); }
const srt = d => Object.entries(d).sort((a,b)=>b[1]-a[1]);
const rget = (c,rn) => (REACH[c]&&REACH[c][rn])||0;

/* ---------- winner-distribution per match ----------
   wd[m] = distribution over who WINS match m (= reaches the next round).
   Unpinned: straight from Opta reach. Pinned: rating propagation (the what-if). */
function r32dist(m,pos){ const d={}; for(const o of (pos===1?MById[m].slot1:MById[m].slot2).dist) d[o.code]=o.prob; return d; }
function combine(d1,d2){
  const out={};
  for(const a in d1){ const ra=RAT[a]??0, pa=d1[a];
    for(const b in d2){ const w=1/(1+Math.exp((RAT[b]??0)-ra)), pb=pa*d2[b];
      out[a]=(out[a]||0)+pb*w; out[b]=(out[b]||0)+pb*(1-w); } }
  return out;
}
function orderedChain(code){
  let best=null; for(const m of R32IDS){ if(BR[m][0]===code||BR[m][1]===code){best=m;break;} }
  if(best==null) return null;
  const ch=[best]; let c=best; while(PARENT[c]!==undefined){ c=PARENT[c]; ch.push(c); } return ch; // [m32,m16,mqf,msf,104]
}
function propagate(pin){
  const chain = pin ? orderedChain(pin) : null;
  const pinned = chain ? new Set(chain) : null;
  const wd={};
  for(const m of R32IDS) wd[m] = (pinned&&pinned.has(m)) ? {[pin]:1} : combine(r32dist(m,1), r32dist(m,2));
  for(const mm of INNER) wd[mm] = (pinned&&pinned.has(mm)) ? {[pin]:1} : combine(wd[PROG[mm][0]], wd[PROG[mm][1]]);
  return wd;
}
function optaWD(){
  const wd={};
  for(const m of ALLM){ const rn=NEXTROUND(m), d={};
    for(const c of teamsUnder(m)){ const p=rget(c,rn); if(p>0) d[c]=p; } wd[m]=d; }
  return wd;
}
function buildWD(pin){ return pin ? propagate(pin) : optaWD(); }
// occupancy of a slot = winner-dist of the child feeding it (R32 slots are certain)
function slotOcc(m,pos,wd){ return m<=88 ? {[BR[m][pos-1]]:1} : (wd[PROG[m][pos-1]]||{}); }

/* ---------- groups view ---------- */
function renderGroups(){
  let h='<div class="gridgroups">';
  for(const g of DATA.groups){
    h+='<div class="gcard"><h3>Group '+g.name+' <span>R32 opponent · tie odds</span></h3>';
    for(const t of g.teams){
      const adv=t.advance, inKO=adv>=0.5, won=t.winTie>=0.9995, lost=inKO&&t.winTie<=0, alive=inKO&&!lost;
      const qual = alive?'<span class="thru">✓</span>':'<span class="out">·</span>';
      let oppTxt;
      if(!inKO) oppTxt='<span class="elim">eliminated</span>';
      else if(!t.oppCode) oppTxt='<span class="elim">TBD</span>';
      else { const ods = won?'<span class="thru">through</span>':(lost?'<span class="out">out</span>':'<span class="od">'+pco(t.winTie)+'</span>');
        oppTxt='vs '+flag(t.oppCode,1)+'<b>'+t.oppCode+'</b> '+ods; }
      h+='<div class="trow" style="opacity:'+fade(!inKO?0.18:(lost?0.4:1))+'" onclick="this.nextElementSibling.classList.toggle(\'show\')">'
        +'<div class="rk">'+t.rank+'</div>'
        +'<div class="tm">'+flag(t.code)+'<span class="code">'+t.code+'</span><span class="nm">'+t.name+'</span></div>'
        +'<div class="qual">'+qual+'</div>'
        +'<div class="opp">'+oppTxt+'</div></div>';
      h+='<div class="expand">';
      if(inKO && t.oppCode){
        const a=t.winTie, b=t.oppWinTie, la=Math.round(a*100), lb=Math.round(b*100);
        h+='<div class="h2h"><span style="min-width:64px">'+flag(t.code,1)+'<b style="color:var(--txt)">'+t.code+'</b> '+pco(a)+'</span>'
          +'<span class="bar2"><i class="l" style="width:'+la+'%"></i><i class="r" style="width:'+lb+'%"></i></span>'
          +'<span style="min-width:64px;text-align:right">'+pco(b)+' <b style="color:var(--txt)">'+t.oppCode+'</b>'+flag(t.oppCode,1)+'</span></div>'
          +'<div class="pl">chance to win the Round-of-32 tie and reach the Last 16</div>';
      } else h+='<div class="h2h elim">out of the tournament</div>';
      h+='</div>';
    }
    h+='</div>';
  }
  document.getElementById('groups').innerHTML=h+'</div>';
}

/* ---------- bracket view ---------- */
const COLS=[{r:'R32',ids:[74,77,73,75,83,84,81,82]},{r:'R16',ids:[89,90,93,94]},{r:'QF',ids:[97,98]},
  {r:'SF',ids:[101]},{r:'F',ids:[104]},{r:'SF',ids:[102]},{r:'QF',ids:[99,100]},{r:'R16',ids:[91,92,95,96]},
  {r:'R32',ids:[76,78,79,80,86,88,85,87]}];
const RNAME={R32:'Round of 32',R16:'Last 16',QF:'Quarter-final',SF:'Semi-final',F:'Final'};
let PIN=null;
function slotLabel(m,pos){ return m<=88 ? (pos===1?MById[m].slot1:MById[m].slot2).label : ''; }
function slotHTML(m,pos,wd){
  const occ=slotOcc(m,pos,wd), ent=srt(occ), t0=ent[0], code=t0?t0[0]:null;
  const pinnedHere = PIN && code===PIN;
  let oddTxt, op;
  if(m<=88){ // R32 tie: show advance odds (= who wins the tie), dim the trailing/out side
    op = code ? (wd[m][code]||0) : 0;
    oddTxt = op>=0.9995?'<span class="thru">✓</span>' : (op<=0?'<span class="out">out</span>' : '<span class="p">'+pco(op)+'</span>');
  } else {
    op = code ? (occ[code]||0) : 0;
    oddTxt = '<span class="p">'+pc(op)+'</span>';
  }
  const lbl=slotLabel(m,pos);
  let h = lbl?'<div class="slotlabel">'+lbl+'</div>':'';
  h+='<div class="slot'+(pinnedHere?' pinned':'')+'" style="opacity:'+fade(m<=88?Math.max(op,0.12):(t0?t0[1]:0))+'">'
    +(code?flag(code):'')+'<span class="nm">'+(code?NAME[code]:'TBD')+'</span>'+oddTxt+'</div>';
  h+='<div class="cand"><div class="candhdr">candidates — click one to pin as champion</div>';
  for(const [c,p] of ent.slice(0,6)) h+='<div onclick="event.stopPropagation();togglePin(\''+c+'\')"><span class="l">'+flag(c,1)+c+' '+NAME[c]+'</span><span>'+pco(p)+'</span></div>';
  h+='</div>';
  return h;
}
function renderBracket(){
  const wd=buildWD(PIN);
  let h='<div class="bracket">';
  for(const col of COLS){
    h+='<div class="col">';
    for(const id of col.ids){
      h+='<div><div class="mtitle">'+(id===104?'Final':RNAME[col.r])+'</div><div class="match" onclick="this.querySelectorAll(\'.cand\').forEach(c=>c.classList.toggle(\'show\'))">'
        +slotHTML(id,1,wd)+slotHTML(id,2,wd)+'</div></div>';
    }
    h+='</div>';
  }
  h+='</div>';
  const ch=srt(wd[104])[0];
  const banner='<div class="champ">Projected champion: '+(ch?flag(ch[0])+'<b>'+NAME[ch[0]]+'</b> '+pco(ch[1]):'—')+'</div>';
  const pinbar = PIN ? '<div class="pinbar">Pinned: <b>'+NAME[PIN]+'</b> to win it all — everyone else’s odds are a model-based what-if conditional on that.<button onclick="togglePin(\''+PIN+'\')">clear</button></div>'
                     : '<div class="pinbar">Odds are Opta’s. Click a match to reveal each slot’s candidates, then click a candidate to <b style="color:var(--muted)">pin</b> them as champion and watch everyone recompute.</div>';
  document.getElementById('bracket').innerHTML=banner+pinbar+h;
}
function togglePin(code){ if(!code)return; PIN = (PIN===code)?null:code; renderBracket(); if(curView==='paths')renderPaths(); }

/* ---------- paths view ---------- */
let pathTeam=null, pathMode='routes';
function oppDistsFor(team,wd){
  const chain=orderedChain(team); if(!chain) return null;
  const dists=[];
  const other = BR[chain[0]][0]===team ? BR[chain[0]][1] : BR[chain[0]][0];
  dists.push({[other]:1});                                  // R32 opponent — fixed
  for(let i=0;i<4;i++) dists.push(wd[SIB[chain[i]]]||{});    // R16..Final opponents
  return dists;
}
function setMode(m){ pathMode=m; renderPaths(); }
function renderPaths(){
  const wd=buildWD(PIN);
  const ranked=Object.keys(REACH).filter(c=>orderedChain(c)).sort((a,b)=>(wd[104][b]||0)-(wd[104][a]||0));
  if(!pathTeam||!REACH[pathTeam]) pathTeam=ranked[0];
  let h='<div class="pathtop"><select onchange="pathTeam=this.value;renderPaths()">';
  for(const c of ranked) h+='<option value="'+c+'"'+(c===pathTeam?' selected':'')+'>'+NAME[c]+'</option>';
  h+='</select><div class="modesw"><button class="'+(pathMode==='routes'?'on':'')+'" onclick="setMode(\'routes\')">Routes</button>'
    +'<button class="'+(pathMode==='tree'?'on':'')+'" onclick="setMode(\'tree\')">Tree</button></div></div>';
  const dists=oppDistsFor(pathTeam,wd);
  if(!dists){ document.getElementById('paths').innerHTML=h+'<p class="hint">This team didn’t reach the knockouts.</p>'; return; }
  h+='<div class="pwin">'+NAME[pathTeam]+' — <b>'+pco(wd[104][pathTeam]||0)+'</b> to win the tournament'+(PIN&&PIN!==pathTeam?' (with '+NAME[PIN]+' pinned)':'')+'. '
    +(pathMode==='routes'?'Most likely routes to the trophy, opponent each round:':'The bracket narrowing round by round — confirmed rounds are fixed, the rest branch by likelihood:')+'</div>';
  document.getElementById('paths').innerHTML = h + (pathMode==='routes' ? routesHTML(dists) : treeHTML(dists));
}
const RLAB=['Round of 32','Last 16','Quarter-final','Semi-final','Final'];
function routesHTML(dists){
  const tops=dists.map((d,i)=> i===0 ? srt(d).slice(0,1) : srt(d).slice(0,4).filter(e=>e[1]>0.01));
  if(tops.some(t=>t.length===0)) return '';
  let routes=[[1,[]]];
  for(const col of tops){ const nx=[]; for(const [p,seq] of routes) for(const [c,q] of col) nx.push([p*q,[...seq,c]]); routes=nx; }
  routes.sort((a,b)=>b[0]-a[0]); routes=routes.slice(0,12);
  const pTop=routes[0][0];
  let h='<div class="proute phead">'+RLAB.map(l=>'<div class="pl">'+l+'</div>').join('')+'<div class="pl" style="text-align:right">route</div></div>';
  for(const [p,seq] of routes){
    h+='<div class="proute" style="opacity:'+(0.26+0.74*(p/pTop)).toFixed(2)+'">';
    for(const c of seq) h+='<div class="pcell" title="'+(NAME[c]||c)+'">'+flag(c,1)+'<b>'+c+'</b></div>';
    h+='<div class="pprob">'+pcr(p)+'</div></div>';
  }
  return h;
}
function treeHTML(dists){
  // opponents per round are independent, so a full tree just repeats itself.
  // Branch the next MAXBRANCH uncertain rounds, then collapse the tail to the likely endpoint.
  const MAXBRANCH=2, li=dists.length-1;
  function node(r,code,p){
    return '<div class="tnode" style="opacity:'+(0.5+0.5*p).toFixed(2)+'">'
      +'<span class="tlab">'+RLAB[r]+'</span><span class="tflag">'+flag(code,1)+'</span><b>'+code+'</b>'
      +(r===0?'':'<span class="tp">'+pco(p)+'</span>');
  }
  const kids = inner => (inner?'<div class="tkids">'+inner+'</div>':'')+'</div>';
  function tail(){
    const e=srt(dists[li])[0]; if(!e) return '';
    return '<div class="tnode tmore"><span class="tlab">…</span>then <span class="tflag">'+flag(e[0],1)+'</span><b>'+e[0]+'</b> <span class="tp">'+pco(e[1])+'</span> in the '+RLAB[li].toLowerCase()+'</div>';
  }
  function rec(r,branched){
    if(r>=dists.length) return '';
    const ents=srt(dists[r]).filter(e=>e[1]>0.01); if(!ents.length) return '';
    if(r===0||ents.length===1||ents[0][1]>=0.9995) return node(r,ents[0][0],ents[0][1])+kids(rec(r+1,branched)); // resolved → single spine node
    if(branched>=MAXBRANCH) return tail();
    let h=''; for(const [code,p] of ents.slice(0,2)) h+=node(r,code,p)+kids(rec(r+1,branched+1));
    return h;
  }
  return '<div class="tree">'+rec(0,0)+'</div>';
}

/* ---------- shell ---------- */
let curView='groups';
function show(which){
  curView=which;
  for(const id of ['groups','bracket','paths']) document.getElementById(id).style.display = which===id?'':'none';
  document.getElementById('bGroups').classList.toggle('on',which==='groups');
  document.getElementById('bBracket').classList.toggle('on',which==='bracket');
  document.getElementById('bPaths').classList.toggle('on',which==='paths');
  document.getElementById('hint').textContent = which==='groups'
    ? 'Who’s through and who they meet in the Round of 32, with the tie odds. Click a team for the head-to-head.'
    : which==='bracket'
    ? 'Opta’s odds for every slot — R32 ties show the match odds, later rounds fade by how likely the team is to get there. Click a match → candidates → pin a champion to recompute.'
    : 'Pick a team and trace its route to the title. Toggle Routes (ranked paths) or Tree (the bracket narrowing round by round).';
  if(which==='bracket') renderBracket();
  if(which==='paths') renderPaths();
}
document.getElementById('meta').textContent = DATA.meta.tournament+' · Opta feed '+DATA.meta.updated;
renderGroups(); show('groups');
</script>
</body>
</html>
"""


def main():
    model = build_model()
    html = TEMPLATE.replace("__DATA__", json.dumps(model))
    open(os.path.join(HERE, "index.html"), "w").write(html)
    print(f"OK: wrote index.html ({len(html):,} bytes, {len(model['ratings'])} ratings, "
          f"{len(model['reach'])} reach rows)")


if __name__ == "__main__":
    main()
