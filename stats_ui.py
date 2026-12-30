"""Streamlit integration; all PlayCricket imports are explicit or reuse existing requests."""
import csv
import json
import re
from collections import Counter
import io
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import streamlit as st
import club_stats as cs


# Public HBCC Teams directory, verified 29 December 2026.
# https://play.cricket.com.au/club/hawthorn-boroondara-cricket-club/ee67af47-8ad8-eb11-a7ad-2818780da0cc?tab=teams
# Team-stream labels, not individual player gender. Mixed juniors are Boys;
# Senior mixed T20 is Men's. All Abilities deliberately omitted.
DIRECTORY = """
[Summer 2026/27]
Women's|Women's 1st XI|9b70ae63-142e-492b-b266-f42590204e93|121436ac-b8db-40c5-9fdc-2bac4439419a
Women's|Women's 2nd XI|71054210-a0e9-46ef-aa44-44c5b7bdff97|9fc4af1a-c13a-4f23-9a0e-8cf10915843d
Men's|Men's 1st XI|f5b98728-e7b2-40e6-af73-ac2eae56cedf|94ced5f2-a9f0-4ab3-b8aa-c3d0a643deab
Men's|Men's 2nd XI|d67df9f0-a982-461f-b0ee-4aa6bd89b6a6|74392aeb-a39d-4f11-9d34-8bff6ca4690d
Men's|Men's 3rd XI|5e75167c-a2b6-49e4-8e3e-ee308a415204|5bd6f18c-b7f5-4153-8698-17ef26a87800
Men's|Men's 4th XI|08850a6a-6343-4518-bf55-1cf23123382f|7aaa499c-8f46-4289-86b4-9cced14d5989
Men's|Men's 5th XI|491395bf-4a1b-498b-8e20-49bdd9fc112f|16e6e08f-1b80-4a18-9e70-186a0ae0893f
Men's|Men's 6th XI|576cc3b9-8a3b-4fe2-8e8e-e70a1aee0708|8dd03070-4aa5-4ed9-9122-177a4fc5816a
Men's|Men's Over 40s 1st XI|30f3da7c-1e66-41ea-9ae1-9fe5691eecc1|25587b62-d7c6-4916-a2ed-6b42fed0434a
Men's|Men's Over 50s 1st XI|9a0cd4bf-0ad5-4a15-acd3-e7d781c6e76a|1b9fb198-ddc4-4117-a183-3bee9fae7d94
Men's|Men's Sunday 1st XI|b5df35ef-35b6-41c0-b736-40c51839acdb|2ba73357-c3fd-41af-a9df-6648e8d7112b
Men's|Men's Sunday 2nd XI|4a84a74b-f201-481a-93a9-cc61dd14cad0|018cab89-ff43-4cac-8d1a-c96ee5579b39
Boys|U10 Mixed Blue|45448d9b-b629-4f56-9a55-614e55eac72e|f7b470ca-4fb9-424c-934c-49deb941eb84
Boys|U10 Mixed Downing|45448d9b-b629-4f56-9a55-614e55eac72e|907bf8dd-abb6-4b62-9b64-a7d4ab07c9ad
Boys|U10 Mixed Hastie|ce777653-f3aa-4dfa-953e-0a4a5864c882|31f4c4cd-566d-44e5-8843-64fbf6743a63
Boys|U10 Mixed Josephs|ce777653-f3aa-4dfa-953e-0a4a5864c882|c854024d-d82d-41b0-9743-6e0543162a76
Boys|U10 Mixed Noble|45448d9b-b629-4f56-9a55-614e55eac72e|8fffbe52-f98e-4df2-9916-13417e5bd37e
Boys|U10 Mixed Red|b9116106-e543-467f-ba4e-b4314f8ef055|f71cff27-1f0e-4076-b713-a1d37c70476b
Boys|U10 Mixed Tongue|b9116106-e543-467f-ba4e-b4314f8ef055|f897256e-f842-478e-a70d-32c51d067fd2
Boys|U12 Mixed|04e481d1-1d63-4fab-b3cd-fab36751cc43|48b829f0-c631-4b08-83fd-df1714475239
Boys|U12 Mixed Blue|b0737356-0315-4d24-a5ad-7abc827d9322|80ad9c80-ee52-4f0e-b224-11ab7ba986b4
Boys|U12 Mixed Red|bd245896-46b6-4783-a3c5-01e9dadcc6a8|2f5dfecb-8c57-4efa-b6a3-f083f350926d
Boys|U12 Mixed Shah|e2483b22-d788-49e2-8d2e-3b35395579be|7635f68f-8083-4dcd-b7b8-5745f9348c5b
Boys|U14 Mixed|3ca05794-a55c-425c-b55b-89e2bd830eaa|c14dd7da-5a0e-40df-b5e6-bb430f1ae2d8
Boys|U14 Mixed Blue|be47bf4f-7d06-47da-a02d-3f60ae90b71a|690bfc44-11f9-4dbb-9998-4cd3623d58db
Boys|U14 Mixed Gold|deef908c-502b-4545-9086-7ae9d2fe8e69|3bef647b-dc4e-4c9e-8093-788644b951ed
Boys|U14 Mixed Red|deef908c-502b-4545-9086-7ae9d2fe8e69|17b93cc1-5a9e-4e79-bde9-f49e3f69ccca
Boys|U16 Mixed|b29e73ec-0078-42ed-81c1-51e3a17c374c|5110bf31-5629-4b9e-8d70-02b53e4ec82d
Boys|U12 100 Hurricanes|f4bcdad1-eaed-4c8d-88be-9b504dcf0f72|0308a10a-76b7-4cdc-a2e3-4087aa2d1634
Boys|U12 100 Renegades|f4bcdad1-eaed-4c8d-88be-9b504dcf0f72|69cef202-aa28-4ddc-87c5-1fcffe200b74
Boys|U12 100 Stars|f4bcdad1-eaed-4c8d-88be-9b504dcf0f72|624c2870-450e-43d2-9d23-f9a8b0e0a931
Boys|U12 100 Super Kings|f4bcdad1-eaed-4c8d-88be-9b504dcf0f72|ec8e8ec8-0cfc-4d3c-8996-f61861b0481b
Girls|U12 Girls Pink|3b47339c-5aac-4efc-acb4-6f237de1f51a|030d359e-ac58-4314-b44d-c124350bec6a
Girls|U12 Girls Purple|3b47339c-5aac-4efc-acb4-6f237de1f51a|fd612429-25ff-4768-b2b5-eae514f63016
Boys|U14 Mixed 100 Blue|c03a9ed9-e9d3-4421-b1cd-4d583f85a5a6|98a26534-1d7f-4da6-a218-ccfab3a996cf
Boys|U14 Mixed 100 Gold|c03a9ed9-e9d3-4421-b1cd-4d583f85a5a6|f7fa12de-5a2e-4f59-bd53-51c5400ffd14
Boys|U14 Mixed 100 Red|c03a9ed9-e9d3-4421-b1cd-4d583f85a5a6|5f2c47db-b6e6-441f-9f9f-0b81b04b9f15
Girls|U15 Girls Pink|a55b70a9-4261-4fde-bc3f-ef8623234c64|83090429-7ba6-483e-a235-3f4dba2310b0
Girls|U17 Girls|fc8a17b5-bc0f-4879-826e-9cc341e7c1b6|7ec408ec-3d1e-47d8-817f-865c4990b53e
Men's|Senior T20 (Mixed)|9d564fbf-9bd1-4a93-a97c-254f82cf4bdb|41a33dcd-c6f6-4271-97bf-0c2aff466941
[Winter 2026]
Men's|Winter Senior Men|3464fb96-000f-4c5c-897f-018604770774|458bac2f-3ec7-4c63-a35b-d5d334b34fd4
Girls|Winter U14 Girls|fc4869fc-dfd1-4cdd-bd95-7b7d7c943bc1|3c10af4a-0258-47d4-8337-7f9cccc6aae7
[Summer 2025/26]
Boys|100 U12 Blue|8e472127-c4a4-4bbe-9011-e83cbed17db7|263483f6-a32c-445a-9505-7f771506cf40
Boys|100 U12 Red|8e472127-c4a4-4bbe-9011-e83cbed17db7|c3ed93d2-7a9f-4240-b97b-aa54efacf0a3
Boys|100 U14 Red|dce364b9-7ca5-40e2-98a5-4bddb44c0632|2289f851-b568-47be-a549-c064c11778d3
Boys|U12 Barker|88799a05-2cca-4ca9-a6ba-fa947fc7a47b|3380f30d-1e6e-43f9-8045-198cfdc683e2
Boys|U14 Bate|afec65c3-f104-4bca-95a4-ac4812ac1b9d|8e2f10ca-369e-44a5-a59b-f1e6c591b248
Boys|U16 Bellis|cec02e26-ffe5-4e57-8f20-fc6240f69d40|a26e2adf-93b2-4717-9992-594fd872ed60
Boys|U12 Frampton|b0a67312-a79a-420f-8734-80011f03e0bc|8cff24ea-117e-4779-9dd6-6c81dfb0a3ed
Girls|U12 Girls|47806b52-8b05-43ff-9339-a12597e50d5b|c22d4e16-5dbb-482a-9a44-77177c5303df
Girls|U15 Girls|aeeda640-bbb0-466c-8107-3e20feba3e15|0ddaee25-804f-4e03-aa18-2c20e12259df
Men's|Men's 1st XI|997807f0-416d-4252-9944-d2da24d32759|16d8ca63-9af1-4443-ac15-3cb318f8d8d7
Men's|Men's 2nd XI|29ee085f-c2cf-4db1-8144-dbb56a72837d|1221e51c-77bb-49fd-97c3-fd698adee9ec
Men's|Men's 3rd XI|d6864396-3cd3-450d-ac65-7b5e4cd259a7|64810ded-9766-4889-8e19-8150a565a505
Men's|Men's 4th XI|ace6c4cc-9e92-425b-9d44-ce4bd6393f1d|041e6f97-c91e-48e4-b2fe-f485a533b0c5
Men's|Men's 5th XI|c224b938-0727-4782-8d89-e13007b331de|bfdb2396-03c8-47d7-85cf-52caa58cad4c
Men's|Men's 6th XI|9985ddf8-1129-4a5c-a811-a5dc127a7210|b8aab7b7-af73-4302-b012-cf9efea8c0c0
Men's|Men's Over 40s 1st XI|5f265ff9-946d-4081-8226-8b054b723149|10229af0-a220-4e27-a85e-c9644045e4a1
Men's|Men's Over 50s 1st XI|03e2b385-ac86-4e88-a46f-55c0de76b1a9|dc3f1502-212f-4f7f-bd76-6e582822b81c
Girls|Girls Stage 1|d72c4f4b-1722-4ebb-94cc-bbef91cf4f19|fd91920a-5502-428f-935b-35e6a79c9da3
Girls|Girls Stage 3|fe51b5f1-794e-42d9-a744-7cfbde840388|d015082d-f60b-40a7-b98a-501f3840b0ba
Men's|Men's Sunday 1st XI|ff32f7ef-4c75-41c2-931b-4b653c3cd344|d2a62577-aa64-4256-9af3-d68991db3c91
Men's|Men's Sunday 2nd XI|4f49db18-c7f5-41aa-82d4-535df1013233|c4e8071e-0c63-4c0d-8db0-fc548aed18c4
Boys|U12 Jackson|f2f626a1-e1f9-45cf-9794-049f061c6aa1|48f0ce77-e199-40aa-96d7-57fb7047da2f
Boys|U14 Martin|48f42fea-f0c5-487c-8843-26c6bef1e6ec|d8494663-f2f9-4c80-a1c8-d02afad91cba
Boys|U14 Orr|a9d024b7-86b5-4df9-9237-43dbf406dca7|1ed322c7-b738-4c07-943b-b57fb98a1760
Boys|U10 Saturday Gold|9a981362-8d1f-49ef-884f-cbed59baccda|35b46686-515e-4757-80b2-af05108b92ee
Boys|U12 Smith|a874919f-0cd1-4d55-a571-3dc2e603133a|55072112-9e6d-424f-a6e1-3b1c3368178b
Boys|U10 Sunday Blue|3c0a3489-55d3-4246-9544-706aab67ac7a|f40f81a5-0a65-4fe4-8c2b-a0917d564be7
Boys|U10 Sunday Gold|906fd66c-7d7f-47b4-ba37-591062aaec19|cb7cf19c-14b8-4912-a8db-efff62b222fa
Boys|U10 Sunday Green|3c0a3489-55d3-4246-9544-706aab67ac7a|f480905b-11c6-4d54-8014-7987f1b440d8
Boys|U10 Sunday Purple|ab242da3-e9f5-4015-8f01-0fdc42519212|54b5b84a-6c88-41d5-bd0e-040ad9188fc3
Boys|U10 Sunday Red|ab242da3-e9f5-4015-8f01-0fdc42519212|4a5cf53d-c888-40b3-ac21-c5d6fbf2bc6e
Men's|Senior T20 (Mixed)|1ba55bb9-3e8b-4d24-9c87-479a36256196|0248677e-2c78-4d78-ac8d-8988ce75a5d7
Boys|U16 Tongue|be8dca56-30f3-4647-b481-ff90b2b577cf|45d48f4a-2fc2-45fb-bc88-fbb88de56901
Boys|U14 Van Zuyden|11131666-f0e7-41a1-9755-4262fa99506b|549c505e-d93e-4660-bcd9-dddc41f273ba
Boys|U14 Wilkinson|79d30132-d02b-4ffb-b909-b36a05861340|0cb9efc2-6cc1-4132-8ac5-8bba86fce75a
"""
SEASON_WINDOWS = {
    'Summer 2025/26': (date(2025,7,1),date(2026,6,30)),
    'Winter 2026': (date(2026,1,1),date(2026,12,31)),
    'Summer 2026/27': (date(2026,7,1),date(2027,6,30)),
}

def directory_rows():
    rows={}
    for line in DIRECTORY.strip().splitlines():
        if line.startswith('['):
            season=line[1:-1]; continue
        c,t,g,tid=line.split('|')
        if c not in cs.CATEGORIES or cs.uid(g)!=g or cs.uid(tid)!=tid:
            raise ValueError('Invalid club directory mapping')
        key=g+'_'+tid
        if key in rows: raise ValueError('Duplicate directory mapping')
        rows[key]=dict(id=key, grade_id=g,team_id=tid,team=t,category=c,season=season)
    return rows

def group_grades(mappings,start,end,categories):
    groups={}
    for r in mappings.values():
        if r['category'] not in categories: continue
        window=SEASON_WINDOWS.get(r.get('season'))
        if window and (end<window[0] or start>window[1]): continue
        groups.setdefault(r['grade_id'],[]).append(r)
    return groups

def discover_grade(gid,mappings,start,end):
    """One cached grade fetch, all known HBCC sides in that grade."""
    found={}
    by_team={r['team_id']:r for r in mappings}
    payload=paced_fetch(fetch_grade,gid)
    if not isinstance(payload,(dict,list)):
        raise ValueError('Unexpected grade response')
    for record in matches_from(payload):
        tids={str(t.get('teamId') or t.get('id') or t.get('clubTeamId')) for t in team_objects(record)}
        for tid in tids.intersection(by_team):
            r=by_team[tid]
            f=fixture_of(record,r['team'],tid)
            mid=cs.uid(f.get('id'))
            if not mid or not f.get('date') or not str(start)<=f['date']<=str(end): continue
            key=mid+'_'+tid
            found[key]=dict(id=key,match_id=mid,team_id=tid,team=r['team'],category=r['category'],
                match_date=f['date'],fixture_status=str(f.get('status') or ''),checked_at=datetime.now(timezone.utc).isoformat())
    if found: upsert('hbcc_stats_fixtures',list(found.values()))
    return len(found)

def today_local():
    return datetime.now(ZoneInfo('Australia/Melbourne')).date()

def configure(sb_ready, sb_request, sb_upsert, grades, grade_matches, collect_matches, fixture_from, detail_fetch, dates_of, teams_of):
    global ready, request, upsert, defaults, fetch_grade, matches_from, fixture_of, fetch_detail, scheduled_dates, team_objects
    ready,request,upsert,defaults,fetch_grade,matches_from,fixture_of,fetch_detail,scheduled_dates,team_objects = (
        sb_ready,sb_request,sb_upsert,grades,grade_matches,collect_matches,fixture_from,detail_fetch,dates_of,teams_of)

@st.cache_data(ttl=120,show_spinner=False)
def db_rows(table,start=None,end=None):
    result=[]; offset=0
    while True:
        params={'select':'*','order':'id.asc','limit':500,'offset':offset}
        if start and end: params['and']=f'(match_date.gte.{start},match_date.lte.{end})'
        page=request('GET','/rest/v1/'+table,params=params).json()
        if not isinstance(page,list): raise RuntimeError('Unexpected database response')
        result.extend(page)
        if len(page)<500: break
        offset+=len(page)
    return result

def registry():
    rows={}
    for label,(gid,tid) in defaults.items():
        c=cs.category(label)
        if c: rows[gid+'_'+tid]=dict(id=gid+'_'+tid,grade_id=gid,team_id=tid,team=label,category=c)
    rows.update(directory_rows())
    for row in db_rows('hbcc_stats_grades'):
        if row.get('category') in cs.CATEGORIES:
            rows[row['id']]={**rows.get(row['id'],{}),**row}
    return rows

def matching_mapping(fixture):
    tid=str(fixture.get('team_id') or '')
    mappings=[r for r in registry().values() if r['team_id']==tid]
    exact=[r for r in mappings if r['grade_id']==fixture.get('grade_id')]
    if len(exact)==1: return exact[0]
    labelled=[r for r in mappings if r['team']==fixture.get('grade')]
    if labelled and len({(r['category'],r['team']) for r in labelled})==1: return labelled[0]
    if mappings and len({(r['category'],r['team']) for r in mappings})==1: return mappings[0]
    raise cs.ScorecardError('Team ID not uniquely registered in Club Statistics')

def observe(detail,fixture,observed_at):
    """Called on existing content requests; never queries PlayCricket."""
    if not ready(): return False
    mapping=matching_mapping(fixture)
    fixture={**fixture,'grade':mapping['team'],'category':mapping['category']}
    # Prefer the actual schedule returned by the fresh match detail over cached fixture date.
    summary=detail.get('matchSummary') or {}
    dates=scheduled_dates(summary) or scheduled_dates(detail)
    if dates: fixture['date']=str(dates[0])
    snap=cs.extract(detail,fixture,observed_at)
    seen=st.session_state.setdefault('hbcc_stats_observed',{})
    if seen.get(snap['id'])==observed_at: return False
    changed=request('POST','/rest/v1/rpc/hbcc_stats_replace_snapshot',json_data={'snapshot':snap},content_type='application/json').json()
    seen[snap['id']]=observed_at
    if changed: db_rows.clear()
    return bool(changed)

def opportunistic(detail,mid,observed_at,fixture=None):
    # Collect all configured sides for internal HBCC matches; never infer an opponent from names.
    fixtures=[f for f in st.session_state.get('fixtures',[]) if f.get('id')==mid]
    if fixture and fixture.get('id')==mid: fixtures.append(fixture)
    if not fixtures: return
    by_team={f.get('team_id'):f for f in fixtures}
    if cs.state(detail)=='unverified': return
    for f in by_team.values():
        try: observe(detail,f,observed_at)
        except Exception as exc:
            # A new optional feature must not break existing reports.
            st.session_state['hbcc_stats_last_capture_error']=str(exc)

def csv_bytes(rows):
    if not rows: return b''
    out=io.StringIO(); w=csv.DictWriter(out,fieldnames=list(rows[0]))
    w.writeheader()
    # Prevent spreadsheet formula injection from names.
    for row in rows:
        w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for k,v in row.items()})
    return out.getvalue().encode('utf-8-sig')

def period():
    today=today_local()
    mode=st.radio('Reporting period',['Calendar year','Custom dates','Season date window'],horizontal=True,key='stats_period')
    if mode=='Calendar year':
        year=st.number_input('Calendar year',min_value=1900,max_value=today.year,value=today.year,step=1,key='stats_year')
        return date(int(year),1,1),date(int(year),12,31)
    if mode=='Season date window':
        st.caption('Date-based July–June window; not an official competition season filter.')
        y=st.number_input('Season starting year',min_value=1900,max_value=today.year,value=today.year if today.month>=7 else today.year-1,step=1,key='stats_season')
        return date(int(y),7,1),date(int(y)+1,6,30)
    l,r=st.columns(2)
    return l.date_input('From',date(today.year,1,1),key='stats_from'),r.date_input('To',today,key='stats_to')

def scorecard_diagnostic(detail, record, observed_at):
    """Schema-only report. Do not export player names, UUIDs, secrets or raw source data."""
    target=record['team_id']
    objects={}
    row_checks={}
    enum_keys={'dismissaltext','dismissaltype','howout','dismissal','dismissalstatus','status','matchstatus','matchstate','resulttype','role','playerrole'}
    safe_tokens={'not','out','did','bat','dnb','no','retired','hurt','absent','caught','bowled','run','runout','stumped','lbw','leg','before','wicket','hit','timed','obstructing','field','handled','ball','c','b','st','ro','hw','rt','rtno','rtout','completed','complete','final','cancelled','inprogress','selected','captain','player','substitute','reserve','wicketkeeper','keeper','and','by','yet','of','the'}
    def safe_enum(value):
        if isinstance(value,bool) or value is None or isinstance(value,(int,float)): return value
        if not isinstance(value,str): return type(value).__name__
        words=re.findall(r"[A-Za-z]+|[&:/()-]",value.lower())[:20]
        return ' '.join(w if w in safe_tokens or w in '&:/()-' else '[redacted]' for w in words)
    def relation(obj):
        ids=[obj.get(k) for k in ('teamId','clubTeamId','id','battingTeamId','bowlingTeamId')]
        for k in ('team','teamSummary','battingTeam','bowlingTeam'):
            v=obj.get(k)
            if isinstance(v,dict): ids.extend(v.get(f) for f in ('teamId','clubTeamId','id'))
        if target in ids:return 'HBCC'
        if any(cs.uid(v) in other for v in ids): return 'opponent'
        return 'unverified'
    tm=cs.teams(detail)
    other=set(tm)-{target}
    def visit(v,path='root',depth=0):
        if depth>24: return
        if isinstance(v,dict):
            item=objects.setdefault(path,{'count':0,'keys':{},'team_relation':Counter(),'enums':{}})
            item['count']+=1
            item['team_relation'][relation(v)]+=1
            for k,val in v.items():
                # Arbitrary object keys (e.g. UUID-indexed maps) not exported verbatim.
                key=k if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,70}',k) and not cs.uid(k) else '[dynamic_key]'
                counts=item['keys'].setdefault(key,Counter())
                counts[type(val).__name__]+=1
                if cs.norm(key) in enum_keys:
                    enum=item['enums'].setdefault(key,Counter())
                    enum[str(safe_enum(val))]+=1
                visit(val,path+'.'+key,depth+1)
            if isinstance(v.get('batting'),list) and isinstance(v.get('bowling'),list):
                side=cs.batting_team(v,tm)
                label='HBCC batting' if side==target else 'Opponent batting' if side in other else 'Unknown batting team'
                checks=row_checks.setdefault(path,[])
                data={'side':label,'batting_rows':len(v['batting']),'bowling_rows':len(v['bowling'])}
                for kind,rows in [('batting',v['batting']),('bowling',v['bowling'])]:
                    valid=[r for r in rows if isinstance(r,dict)]
                    data[kind+'_rows_with_identified_player']=sum(bool(cs.person(r)) for r in valid)
                    data[kind+'_rows_with_public_name']=sum(bool(cs.name(r)) and '*' not in cs.name(r) and not any(x in cs.name(r).casefold() for x in ('private player','anonymous','hidden player')) for r in valid)
                    if kind=='batting':
                        data['dismissal_classification']=Counter(cs.dismissal(r) for r in valid)
                        data['missing_balls_faced']=sum(cs.num(r.get('ballsFaced')) is None for r in valid)
                        data['zero_balls_positive_runs']=sum(cs.num(r.get('ballsFaced'))==0 and (cs.num(r.get('runsScored')) or 0)>0 for r in valid)
                    else: data['missing_legal_balls']=sum(cs.legal_balls(r) is None for r in valid)
                checks.append(data)
        elif isinstance(v,list):
            for child in v: visit(child,path+'[]',depth+1)
    visit(detail)
    fixture=dict(id=record['match_id'],team_id=target,grade=record['team'],category=record['category'],date=record['match_date'])
    result={}
    try:
        snap=cs.extract(detail,fixture,observed_at)
        payload=snap['payload']
        result=dict(players=len(payload['players']),batting_rows=len(payload['batting']),bowling_rows=len(payload['bowling']),warnings=payload['warnings'])
    except cs.ScorecardError as exc:
        result={'parser_error':str(exc)}
    old=record.get('payload') or {}
    return {'diagnostic_version':1,'match_id':record['match_id'],'team':record['team'],'match_date':record['match_date'],
            'response_observed_at':observed_at,'verified_team_count':len(tm),'stored_summary':{'players':len(old.get('players',{})),'batting_rows':len(old.get('batting',[])),'bowling_rows':len(old.get('bowling',[])),'warnings':old.get('warnings',[])},
            'current_parser_summary':result,'innings_checks':row_checks,'response_schema':objects}

# Classify only the two explicit parser messages for excluded identities.
# Anything unexpected remains a data-quality warning rather than being hidden.
PLAYER_EXCLUSION_MESSAGE=re.compile(r'^\d+ masked or unidentified (?:playing-lineup|scorecard) rows excluded\.$')

def split_warnings(messages):
    quality=[]; exclusions=[]
    for message in messages or []:
        if not isinstance(message,str):
            quality.append(str(message))
        elif PLAYER_EXCLUSION_MESSAGE.fullmatch(message.strip()):
            exclusions.append(message)
        else:
            quality.append(message)
    return quality,exclusions

def warning_groups(records):
    quality=[]; exclusions=[]
    for record in records:
        q,e=split_warnings(record.get('payload',{}).get('warnings',[]))
        if q: quality.append((record,q))
        if e: exclusions.append((record,e))
    return quality,exclusions

def normalize_player_name(value):
    return ' '.join(str(value or '').split()).casefold()

def parse_player_search(query):
    return {name for part in str(query or '').split(';')
            if (name:=normalize_player_name(part))}

def leaderboard_display_rows(results, names):
    # Number the complete ranked leaderboard first. Search only the output,
    # leaving original club ranks, overall statistics, and imports unchanged.
    return [
        {'Rank': pos, **{k: (round(v, 2) if isinstance(v, float) else v)
                         for k, v in row.items()}}
        for pos, row in enumerate(results, 1)
        if not names or normalize_player_name(row.get('Player')) in names
    ]

def render():
    st.header('Club Statistics')
    st.caption('HBCC only · rankings calculated from stored match performances · no PlayCricket requests when changing filters')
    if not st.session_state.get('global_admin_unlocked',False):
        st.info('Open Admin mode and log in first to use Club Statistics and its private data.')
        return
    try:
        if not ready():
            st.warning('Connect the existing Supabase project first.')
            return
        mappings=registry()
    except Exception:
        st.warning('Club Statistics is not configured. Run the included additive Supabase SQL migration first.')
        return
    start,end=period()
    if start>end:
        st.error('From date must be on or before To date.'); return
    categories=st.multiselect('Team categories',list(cs.CATEGORIES),default=list(cs.CATEGORIES),key='stats_categories')
    minimum_col,display_col=st.columns(2)
    minimum=minimum_col.number_input('Minimum matches played — cumulative leaderboards',min_value=1,max_value=500,value=5,step=1,key='stats_minimum')
    shown=display_col.selectbox('Leaderboard size',['Top 5','Top 10','Top 15','Top 20','Top 25','Top 50','Top 100','All'],index=1,key='stats_leaderboard_size')
    limit=None if shown=='All' else int(shown.split()[1])
    try:
        records=db_rows('hbcc_stats_matches',str(start),str(end))
        manifest=db_rows('hbcc_stats_fixtures',str(start),str(end))
    except Exception as exc:
        st.error('Could not retrieve stored statistics. '+str(exc)); return
    chosen=[x for x in records if x['category'] in categories]
    known=[x for x in manifest if x['category'] in categories and x['match_date']<=str(today_local())]
    captured={x['id'] for x in chosen}
    missing=[x for x in known if x['id'] not in captured and cs.norm(x.get('fixture_status')) not in ('cancelled','canceled','matchcancelled','scheduled','upcoming','notstarted','inprogress','matchinprogress','postponed')]
    active=[x for x in chosen if x['status']=='completed']
    cancelled_discovery={r['id']:r for r in known if cs.norm(r.get('fixture_status')) in ('cancelled','canceled','matchcancelled')}
    def timestamp(value):
        return datetime.fromisoformat(str(value).replace('Z','+00:00'))
    conflicting=[r for r in active if r['id'] in cancelled_discovery and timestamp(cancelled_discovery[r['id']]['checked_at'])>=timestamp(r['observed_at'])]
    quality,exclusions=warning_groups(active)
    c1,c2,c3,c4=st.columns(4)
    c1.metric('Imported matches',len({x['match_id'] for x in active}))
    c2.metric('Known outstanding scorecards',len({x['match_id'] for x in missing}))
    c3.metric('Matches with data warnings',len({r['match_id'] for r,_ in quality}))
    c4.metric('Matches with player exclusions',len({r['match_id'] for r,_ in exclusions}))
    st.caption('Player exclusions are reported separately: masked or unidentified rows are omitted from rankings. Counts are unique matches, not players; a match may appear in both warning groups.')
    if active: st.caption('Latest scorecard observation: '+max(x['observed_at'] for x in active))
    if conflicting: st.error(f'{len(conflicting)} stored completed records now have a cancelled fixture status. Refresh those matches before publishing; conflicting records are excluded from rankings.')
    conflict_ids={r['id'] for r in conflicting}
    rankable=[r for r in chosen if r['id'] not in conflict_ids]
    st.warning('Coverage is provisional: verified club directory listings and additional saved mappings are included only after scorecard import. Missing seasons, unlisted teams and unverified API pagination can leave gaps. Match counts use explicit lineups where available, otherwise verified scorecard participation. Multi-day matches are attributed to their first scheduled date.')
    if not categories:
        st.info('Select at least one team category.')
    search=st.text_input('Search player full names',placeholder='Tracey Chong; Chris Beach',key='stats_player_search',
                         help='Enter exact full names separated by semicolons. Capitalisation and extra spaces are ignored.')
    search_names=parse_player_search(search)
    if search_names:
        st.caption('Showing matching players across all qualifying results, including those outside the selected Top N. Original ranks and all other filters are retained.')
    tabs=st.tabs(['Batting','Bowling','Best scores','Best figures','Data management'])
    for i,label in enumerate(('Batting','Bowling','Best scores','Best figures')):
        with tabs[i]:
            bat_sort='Runs'; bowl_sort='Wickets'
            min_runs=0; min_wickets=0; min_bat_innings=1; min_bowl_innings=1; min_bowl_overs=0
            if label=='Batting':
                rank_col,runs_col,innings_col=st.columns(3)
                bat_sort=rank_col.selectbox('Rank by',['Runs','Matches played','Strike rate','Average'],key='stats_bat_rank')
                min_runs=runs_col.number_input('Minimum runs',min_value=0,value=0,step=1,key='stats_min_runs')
                min_bat_innings=innings_col.number_input('Minimum batting innings',min_value=1,value=1,step=1,key='stats_min_bat_innings')
            if label=='Bowling':
                rank_col,wickets_col,innings_col,overs_col=st.columns(4)
                bowl_sort=rank_col.selectbox('Rank by',['Wickets','Matches played','Strike rate','Average','Economy rate','Overs bowled','No balls'],key='stats_bowl_rank')
                min_wickets=wickets_col.number_input('Minimum wickets',min_value=0,value=0,step=1,key='stats_min_wickets')
                min_bowl_innings=innings_col.number_input('Minimum bowling innings',min_value=1,value=1,step=1,key='stats_min_bowl_innings')
                min_bowl_overs=overs_col.number_input('Minimum overs bowled',min_value=0,value=0,step=1,key='stats_min_bowl_overs')
            result=cs.leaderboards(rankable,categories,int(minimum),bat_sort,bowl_sort,min_runs=int(min_runs),min_wickets=int(min_wickets),min_bat_innings=int(min_bat_innings),min_bowl_innings=int(min_bowl_innings),min_bowl_overs=int(min_bowl_overs),limit=None if search_names else limit)[label]
            rows=leaderboard_display_rows(result,search_names)
            if not rows: st.info('No matching players qualify for the current filters.' if search_names else 'No qualifying stored performances.')
            else:
                st.dataframe(rows,use_container_width=True,hide_index=True)
                st.download_button('Download CSV',csv_bytes(rows),f'hbcc_{label.lower().replace(" ","_")}_{start}_{end}.csv','text/csv',key='stats_csv_'+label)
            if label=='Batting':
                st.caption('Strike rate uses only innings with reliable balls faced; both runs and balls from incomplete innings are excluded from that rate. SR innings used shows included/total batting innings. Minimum innings and runs use all recorded batting innings, not only the strike-rate subset. Did-not-bat rows do not count as batting innings. Total runs and matches still include all valid recorded performances. Averages remain undefined if a dismissal is unknown. Undefined metrics are excluded when ranking by them.')
            elif label=='Bowling':
                st.caption('Undefined averages, strike rates and economy rates are excluded when ranking by those metrics. Economy rate is total runs conceded × 6 ÷ legal balls bowled; it is unavailable if delivery totals are incomplete or zero. Averages and rates use cumulative totals; lower is better for bowling. Minimum innings counts innings in which the player bowled. Minimum overs uses verified legal deliveries in whole overs. Overs are shown in cricket notation (e.g. 10.4 is ten overs and four balls); + denotes an incomplete total. Ranking by overs excludes incomplete totals. No balls are summed from the scorecards; totals are blank and excluded from no-ball rankings if any bowling innings lack that field. No-ball rankings show highest totals first. Use Data management to backfill older scorecards.')
            else: st.caption('Single innings performances; minimum matches, runs, wickets, innings and overs filters do not apply.')
    with tabs[4]:
        manage(mappings,known,missing,chosen,start,end,categories,quality,exclusions,records)

# At most one PlayCricket request at a time in this import session.
# Space requests by at least 1.2 seconds after the previous fetch finishes.
# Cached fetches are paced too; no automatic retry on a failed request.
REQUEST_SPACING_SECONDS=1.2

def paced_fetch(fn,*args,**kwargs):
    now=time.monotonic()
    last=st.session_state.get('stats_last_fetch_finished')
    if last is not None and last<=now:
        remaining=max(0,REQUEST_SPACING_SECONDS-(now-last))
        if remaining>0: time.sleep(remaining)
    try:
        return fn(*args,**kwargs)
    finally:
        st.session_state['stats_last_fetch_finished']=time.monotonic()

def request_error(exc):
    response=getattr(exc,'response',None)
    status=getattr(response,'status_code',None)
    if status==429:
        retry_after=getattr(response,'headers',{}).get('Retry-After')
        return 'PlayCricket rate limit (HTTP 429). '+(f'Retry-After: {retry_after}. ' if retry_after else '')+'Wait before resuming; no automatic retry.'
    return str(exc)

def discover_queue(selected,groups,start,end,done,progress):
    count=0; failure=''
    for gid in selected:
        try:
            count+=discover_grade(gid,groups[gid],start,end)
            done.add(gid)
            st.session_state['stats_scanned_grades']=list(done)
            db_rows.clear()
            progress(len(done.intersection(groups)),len(groups),gid)
        except Exception as exc:
            failure=f'{gid[:8]}: {request_error(exc)}'
            break
    return count,failure

def scorecard_queue(rows,force,progress):
    """Deduplicate scorecard requests by match, save each successful club side immediately."""
    matches={}
    for row in rows:
        matches.setdefault(row['match_id'],{})[row['id']]=row
    done=0; saved_sides=0; skipped=0; failure=''
    deferred=st.session_state.setdefault('stats_deferred_scorecards',{})
    for mid,sides in matches.items():
        try:
            detail,observed=paced_fetch(fetch_detail,mid,force=force)
        except Exception as exc:
            failure=f'{mid[:8]}: {request_error(exc)}'
            break
        for row in sides.values():
            try:
                fixture=dict(id=mid,team_id=row['team_id'],grade=row['team'],category=row['category'],date=row['match_date'])
                if cs.state(detail)=='unverified':
                    raise cs.ScorecardError('Match not verifiably final')
                observe(detail,fixture,observed)
                deferred.pop(row['id'],None)
                saved_sides+=1
            except cs.ScorecardError as exc:
                # A rejected scorecard is not an HTTP error. Leave its data
                # unchanged and make it available for an explicit retry.
                deferred[row['id']]=str(exc)
                skipped+=1
            except Exception as exc:
                failure=f'{row["team"]} · {mid[:8]}: {request_error(exc)}'
                break
        db_rows.clear()
        if failure: break
        done+=1
        progress(done,len(matches),mid)
    return done,len(matches),saved_sides,skipped,failure

def manage(mappings,known,missing,chosen,start,end,categories,quality,exclusions,all_records):
    st.subheader('Data management')
    st.caption('No automatic polling. An existing report can capture its already-fetched scorecard. Discovery and imports are user-triggered, sequential and spaced by at least 1.2 seconds. Progress is saved as results are imported. The tool stops on request errors or rate limits; no automatic retries or repeated polling.')
    if st.session_state.get('hbcc_stats_last_capture_error'):
        st.caption('Latest optional capture issue: '+st.session_state['hbcc_stats_last_capture_error'])
    with st.expander('Grade and team coverage',expanded=True):
        scoped_groups=group_grades(mappings,start,end,categories)
        scoped_rows=[r for group in scoped_groups.values() for r in group]
        st.write(f'{len(scoped_rows)} team entries · {len(scoped_groups)} unique grades in the selected date window')
        st.markdown('[HBCC public Teams directory](https://play.cricket.com.au/club/hawthorn-boroondara-cricket-club/ee67af47-8ad8-eb11-a7ad-2818780da0cc?tab=teams)')
        st.dataframe([{'Season':r.get('season','Additional mapping'),'Team':r['team'],'Category':r['category'],'Grade ID':r['grade_id'],'Team ID':r['team_id']} for r in scoped_rows],hide_index=True,use_container_width=True)
        st.caption('Directory snapshot verified 29 Dec 2026: Summer 2025/26, Winter 2026 and Summer 2026/27. Mixed juniors are grouped under Boys and senior mixed T20 under Men’s (team streams); All Abilities excluded. The 2025/26 public listing did not show a senior women’s team. New seasons require a directory update.')
        if start<date(2025,7,1) or end>date(2027,6,30):
            st.warning('Your date range extends beyond the verified directory seasons. Additional mappings are required for complete coverage.')
        st.caption('Optional: add or correct an unlisted team below. No manual entries are needed for the supplied directory.')
        text=st.text_area('Register grade/team mappings (one per line)',placeholder="Boys | U14 Blue | GRADE_UUID | TEAM_UUID",key='stats_register')
        if st.button('Save mappings',key='stats_register_save'):
            rows=[]
            try:
                for line in text.splitlines():
                    if not line.strip(): continue
                    c,t,g,tid=[v.strip() for v in line.split('|')]
                    g,tid=cs.uid(g),cs.uid(tid)
                    if c not in cs.CATEGORIES or not g or not tid or not t: raise ValueError('Use Category | Team | Grade UUID | Team UUID')
                    rows.append(dict(id=g+'_'+tid,grade_id=g,team_id=tid,team=t,category=c))
                if not rows: raise ValueError('Enter at least one team mapping')
                upsert('hbcc_stats_grades',rows); db_rows.clear(); st.success('Mappings saved.'); st.rerun()
            except Exception as exc: st.error(str(exc))
    with st.expander('1. Discover fixtures',expanded=True):
        groups=group_grades(mappings,start,end,categories)
        # Session-local progress for this exact date window and mapping set.
        signature=(str(start),str(end),tuple(sorted(categories)),tuple(sorted((g,r['team_id'],r['category']) for g,rs in groups.items() for r in rs)))
        if st.session_state.get('stats_directory_scope')!=signature:
            st.session_state['stats_directory_scope']=signature
            st.session_state['stats_scanned_grades']=[]
        done=set(st.session_state.get('stats_scanned_grades',[]))
        remaining=[g for g in groups if g not in done]
        st.write(f'{len(done.intersection(groups))} of {len(groups)} grades checked in this session')
        if groups: st.progress(len(done.intersection(groups))/len(groups))
        st.caption('Checks all remaining known club grades for the selected categories and overlapping seasons. No scorecards are fetched in this step. Date inclusion is based on actual match dates.')
        l,r=st.columns(2)
        run=l.button('Discover all club fixtures',disabled=not remaining,key='stats_scan_all')
        if r.button('Reset discovery progress',disabled=not done,key='stats_scan_reset'):
            st.session_state['stats_scanned_grades']=[]
            st.rerun()
        st.caption('Optional: test or refresh a single grade.')
        single=st.selectbox('Grade',list(groups),format_func=lambda g:' / '.join(x['team'] for x in groups[g])+' · '+g[:8],index=None,key='stats_scan_one_select')
        test=st.button('Discover this grade',disabled=single is None,key='stats_scan_one')
        if run or test:
            selected=remaining if run else [single]
            bar=st.progress(len(done.intersection(groups))/len(groups))
            status=st.empty()
            def discovery_progress(n,total,gid):
                bar.progress(n/total)
                status.write(f'Checked {n} of {total} grades · {gid[:8]}')
            count,failure=discover_queue(selected,groups,start,end,done,discovery_progress)
            st.session_state['stats_action_result']=f'Discovered {count} fixture-side records. '+('Stopped on error: '+failure+' — successful grade checks retained; click discovery to resume.' if failure else 'Selected grade checks completed. Import outstanding scorecards next.')
            st.session_state['stats_action_failed']=bool(failure)
            st.rerun()
    with st.expander('2. Import missing scorecards',expanded=True):
        opts={r['id']:r for r in missing}
        deferred=st.session_state.setdefault('stats_deferred_scorecards',{})
        pending=[r for r in opts.values() if r['id'] not in deferred]
        retry=[r for r in opts.values() if r['id'] in deferred]
        st.write(f'{len({r["match_id"] for r in pending})} outstanding matches ready to import')
        st.caption('Imports each missing match once, even when it contains two HBCC teams. Previously stored scorecards are not reimported. Leave this page open; completed imports are saved immediately.')
        if st.button('Import all outstanding scorecards',disabled=not pending,key='stats_import_all'):
            run_import(sorted(pending,key=lambda x:(x['match_date'],x['match_id'],x['team_id'])),False)
        selected=st.multiselect('Optional: select individual scorecards',list(opts),format_func=lambda k:f"{opts[k]['match_date']} · {opts[k]['team']} · {opts[k]['match_id'][:8]}",key='stats_import_selection')
        if st.button('Import selected scorecards',disabled=not selected,key='stats_import'):
            run_import([opts[k] for k in selected],False)
        if retry:
            st.warning(f'{len(retry)} club-side scorecards were deferred because validation failed or a match was not final. They remain outstanding; no previous data was overwritten.')
            st.dataframe([{'Date':r['match_date'],'Team':r['team'],'Reason':deferred[r['id']]} for r in retry],hide_index=True,use_container_width=True)
            if st.button('Retry deferred scorecards',key='stats_import_retry'):
                run_import(retry,False)
    with st.expander('3. Refresh corrected scorecards',expanded=False):
        # Explicit final scorecard refresh bypasses only this match's cache.
        opts={r['id']:r for r in chosen}
        selected=st.selectbox('Previously captured match',list(opts),format_func=lambda k:f"{opts[k]['match_date']} · {opts[k]['team']} · {opts[k]['match_id'][:8]}",index=None,key='stats_refresh_select')
        if st.button('Refresh this match',disabled=selected is None,key='stats_refresh'):
            run_import([r for r in all_records if r["match_id"]==opts[selected]["match_id"]],True)
        st.caption('A correction replaces the entire stored club-side snapshot atomically. If retrieval or validation fails, the previous data is retained.')
    with st.expander('Backfill no-ball totals',expanded=False):
        pending=[r for r in chosen if cs.needs_no_balls_backfill(r)]
        match_ids=list(dict.fromkeys(r['match_id'] for r in sorted(pending,key=lambda r:(r['match_date'],r['match_id']))))
        st.write(f'{len(match_ids)} previously imported matches need the no-ball field in this selection.')
        st.caption('One-time backfill of older snapshots. No fixture discovery or database reset. Only matches missing the stored field are requested, sequentially with the usual pacing; successful updates are saved immediately. If the source has no value, the total remains unavailable.')
        batch=st.selectbox('Matches per backfill batch',[5,10,25],index=1,key='stats_nb_batch')
        if st.button('Backfill next batch',disabled=not match_ids,key='stats_nb_backfill'):
            selected_ids=set(match_ids[:batch])
            run_import([r for r in all_records if r['match_id'] in selected_ids],True)
    with st.expander('4. Validate a scorecard (diagnostic)',expanded=False):
        st.caption('Read-only. Checks the actual response schema for one imported match using the existing 10-minute scorecard cache. At most one request if not cached. No database writes or raw player details in the diagnostic file.')
        opts={r['id']:r for r in chosen if r.get('status')=='completed'}
        ids=sorted(opts,key=lambda k:(0 if split_warnings(opts[k]['payload'].get('warnings'))[0] else 1 if split_warnings(opts[k]['payload'].get('warnings'))[1] else 2,opts[k]['match_date']))
        selected=st.selectbox('Imported scorecard to inspect',ids,format_func=lambda k:f"{opts[k]['match_date']} · {opts[k]['team']}",index=0 if ids else None,key='stats_diagnostic_match')
        if st.button('Inspect this scorecard',disabled=selected is None,key='stats_diagnostic_run'):
            try:
                record=opts[selected]
                with st.spinner('Inspecting one scorecard...'):
                    detail,observed=paced_fetch(fetch_detail,record['match_id'],force=False)
                    report=scorecard_diagnostic(detail,record,observed)
                st.session_state['stats_diagnostic_report']=(selected,report)
            except Exception as exc:
                st.error('Diagnostic failed: '+str(exc))
        cached=st.session_state.get('stats_diagnostic_report')
        if cached and cached[0]==selected:
            report=cached[1]
            summary=dict(report['current_parser_summary'])
            if 'warnings' in summary:
                q,e=split_warnings(summary.pop('warnings'))
                summary.update(data_warnings=q,player_exclusions=e)
            st.json(summary)
            st.download_button('Download scorecard diagnostic JSON',json.dumps(report,indent=2,ensure_ascii=False),'hbcc_scorecard_diagnostic.json','application/json',key='stats_diagnostic_download')
    if st.session_state.get('stats_action_result'):
        if st.session_state.get('stats_action_failed'): st.error(st.session_state['stats_action_result'])
        else: st.info(st.session_state['stats_action_result'])
    with st.expander(f'Data quality warnings ({len({r["match_id"] for r,_ in quality})} matches)'):
        st.caption('Issues needing review, such as missing lineups, dismissal statuses or delivery totals.')
        if not quality: st.success('No calculation or coverage warnings recorded for the imported scorecards in this selection.')
        for x,messages in quality:
            st.write(f"{x['match_date']} · {x['team']} · {x['match_id']}")
            st.warning('; '.join(messages))
    with st.expander(f'Player exclusions ({len({r["match_id"] for r,_ in exclusions})} matches)'):
        st.caption('Masked names or missing player identifiers. These rows are excluded to avoid misattributing player statistics; missing identifiers are not necessarily a privacy setting.')
        if not exclusions: st.info('No masked or unidentified player exclusions recorded.')
        for x,messages in exclusions:
            st.write(f"{x['match_date']} · {x['team']} · {x['match_id']}")
            st.info('; '.join(messages))
        if exclusions: st.caption('Lineup and scorecard rows may refer to the same individual. These counts must not be added together as unique players.')

def run_import(rows,force):
    total=len({r['match_id'] for r in rows})
    if not total: return
    bar=st.progress(0.0)
    status=st.empty()
    status.write(f'Importing {total} match scorecards sequentially...')
    def progress(done,total,mid):
        bar.progress(done/total)
        status.write(f'Processed {done} of {total} matches · {mid[:8]}')
    done,total,saved,skipped,failure=scorecard_queue(rows,force,progress)
    db_rows.clear()
    message=f'Processed {done} of {total} matches. {saved} club-side records accepted.'
    if skipped: message+=f' {skipped} club-side records deferred for review.'
    if failure: message+=' Stopped on error: '+failure+' Previous successful imports retained. Resume to process remaining scorecards.'
    st.session_state['stats_action_result']=message
    st.session_state['stats_action_failed']=bool(failure)
    st.rerun()
