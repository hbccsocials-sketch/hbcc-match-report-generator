"""HBCC statistics: conservative scorecard extraction and pure leaderboard calculations."""
import re
import uuid
import json
from collections import defaultdict
from datetime import date

CATEGORIES = ("Men's", "Women's", "Boys", "Girls")
class ScorecardError(ValueError):
    pass

def uid(x):
    try:
        return str(uuid.UUID(str(x)))
    except (ValueError, TypeError, AttributeError):
        return None

def name(obj):
    if isinstance(obj, str):
        return obj.strip()
    if isinstance(obj, dict):
        for k in ('fullName','displayName','playerName','participantName','name','teamName','shortName','playerShortName'):
            if isinstance(obj.get(k), str) and obj[k].strip():
                return obj[k].strip()
        for k in ('player','participant','team','person'):
            n = name(obj.get(k))
            if n: return n
    return ''

def norm(s):
    return re.sub(r'[^a-z0-9]', '', str(s or '').lower())

def category(label):
    s = str(label).lower()
    if re.search(r"\b(women|womens|women's)\b", s): return "Women's"
    if re.search(r"\b(men|mens|men's)\b", s): return "Men's"
    if re.search(r"\b(girls|girl)\b", s): return 'Girls'
    if re.search(r"\b(boys|boy)\b", s): return 'Boys'
    return None

def num(value):
    if isinstance(value, bool) or value is None: return None
    try:
        n = float(value)
        return int(n) if n >= 0 and n.is_integer() else None
    except (ValueError, TypeError, OverflowError): return None

def legal_balls(row):
    for k in ('legalBallsBowled','ballsBowled','numberOfBallsBowled'):
        if k in row and num(row[k]) is not None: return num(row[k])
    # Cricket overs are base six, NOT a decimal fraction.
    s = str(row.get('oversBowled') or '0' if row.get('oversBowled') is not None else '')
    m = re.fullmatch(r'(\d+)(?:\.([0-5]))?', s)
    return int(m[1])*6 + int(m[2] or 0) if m else None

def person(row):
    if not isinstance(row, dict): return None
    nested = [row.get(k) for k in ('player','participant') if isinstance(row.get(k), dict)]
    # Prefer enduring player ID; never merge by name or scorecard-row ID.
    pid = next((v for obj in [row]+nested for k in ('playerId','participantId') if (v:=uid(obj.get(k)))), None)
    if not pid:
        pid = next((v for obj in nested if (v:=uid(obj.get('id')))), None)
    n = next((name(obj) for obj in nested if name(obj)), '') or name(row)
    if not pid or not n or '*' in n or any(x in n.casefold() for x in ('private player','anonymous','hidden player')): return None
    return pid, n

def dismissal(row):
    # Verified public response has dismissalType (e.g. "LBW") as well as
    # dismissalText (e.g. "lbw: [bowler]"). Prefer the structured enum.
    def classify(value):
        text=norm(value)
        if text in ('dnb','didnotbat','didnotbatyet','absent','absenthurt'): return 'dnb'
        if text in ('no','notout','rtno','retirednotout','retiredhurt'): return 'notout'
        if text in ('b','c','lbw','ro','st','hw','rtout','caught','bowled','runout','stumped','hitwicket','retiredout','timedout','obstructingthefield','handledtheball','hitballtwice','caughtandbowled','caughtbowled'):
            return 'out'
        if any(text.startswith(x) for x in ('caught','bowled','legbefore','runout','stumped','hitwicket','retiredout','cby','bby')): return 'out'
        if re.match(r'^\s*(?:c|b|st|lbw|ro|hw)\s*:',str(value or '').lower()): return 'out'
        return 'unknown'
    for key in ('dismissalType','dismissalText','howOut'):
        result=classify(row.get(key))
        if result!='unknown': return result
    # Boolean flags are only a fallback; a DNB row can have isOut=false.
    if isinstance(row.get('isOut'), bool): return 'out' if row['isOut'] else 'notout'
    if isinstance(row.get('isNotOut'), bool): return 'notout' if row['isNotOut'] else 'out'
    return 'unknown'

def walk(value):
    if isinstance(value, dict):
        yield value
        for v in value.values(): yield from walk(v)
    elif isinstance(value,list):
        for v in value: yield from walk(v)

def teams(detail):
    result={}
    for obj in (detail, detail.get('matchSummary') or {}, detail.get('match') or {}):
        if not isinstance(obj,dict): continue
        candidates=[]
        for k in ('teams','teamSummaries'):
            if isinstance(obj.get(k),list): candidates += obj[k]
        for k in ('homeTeam','awayTeam','homeTeamSummary','awayTeamSummary'):
            if isinstance(obj.get(k),dict): candidates.append(obj[k])
        for t in candidates:
            if not isinstance(t,dict): continue
            tid=uid(t.get('teamId') or t.get('id') or t.get('clubTeamId'))
            if tid:
                if tid not in result: result[tid]=dict(t)
                else: result[tid].update(t)
    return result

def batting_team(inn, team_map):
    for k in ('battingTeam','battingTeamSummary','team','teamSummary'):
        v=inn.get(k)
        if isinstance(v,dict):
            tid=uid(v.get('teamId') or v.get('id'))
            if tid in team_map: return tid
    tid=uid(inn.get('battingTeamId') or inn.get('teamId'))
    if tid in team_map: return tid
    label=next((name(inn.get(k)) for k in ('battingTeam','battingTeamSummary','team','teamSummary','battingTeamName','teamName') if name(inn.get(k))), '')
    matches=[tid for tid,t in team_map.items() if label and norm(name(t))==norm(label)]
    return matches[0] if len(matches)==1 else None

def state(detail):
    summary=detail.get('matchSummary') or {}
    values=[norm(o.get(k)) for o in (detail,summary) if isinstance(o,dict) for k in ('status','matchStatus','matchState','resultType')]
    if any(v in ('cancelled','canceled','matchcancelled','matchcanceled','cancellation') for v in values): return 'cancelled'
    result_text=str(summary.get('resultText') or detail.get('resultText') or '').strip().lower()
    if re.fullmatch(r'(match )?cancelled[.!]?|(match )?canceled[.!]?',result_text): return 'cancelled'
    if any(v in ('completed','complete','final','finalised','finalized','matchcompleted','finished','abandoned','washout','washedout','noresult','resultconfirmed','resultentered') for v in values): return 'completed'
    return 'unverified'

def extract(detail, fixture, observed_at):
    mid=uid(fixture.get('id')); tid=uid(fixture.get('team_id'))
    cat=fixture.get('category') or category(fixture.get('grade'))
    day=date.fromisoformat(str(fixture.get('date'))).isoformat()
    if not mid or not tid or cat not in CATEGORIES: raise ScorecardError('Unmapped match or team')
    team_map=teams(detail)
    if len(team_map)!=2 or tid not in team_map: raise ScorecardError('Cannot verify exact HBCC team and opponent')
    # Reject explicit response ID mismatch.
    summary=detail.get('matchSummary') or {}
    mid_actual=uid(summary.get('matchId') or summary.get('id') or detail.get('matchId') or detail.get('id'))
    if mid_actual and mid_actual!=mid: raise ScorecardError('Match ID mismatch')
    status=state(detail)
    if status=='unverified': raise ScorecardError('Match not verifiably final')
    base=dict(id=f'{mid}_{tid}',match_id=mid,team_id=tid,team=str(fixture.get('grade')),category=cat,match_date=day,observed_at=observed_at,status=status)
    if status=='cancelled':
        return {**base,'payload':{'players':{},'batting':[],'bowling':[],'warnings':[]}}
    players={}; bats=[]; bowls=[]; warnings=[]; seen=set(); innings_count=0
    roster_names={}
    def add(row):
        p=person(row)
        if p: players[p[0]]=roster_names.get(p[0],p[1])
        return p
    # The verified response has root.teams[].players and a distinct
    # nonPlayingMembers list. In that shape "players" is the match lineup,
    # not a general club squad. Never infer a lineup from generic squads.
    team=team_map[tid]
    roster=False
    roster_unidentified=0
    if isinstance(team.get('players'),list) and team['players'] and isinstance(team.get('nonPlayingMembers'),list):
        lineup=team['players']
        roster=True
        for row in lineup:
            p=person(row)
            if p:
                roster_names[p[0]]=p[1]
                players[p[0]]=p[1]
            else: roster_unidentified+=1
    else:
        for key in ('lineup','lineUp','playingXI','selectedPlayers','teamSelection','teamSelections','selectedParticipants'):
            rows=team.get(key)
            if isinstance(rows,dict):
                rows=next((rows.get(k) for k in ('players','participants','selectedPlayers') if isinstance(rows.get(k),list)),None)
            if isinstance(rows,list) and rows:
                roster=True
                for row in rows:
                    p=person(row)
                    if p:
                        roster_names[p[0]]=p[1]
                        players[p[0]]=p[1]
                    else: roster_unidentified+=1
                # Prefer a single explicit lineup over merging duplicate selections.
                break
    if not roster: warnings.append('No explicit playing XI; matches played based on scorecard participation.')
    if roster_unidentified: warnings.append(f'{roster_unidentified} masked or unidentified playing-lineup rows excluded.')
    skipped=0
    for inn in walk(detail):
        if not isinstance(inn.get('batting'),list) or not isinstance(inn.get('bowling'),list): continue
        sig=json.dumps(inn,sort_keys=True,default=str)
        if sig in seen: continue
        seen.add(sig)
        batting_tid=batting_team(inn,team_map)
        if not batting_tid: raise ScorecardError('Cannot establish batting side for every innings')
        innings_count+=1
        # Bowling belongs to the other team. Identity must match exact verified side.
        if batting_tid==tid:
            for row in inn['batting']:
                if not isinstance(row,dict): continue
                p=add(row)
                if not p: skipped+=1; continue
                d=dismissal(row)
                if d=='dnb': continue
                runs=num(row.get('runsScored'))
                if runs is None:
                    raise ScorecardError('Visible batting row lacks runs; existing snapshot retained')
                balls=num(row.get('ballsFaced'))
                if balls==0 and runs>0: balls=None
                bats.append(dict(player_id=p[0],innings=innings_count,runs=runs,balls=balls,dismissal=d))
        else:
            for row in inn['bowling']:
                if not isinstance(row,dict): continue
                p=add(row)
                if not p: skipped+=1; continue
                w=num(row.get('wicketsTaken')); r=num(row.get('runsConceded')); b=legal_balls(row)
                if w is None or r is None:
                    raise ScorecardError('Visible bowling row lacks wickets or runs; existing snapshot retained')
                nb=num(row.get('noBalls'))
                if w==0 and r==0 and (b is None or b==0) and not nb: continue
                bowls.append(dict(player_id=p[0],innings=innings_count,wickets=w,runs=r,balls=b,no_balls=nb))
            for row in inn.get('fielding',[]) or []: add(row)
    if not innings_count: raise ScorecardError('No verified innings; existing record retained')
    if not players: raise ScorecardError('No visible identified players; existing record retained')
    if skipped: warnings.append(f'{skipped} masked or unidentified scorecard rows excluded.')
    if any(x['balls'] is None or x['dismissal']=='unknown' for x in bats): warnings.append('Some batting rates or dismissal statuses missing.')
    if any(x['balls'] is None for x in bowls): warnings.append('Some bowling legal-ball totals missing.')
    return {**base,'payload':dict(players=players,batting=bats,bowling=bowls,warnings=sorted(set(warnings)))}

def needs_no_balls_backfill(record):
    # Only old snapshots lacking this field need a migration fetch.
    # New snapshots with an explicit null reflect missing source data.
    return record.get('status')=='completed' and any(
        'no_balls' not in row for row in record.get('payload',{}).get('bowling',[])
    )

def leaderboards(rows, categories=CATEGORIES, minimum=1, bat_sort='Runs', bowl_sort='Wickets', *, min_runs=0, min_wickets=0, min_bat_innings=1, min_bowl_innings=1, min_bowl_overs=0, limit=10):
    players={}; bat=[]; bowl=[]
    for match in sorted(rows,key=lambda r:(r['match_date'],r['id'])):
        if match['status']!='completed' or match['category'] not in categories: continue
        p=match['payload']
        for pid,n in p['players'].items():
            a=players.setdefault(pid,dict(name=n,matches=set(),bat=[],bowl=[]))
            a['name']=n; a['matches'].add(match['match_id'])
        for kind, target in (('batting',bat),('bowling',bowl)):
            for r in p[kind]:
                pid=r['player_id']
                if pid not in players: continue
                players[pid]['bat' if kind=='batting' else 'bowl'].append(r)
                target.append({**r,'Player':p['players'][pid],'Team':match['team'],'Date':match['match_date'],'Match ID':match['match_id']})
    def div(a,b): return a/b if b else None
    batting=[]; bowling=[]
    for pid,p in players.items():
        m=len(p['matches'])
        if m<minimum: continue
        common={'Player':p['name'],'Matches played':m}
        b=p['bat']; o=p['bowl']
        if b:
            runs=sum(x['runs'] for x in b)
            # Strike rate uses only innings with usable deliveries. Exclude
            # both the runs and balls of incomplete innings from the ratio,
            # not from total runs, match counts or batting average.
            sr_innings=[x for x in b if num(x['balls']) is not None and not (num(x['balls'])==0 and x['runs']>0)]
            sr_runs=sum(x['runs'] for x in sr_innings)
            sr_balls=sum(num(x['balls']) for x in sr_innings)
            outs=sum(x['dismissal']=='out' for x in b)
            sr=div(sr_runs*100,sr_balls)
            avg=div(runs,outs) if all(x['dismissal']!='unknown' for x in b) else None
            if runs>=min_runs and len(b)>=min_bat_innings:
                batting.append({**common,'Innings':len(b),'Runs':runs,'Strike rate':sr,'Average':avg,'SR innings used':f'{len(sr_innings)}/{len(b)}'})
        if o:
            w=sum(x['wickets'] for x in o); r=sum(x['runs'] for x in o)
            verified=[num(x['balls']) for x in o if num(x['balls']) is not None]
            deliveries=sum(verified)
            complete=len(verified)==len(o)
            sr=div(deliveries,w) if complete else None
            economy=div(r*6,deliveries) if complete else None
            no_balls=[num(x.get('no_balls')) for x in o]
            nb_total=sum(no_balls) if all(x is not None for x in no_balls) else None
            # A whole-over minimum uses legal balls, not decimal overs.
            # Known deliveries are a conservative lower bound if some are missing.
            if w>=min_wickets and len(o)>=min_bowl_innings and deliveries>=6*min_bowl_overs:
                overs=f'{deliveries//6}.{deliveries%6}'+('' if complete else '+') if verified else None
                bowling.append({**common,'Innings':len(o),'Overs bowled':overs,'Wickets':w,'Strike rate':sr,'Average':div(r,w),'Economy rate':economy,'No balls':nb_total,'_overs_balls':deliveries if complete else None})
    def rank(items,key,lower=False,secondary='Runs'):
        vals=[r for r in items if r[key] is not None]
        vals.sort(key=lambda r:((r[key] if lower else -r[key]),-r[secondary],-r['Matches played'],r['Player'].casefold()))
        return vals[:limit]
    batting=rank(batting,bat_sort)
    bowling=rank(bowling,'_overs_balls' if bowl_sort=='Overs bowled' else bowl_sort,bowl_sort in ('Strike rate','Average','Economy rate'),'Wickets')
    for row in bowling: row.pop('_overs_balls',None)
    scores=sorted(bat,key=lambda r:(-r['runs'],r['dismissal']!='notout',r['Date'],r['Player']))[:limit]
    figures=sorted((r for r in bowl if r['wickets']>0),key=lambda r:(-r['wickets'],r['runs'],r['Date'],r['Player']))[:limit]
    return {'Batting':batting,'Bowling':bowling,
        'Best scores':[{'Player':r['Player'],'Score':str(r['runs'])+('*' if r['dismissal']=='notout' else ''),'Team':r['Team'],'Date':r['Date'],'Innings':r['innings'],'Match ID':r['Match ID']} for r in scores],
        'Best figures':[{'Player':r['Player'],'Figures':f"{r['wickets']}/{r['runs']}",'Team':r['Team'],'Date':r['Date'],'Innings':r['innings'],'Match ID':r['Match ID']} for r in figures]}
