"""Assemble the self-contained index.html.

Embeds the group-stage Monte-Carlo output (R32 slot occupancy, group advance %,
first-opponent odds) plus the fitted knockout ratings, and ships a client-side
propagation engine so the bracket, per-slot candidate odds, paths-to-glory and
pinning are all computed live in the browser from one model.

Run: python3 build_view.py   (after compute_opponents.py + engine.py)
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
GROUPS = list("ABCDEFGHIJKL")


def build_model():
    opp = json.load(open(os.path.join(D, "r32_opponents.json")))
    eng = json.load(open(os.path.join(D, "engine.json")))
    sim = json.load(open(os.path.join(D, "sim.json")))
    teams = opp["teams"]
    code_of = {tid: t["code"] for tid, t in teams.items()}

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
            rows.append({
                "code": t["code"], "name": t["name"], "rank": st.get("rank", 9),
                "played": st.get("played", 0), "points": st.get("points", 0),
                "advance": t["reach_mc"],
                "opponents": [{"code": code_of.get(o["id"], "?"), "name": o["name"], "prob": o["prob"]}
                              for o in t["opponents"][:8]],
            })
        rows.sort(key=lambda r: r["rank"])
        groups.append({"name": g, "teams": rows})

    return {
        "meta": {"tournament": sim["tournamentCalendar"]["name"],
                 "updated": (opp.get("generated_from") or "")[:10]},
        "groups": groups,
        "matches": opp["r32_matches"],
        "progression": opp["progression"],
        "ratings": eng["ratings"],
    }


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
/* groups */
.gridgroups{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:14px}
.gcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.gcard h3{margin:0 0 8px;font-size:14px;font-weight:600;display:flex;justify-content:space-between}
.gcard h3 span{color:var(--faint);font-weight:400;font-size:11px}
.trow{display:grid;grid-template-columns:18px 1fr 92px 86px;gap:8px;align-items:center;padding:7px 0;border-top:1px solid var(--line);cursor:pointer}
.trow:first-of-type{border-top:0}
.rk{color:var(--faint);font-size:11px}.tm{display:flex;align-items:center;gap:7px;min-width:0}
.nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.adv{display:flex;align-items:center;gap:6px}.bar{flex:1;height:6px;background:var(--panel2);border-radius:3px;overflow:hidden}
.barfill{height:100%;background:var(--accent)}.advn{font-size:12px;min-width:34px;text-align:right}
.opp{font-size:12px;color:var(--muted);display:flex;align-items:center;gap:5px;min-width:0;overflow:hidden}.opp b{color:var(--txt);font-weight:500}
.expand{grid-column:1/-1;padding:4px 0 8px;display:none}.expand.show{display:block}
.oppbar{display:flex;align-items:center;gap:8px;font-size:12px;margin:4px 0;color:var(--muted)}.oppbar .b{height:5px;background:#3b82f6;border-radius:3px}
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
.slot .nm{flex:1;font-size:13px}.slot .p{font-size:11px;color:var(--muted)}
.slot.pinned{background:rgba(224,179,65,.12)}.slot.pinned .nm{color:var(--gold);font-weight:600}
.cand{display:none;background:var(--panel2);border-top:1px solid var(--line);padding:5px 9px;font-size:11px;color:var(--muted)}.cand.show{display:block}
.cand div{display:flex;justify-content:space-between;gap:8px;padding:3px 0;cursor:pointer}.cand div:hover{color:var(--gold)}
.cand .candhdr{color:var(--faint);font-size:10px;padding:1px 0 4px;cursor:default}.cand .candhdr:hover{color:var(--faint)}
.cand .l{display:inline-flex;align-items:center;gap:5px;min-width:0;overflow:hidden}
/* paths */
.pathwrap{max-width:940px}
.pathwrap select{background:var(--panel);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:14px;margin-bottom:14px}
.pwin{font-size:14px;color:var(--muted);margin-bottom:6px}.pwin b{color:var(--gold);font-weight:600}
.proute{display:grid;grid-template-columns:repeat(5,1fr) 52px;gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--line)}
.proute.phead{border-top:0;padding-bottom:2px}
.pcell{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--muted);min-width:0;white-space:nowrap;overflow:hidden}
.pcell b{color:var(--txt);font-weight:500}.pcell.me b{color:var(--gold)}
.pl{font-size:10px;color:var(--faint)}
.pprob{text-align:right;font-size:12px;font-weight:500;color:var(--muted)}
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
const ISO = {MEX:'mx',KOR:'kr',CZE:'cz',RSA:'za',CAN:'ca',SUI:'ch',BIH:'ba',QAT:'qa',BRA:'br',MAR:'ma',SCO:'gb-sct',HAI:'ht',USA:'us',AUS:'au',PAR:'py',TUR:'tr',GER:'de',CIV:'ci',ECU:'ec',CUW:'cw',NED:'nl',JPN:'jp',SWE:'se',TUN:'tn',EGY:'eg',IRN:'ir',BEL:'be',NZL:'nz',ESP:'es',URU:'uy',CPV:'cv',KSA:'sa',FRA:'fr',NOR:'no',SEN:'sn',IRQ:'iq',ARG:'ar',AUT:'at',ALG:'dz',JOR:'jo',COL:'co',POR:'pt',COD:'cd',UZB:'uz',ENG:'gb-eng',GHA:'gh',CRO:'hr',PAN:'pa'};
const flag = (c,sm) => ISO[c] ? '<span class="fi fi-'+ISO[c]+(sm?' fis':'')+'"></span>' : '';
const pc = x => { if(x>=1)return'100%'; const p=x*100; if(p>=99)return'99%'; if(p>0&&p<1)return'<1%'; if(x<=0)return'0%'; return Math.round(p)+'%'; };
const pcr = x => { const p=x*100; if(p>=10)return Math.round(p)+'%'; if(p>=1)return p.toFixed(0)+'%'; if(p>=0.1)return p.toFixed(1)+'%'; if(p>0)return '<0.1%'; return '0%'; };
const fade = x => (0.30 + 0.70*x).toFixed(2);
// team metadata (code -> name) from the data
const NAME = {};
for(const g of DATA.groups) for(const t of g.teams) NAME[t.code]=t.name;
for(const m of DATA.matches){ for(const s of [m.slot1,m.slot2]) for(const o of s.dist) NAME[o.code]=o.name; }

/* ---------- groups view ---------- */
const POS={};
function renderGroups(){
  let h='<div class="gridgroups">';
  for(const g of DATA.groups){
    h+='<div class="gcard"><h3>Group '+g.name+' <span>advance · first opponent</span></h3>';
    for(const t of g.teams){
      const adv=t.advance, op=t.opponents[0];
      const oppTxt=(adv===0||!op)?'<span class="elim">eliminated</span>':(adv<0.02?'<span class="elim">likely out</span>':flag(op.code,1)+'<b>'+op.code+'</b> '+pc(op.prob));
      h+='<div class="trow" style="opacity:'+fade(adv)+'" onclick="this.nextElementSibling.classList.toggle(\'show\')">'
        +'<div class="rk">'+t.rank+'</div>'
        +'<div class="tm">'+flag(t.code)+'<span class="code">'+t.code+'</span><span class="nm">'+t.name+'</span></div>'
        +'<div class="adv"><div class="bar"><div class="barfill" style="width:'+(adv*100)+'%"></div></div><span class="advn">'+pc(adv)+'</span></div>'
        +'<div class="opp">'+oppTxt+'</div></div>';
      h+='<div class="expand">';
      for(const o of t.opponents) h+='<div class="oppbar"><span style="min-width:118px;display:inline-flex;align-items:center;gap:5px">'+flag(o.code,1)+'<b style="color:var(--txt)">'+o.code+'</b> '+o.name+'</span><span class="b" style="width:'+Math.round(o.prob*100)+'px"></span><span>'+pc(o.prob)+'</span></div>';
      if(!t.opponents.length) h+='<div class="oppbar elim">no realistic knockout path</div>';
      h+='</div>';
    }
    h+='</div>';
  }
  document.getElementById('groups').innerHTML=h+'</div>';
}

/* ---------- propagation engine ---------- */
const PROG = {}; for(const k in DATA.progression) PROG[+k]=DATA.progression[k];
const PARENT={}; for(const m in PROG){ if(+m===103)continue; for(const c of PROG[m]) PARENT[c]=+m; }
const SIB={}; for(const m in PROG){ if(+m===103)continue; const[a,b]=PROG[m]; SIB[a]=b; SIB[b]=a; }
const MById={}; for(const m of DATA.matches) MById[m.match]=m;
const INNER=[89,90,91,92,93,94,95,96,97,98,99,100,101,102,104];
function r32dist(m,pos){ const d={}; for(const o of (pos===1?MById[m].slot1:MById[m].slot2).dist) d[o.code]=o.prob; return d; }
function combine(d1,d2){
  const out={};
  for(const a in d1){ const ra=RAT[a]??0, pa=d1[a];
    for(const b in d2){ const w=1/(1+Math.exp((RAT[b]??0)-ra)), pb=pa*d2[b];
      out[a]=(out[a]||0)+pb*w; out[b]=(out[b]||0)+pb*(1-w); } }
  return out;
}
function orderedChain(code){
  let best=null,bp=-1;
  for(const m of DATA.matches) for(const pos of [1,2]){ const v=r32dist(m.match,pos)[code]||0; if(v>bp){bp=v; best=m.match;} }
  if(best==null) return null;
  const ch=[best]; let c=best; while(PARENT[c]!==undefined){ c=PARENT[c]; ch.push(c); } return ch; // [m32,m16,mqf,msf,104]
}
function propagate(pin){
  const chain = pin ? orderedChain(pin) : null;
  const pinned = chain ? new Set(chain) : null;
  const wd={};
  for(const m of DATA.matches){
    let d = (pinned&&pinned.has(m.match)) ? {[pin]:1} : combine(r32dist(m.match,1), r32dist(m.match,2));
    wd[m.match]=d;
  }
  for(const mm of INNER){
    wd[mm] = (pinned&&pinned.has(mm)) ? {[pin]:1} : combine(wd[PROG[mm][0]], wd[PROG[mm][1]]);
  }
  return wd;
}
const srt = d => Object.entries(d).sort((a,b)=>b[1]-a[1]);
function slotDist(m,pos,wd){ return m<=88 ? r32dist(m,pos) : wd[PROG[m][pos-1]]; }
function slotLabel(m,pos){ return m<=88 ? (pos===1?MById[m].slot1:MById[m].slot2).label : ''; }

/* ---------- bracket view ---------- */
const COLS=[{r:'R32',ids:[74,77,73,75,83,84,81,82]},{r:'R16',ids:[89,90,93,94]},{r:'QF',ids:[97,98]},
  {r:'SF',ids:[101]},{r:'F',ids:[104]},{r:'SF',ids:[102]},{r:'QF',ids:[99,100]},{r:'R16',ids:[91,92,95,96]},
  {r:'R32',ids:[76,78,79,80,86,88,85,87]}];
const RNAME={R32:'Round of 32',R16:'Last 16',QF:'Quarter-final',SF:'Semi-final',F:'Final'};
let PIN=null;
function slotHTML(m,pos,wd){
  const dist=slotDist(m,pos,wd), ent=srt(dist), t0=ent[0];
  const lbl=slotLabel(m,pos); const pinnedHere = PIN && t0 && t0[0]===PIN;
  let h = lbl?'<div class="slotlabel">'+lbl+'</div>':'';
  h+='<div class="slot'+(pinnedHere?' pinned':'')+'" style="opacity:'+fade(t0?t0[1]:0)+'">'
    +(t0?flag(t0[0]):'')
    +'<span class="nm">'+(t0?NAME[t0[0]]:'TBD')+'</span>'
    +'<span class="p">'+(t0?pc(t0[1]):'')+'</span></div>';
  h+='<div class="cand"><div class="candhdr">candidates — click one to pin as champion</div>';
  for(const [c,p] of ent.slice(0,6)) h+='<div onclick="event.stopPropagation();togglePin(\''+c+'\')"><span class="l">'+flag(c,1)+c+' '+NAME[c]+'</span><span>'+pc(p)+'</span></div>';
  h+='</div>';
  return h;
}
function renderBracket(){
  const wd=propagate(PIN);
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
  const banner='<div class="champ">Projected champion: '+(ch?flag(ch[0])+'<b>'+NAME[ch[0]]+'</b> '+pc(ch[1]):'—')+'</div>';
  const pinbar = PIN ? '<div class="pinbar">Pinned: <b>'+NAME[PIN]+'</b> to win it all — everyone else’s odds are conditional on that.<button onclick="togglePin(\''+PIN+'\')">clear</button></div>'
                     : '<div class="pinbar">Click a match to reveal each slot’s candidates, then click a candidate to <b style="color:var(--muted)">pin</b> them as champion and watch everyone recompute.</div>';
  document.getElementById('bracket').innerHTML=banner+pinbar+h;
}
function togglePin(code){ if(!code)return; PIN = (PIN===code)?null:code; renderBracket(); if(curView==='paths')renderPaths(); }

/* ---------- paths view ---------- */
let pathTeam=null;
function renderPaths(){
  const wd=propagate(PIN);
  const ranked=Object.keys(RAT).sort((a,b)=>(wd[104][b]||0)-(wd[104][a]||0));
  if(!pathTeam) pathTeam=ranked[0];
  let h='<select onchange="pathTeam=this.value;renderPaths()">';
  for(const c of ranked) h+='<option value="'+c+'"'+(c===pathTeam?' selected':'')+'>'+NAME[c]+'</option>';
  h+='</select>';
  const chain=orderedChain(pathTeam);
  if(!chain){ document.getElementById('paths').innerHTML=h+'<p class="hint">This team can’t reach the knockouts.</p>'; return; }
  h+='<div class="pwin">'+NAME[pathTeam]+' — <b>'+pc(wd[104][pathTeam]||0)+'</b> to win the tournament'+(PIN&&PIN!==pathTeam?' (with '+NAME[PIN]+' pinned)':'')+'. Most likely routes to the trophy, each round’s opponent in turn:</div>';
  // opponent distribution at each round (R32 = other slot of the team's match; R16..Final = winner of the sibling sub-bracket — all disjoint, so independent)
  const oppDists=[];
  { const p1=r32dist(chain[0],1), p2=r32dist(chain[0],2); oppDists.push((p1[pathTeam]!==undefined)?p2:p1); }
  for(let i=0;i<4;i++) oppDists.push(wd[SIB[chain[i]]]||{});
  const tops=oppDists.map(d=>srt(d).slice(0,4).filter(e=>e[1]>0.01));
  if(tops.some(t=>t.length===0)){ document.getElementById('paths').innerHTML=h; return; }
  let routes=[[1,[]]];
  for(const col of tops){ const nx=[]; for(const [p,seq] of routes) for(const [c,q] of col) nx.push([p*q,[...seq,c]]); routes=nx; }
  routes.sort((a,b)=>b[0]-a[0]); routes=routes.slice(0,12);
  const pTop=routes[0][0];
  const labels=['Round of 32','Last 16','Quarter-final','Semi-final','Final'];
  h+='<div class="proute phead">'+labels.map(l=>'<div class="pl">'+l+'</div>').join('')+'<div class="pl" style="text-align:right">route</div></div>';
  for(const [p,seq] of routes){
    h+='<div class="proute" style="opacity:'+(0.26+0.74*(p/pTop)).toFixed(2)+'">';
    for(const c of seq) h+='<div class="pcell" title="'+(NAME[c]||c)+'">'+flag(c,1)+'<b>'+c+'</b></div>';
    h+='<div class="pprob">'+pcr(p)+'</div></div>';
  }
  document.getElementById('paths').innerHTML=h;
}

/* ---------- shell ---------- */
let curView='groups';
function show(which){
  curView=which;
  for(const [id,v] of [['groups','groups'],['bracket','bracket'],['paths','paths']]) document.getElementById(id).style.display = which===v?'':'none';
  document.getElementById('bGroups').classList.toggle('on',which==='groups');
  document.getElementById('bBracket').classList.toggle('on',which==='bracket');
  document.getElementById('bPaths').classList.toggle('on',which==='paths');
  document.getElementById('hint').textContent = which==='groups'
    ? 'Rows fade with each team’s chance to reach the knockouts. Click a team for its full first-opponent breakdown.'
    : which==='bracket'
    ? 'Every slot shows its most likely occupant, faded by how likely it is to be there. Click a match to reveal each slot’s candidates; click a candidate to pin that team as champion.'
    : 'Pick a team to see its route to the title — opponent odds at each round, and the chance of getting there. Pinning a champion in the Bracket view carries over here.';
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
    print(f"OK: wrote index.html ({len(html):,} bytes, {len(model['ratings'])} ratings)")


if __name__ == "__main__":
    main()
