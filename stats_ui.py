"""Streamlit integration; all PlayCricket imports are explicit or reuse existing requests."""
import csv
import io
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import streamlit as st
import club_stats as cs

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
    for row in db_rows('hbcc_stats_grades'):
        rows[row['id']]=row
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
    minimum=st.number_input('Minimum matches played — cumulative leaderboards',min_value=1,max_value=500,value=5,step=1,key='stats_minimum')
    try:
        records=db_rows('hbcc_stats_matches',str(start),str(end))
        manifest=db_rows('hbcc_stats_fixtures',str(start),str(end))
    except Exception as exc:
        st.error('Could not retrieve stored statistics. '+str(exc)); return
    chosen=[x for x in records if x['category'] in categories]
    known=[x for x in manifest if x['category'] in categories and x['match_date']<=str(today_local())]
    captured={x['id'] for x in chosen}
    missing=[x for x in known if x['id'] not in captured and cs.norm(x.get('fixture_status')) not in ('cancelled','canceled','matchcancelled','scheduled','upcoming','notstarted')]
    active=[x for x in chosen if x['status']=='completed']
    cancelled_discovery={r['id']:r for r in known if cs.norm(r.get('fixture_status')) in ('cancelled','canceled','matchcancelled')}
    def timestamp(value):
        return datetime.fromisoformat(str(value).replace('Z','+00:00'))
    conflicting=[r for r in active if r['id'] in cancelled_discovery and timestamp(cancelled_discovery[r['id']]['checked_at'])>=timestamp(r['observed_at'])]
    warnings=[x for x in active if x['payload'].get('warnings')]
    c1,c2,c3=st.columns(3)
    c1.metric('Imported matches',len({x['match_id'] for x in active}))
    c2.metric('Known outstanding scorecards',len({x['id'] for x in missing}))
    c3.metric('Records with data warnings',len(warnings))
    if active: st.caption('Latest scorecard observation: '+max(x['observed_at'] for x in active))
    if conflicting: st.error(f'{len(conflicting)} stored completed records now have a cancelled fixture status. Refresh those matches before publishing; conflicting records are excluded from rankings.')
    conflict_ids={r['id'] for r in conflicting}
    rankable=[r for r in chosen if r['id'] not in conflict_ids]
    st.warning('Coverage is provisional: only registered grade/team IDs and imported scorecards are included. Unknown historical/junior grades and unverified API pagination can leave gaps. Match counts use explicit lineups where available, otherwise verified scorecard participation. Multi-day matches are attributed to their first scheduled date.')
    if not categories:
        st.info('Select at least one team category.')
    tabs=st.tabs(['Batting','Bowling','Best scores','Best figures','Data management'])
    for i,label in enumerate(('Batting','Bowling','Best scores','Best figures')):
        with tabs[i]:
            bat_sort='Runs'; bowl_sort='Wickets'
            if label=='Batting': bat_sort=st.selectbox('Rank by',['Runs','Matches played','Strike rate','Average'],key='stats_bat_rank')
            if label=='Bowling': bowl_sort=st.selectbox('Rank by',['Wickets','Matches played','Strike rate','Average'],key='stats_bowl_rank')
            result=cs.leaderboards(rankable,categories,int(minimum),bat_sort,bowl_sort)[label]
            rows=[]
            for pos,row in enumerate(result,1):
                rows.append({'Rank':pos,**{k:(round(v,2) if isinstance(v,float) else v) for k,v in row.items()}})
            if not rows: st.info('No qualifying stored performances.')
            else:
                st.dataframe(rows,use_container_width=True,hide_index=True)
                st.download_button('Download CSV',csv_bytes(rows),f'hbcc_{label.lower().replace(" ","_")}_{start}_{end}.csv','text/csv',key='stats_csv_'+label)
            if label in ('Batting','Bowling'):
                st.caption('Undefined averages/strike rates are excluded when ranking by those metrics. Averages and rates use cumulative totals; lower is better for bowling.')
            else: st.caption('Single innings performances; minimum matches does not apply.')
    with tabs[4]:
        manage(mappings,known,missing,chosen,start,end,categories,warnings,records)

def manage(mappings,known,missing,chosen,start,end,categories,warnings,all_records):
    st.subheader('Data management')
    st.caption('No automatic polling. An existing report can capture its already-fetched scorecard. Imports below are user-triggered and deliberately small; do not run repetitive batches without checking API permissions and limits.')
    if st.session_state.get('hbcc_stats_last_capture_error'):
        st.caption('Latest optional capture issue: '+st.session_state['hbcc_stats_last_capture_error'])
    with st.expander('Grade and team coverage',expanded=True):
        st.dataframe([{'Team':r['team'],'Category':r['category'],'Grade ID':r['grade_id'],'Team ID':r['team_id']} for r in mappings.values()],hide_index=True,use_container_width=True)
        st.caption('The existing senior teams are preconfigured. Register every junior team and historical season using verified grade and team UUIDs. All Abilities is excluded.')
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
        scoped={k:r for k,r in mappings.items() if r['category'] in categories}
        selected=st.multiselect('Grade/team mappings (up to 4 per request)',list(scoped),format_func=lambda k:f"{scoped[k]['team']} · {scoped[k]['grade_id'][:8]}",max_selections=4,key='stats_scan_selection')
        st.caption('Uses the existing cached grade fixture endpoint and records known fixtures only. No scorecards are fetched in this step.')
        if st.button('Discover selected fixtures',disabled=not selected,key='stats_scan'):
            now=time.monotonic()
            if now-st.session_state.get('stats_last_batch',-1e9)<15:
                st.warning('Wait at least 15 seconds before another API batch.'); return
            st.session_state['stats_last_batch']=now
            count=0; failed=[]
            for idx,k in enumerate(selected):
                r=scoped[k]
                try:
                    found=[]
                    for record in matches_from(fetch_grade(r['grade_id'])):
                        tids={str(t.get('teamId') or t.get('id') or t.get('clubTeamId')) for t in team_objects(record)}
                        if r['team_id'] not in tids: continue
                        f=fixture_of(record,r['team'],r['team_id'])
                        mid=cs.uid(f.get('id'))
                        if not mid or not f.get('date') or not str(start)<=f['date']<=str(end): continue
                        found.append(dict(id=mid+'_'+r['team_id'],match_id=mid,team_id=r['team_id'],team=r['team'],category=r['category'],match_date=f['date'],fixture_status=str(f.get('status') or ''),checked_at=datetime.now(timezone.utc).isoformat()))
                    found=list({r['id']:r for r in found}.values())
                    if found: upsert('hbcc_stats_fixtures',found)
                    count+=len(found)
                except Exception as exc:
                    failed.append(f"{r['team']}: {exc}"); break
                if idx<len(selected)-1: time.sleep(1.2)
            db_rows.clear()
            st.session_state['stats_action_result']=f'Discovered {count} fixture-side records. '+('Stopped on error: '+ '; '.join(failed) if failed else 'Check grade coverage before publishing.')
            st.rerun()
    with st.expander('2. Import missing scorecards',expanded=True):
        opts={r['id']:r for r in missing}
        selected=st.multiselect('Known outstanding matches (up to 5)',list(opts),format_func=lambda k:f"{opts[k]['match_date']} · {opts[k]['team']} · {opts[k]['match_id'][:8]}",max_selections=5,key='stats_import_selection')
        if st.button('Import selected scorecards',disabled=not selected,key='stats_import'):
            run_import([opts[k] for k in selected],False)
    with st.expander('3. Refresh corrected scorecards',expanded=False):
        # Explicit final scorecard refresh bypasses only this match's cache.
        opts={r['id']:r for r in chosen}
        selected=st.selectbox('Previously captured match',list(opts),format_func=lambda k:f"{opts[k]['match_date']} · {opts[k]['team']} · {opts[k]['match_id'][:8]}",index=None,key='stats_refresh_select')
        if st.button('Refresh this match',disabled=selected is None,key='stats_refresh'):
            run_import([r for r in all_records if r["match_id"]==opts[selected]["match_id"]],True)
        st.caption('A correction replaces the entire stored club-side snapshot atomically. If retrieval or validation fails, the previous data is retained.')
    if st.session_state.get('stats_action_result'):
        st.info(st.session_state['stats_action_result'])
    with st.expander('Data warnings'):
        for x in warnings:
            st.write(f"{x['match_date']} · {x['team']} · {x['match_id']}")
            st.write('; '.join(x['payload']['warnings']))

def run_import(rows,force):
    # No retry storm. A manual batch makes no more than five calls; stop on first error.
    now=time.monotonic()
    if now-st.session_state.get('stats_last_batch',-1e9)<15:
        st.warning('Wait at least 15 seconds before another import or refresh.'); return
    st.session_state['stats_last_batch']=now
    n=0; error=''
    details={}
    for i,r in enumerate(rows):
        try:
            mid=r['match_id']
            if mid not in details:
                details[mid]=fetch_detail(mid,force=force)
            detail,observed=details[mid]
            fixture=dict(id=mid,team_id=r['team_id'],grade=r['team'],category=r['category'],date=r['match_date'])
            observe(detail,fixture,observed)
            n+=1
        except Exception as exc:
            error=f' Stopped on {r["team"]}: {exc}. Previous snapshots retained.'; break
        if i<len(rows)-1: time.sleep(1.2)
    db_rows.clear()
    st.session_state['stats_action_result']=f'Processed {n} of {len(rows)} selected scorecards.'+error
    st.rerun()
