import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import './admin-dashboard.css'

type AttemptRow = {id:number;activity_id:number;name:string;username:string;title:string;institution:string;school:string;level:string;status:string;score:number|null;total:number|null;submitted_at:string|null}
type Point = {date:string;value:number}
type Leader = {name:string;username:string;school:string;points:number;groups:string[]}
type Overview = {
  students:number;groups:number;activities:number;attempts:number;completed:number;points_awarded:number;average_score:number
  attempt_trend:Point[];points_trend:Point[];activity_breakdown:{id:number;title:string;kind:string;attempt_count:number}[]
  groups_list:{id:number;name:string;student_count:number}[];leaderboard:Leader[];score_bands:{label:string;value:number}[]
}
type Report = {count:number;completed:number;in_progress:number;results:AttemptRow[];truncated:boolean;activities:{id:number;title:string}[];overview:Overview}
type Range = 7 | 14

async function getReport():Promise<Report> {
  const response = await fetch('/api/admin/report/', {credentials:'same-origin'})
  const type = response.headers.get('content-type') || ''
  if (!type.includes('application/json')) throw new Error('The admin API returned a page instead of dashboard data. Check the Django connection.')
  const payload = await response.json()
  if (!response.ok) throw new Error(payload.error || 'Could not load the admin dashboard.')
  return payload as Report
}

function Metric({label,value,detail,tone,icon}:{label:string;value:string|number;detail:string;tone:string;icon:string}) {
  return <article className={`admin-metric ${tone}`}><div className="admin-metric-top"><span>{label}</span><i aria-hidden="true">{icon}</i></div><strong>{value}</strong><small>{detail}</small></article>
}

export default function AdminDashboard() {
  const [report,setReport] = useState<Report|null>(null)
  const [error,setError] = useState('')
  const [range,setRange] = useState<Range>(14)
  const [chartMode,setChartMode] = useState<'attempts'|'points'>('attempts')
  const [selectedGroup,setSelectedGroup] = useState('')
  const [search,setSearch] = useState('')
  const [activityFilter,setActivityFilter] = useState('')
  const [statusFilter,setStatusFilter] = useState('')

  useEffect(()=>{let active=true;getReport().then(data=>{if(active)setReport(data)}).catch(e=>{if(active)setError((e as Error).message)});return()=>{active=false}},[])
  const overview = report?.overview
  const series = useMemo(()=>{
    if(!overview)return []
    const source = chartMode==='attempts'?overview.attempt_trend:overview.points_trend
    return source.slice(-range)
  },[overview,chartMode,range])
  const maxValue = Math.max(1,...series.map(point=>point.value))
  const filteredRows = useMemo(()=>report?.results.filter(row=>{
    const needle=search.trim().toLowerCase()
    return (!needle||`${row.name} ${row.username} ${row.school} ${row.title}`.toLowerCase().includes(needle))
      &&(!activityFilter||String(row.activity_id)===activityFilter)
      &&(!statusFilter||row.status.toLowerCase()===statusFilter)
  })||[],[report,search,activityFilter,statusFilter])
  const leaders = useMemo(()=>overview?.leaderboard.filter(person=>!selectedGroup||person.groups.includes(selectedGroup)).slice(0,6)||[],[overview,selectedGroup])
  const statusTotal = Math.max(1,(overview?.completed||0)+(report?.in_progress||0))
  const donut = `conic-gradient(#3157ff 0 ${((overview?.completed||0)/statusTotal)*100}%, #ff83b8 ${((overview?.completed||0)/statusTotal)*100}% 100%)`
  const reload=async()=>{try{setReport(await getReport());setError('')}catch(e){setError((e as Error).message)}}

  return <main className="admin-portal">
    <header className="admin-portal-head">
      <div><p className="admin-overline"><span className="admin-pulse"/> SCOPE / CONTROL ROOM</p><h1>Mission <em>overview</em></h1><p>Student activity, learning momentum, and the signals worth following.</p></div>
      <div className="admin-head-actions"><span className="admin-live-tag">● LIVE DATA</span><button type="button" className="admin-refresh" onClick={reload}>↻ <span>Refresh</span></button><a href="/admin/" className="admin-native-link">DJANGO ADMIN ↗</a></div>
    </header>
      <nav className="admin-shortcuts" aria-label="Admin tools"><a href="/admin/portal/activity/">ACTIVITIES ↗</a><a href="/admin/portal/attempt/">ATTEMPTS + EXPORT ↗</a><Link to="/manage/profiles">STUDENT PROFILES →</Link></nav>
    {error&&<p className="admin-error" role="alert">{error}</p>}
    {!report&&!error&&<section className="admin-loading" role="status">Mapping the learning universe…</section>}
    {overview&&<>
      <section className="admin-metrics-grid" aria-label="Key metrics">
        <Metric label="LEARNERS" value={overview.students} detail="Active student profiles" tone="metric-yellow" icon="✳"/>
        <Metric label="ATTEMPTS" value={overview.attempts} detail={`${overview.completed} completed across the platform`} tone="metric-lilac" icon="↗"/>
        <Metric label="POINTS BANKED" value={overview.points_awarded.toLocaleString()} detail="Earned through participation" tone="metric-mint" icon="✦"/>
        <Metric label="AVG. SCORE" value={`${overview.average_score}%`} detail={`${overview.activities} activities in orbit`} tone="metric-pink" icon="◎"/>
      </section>

      <section className="admin-bento-grid">
        <article className="admin-panel admin-trend-panel">
          <div className="admin-panel-head"><div><p className="admin-overline">SIGNAL / 01</p><h2>Learning activity</h2><p>Daily platform movement</p></div><div className="admin-control-pair"><div className="admin-segment" aria-label="Chart metric"><button aria-pressed={chartMode==='attempts'} onClick={()=>setChartMode('attempts')}>Attempts</button><button aria-pressed={chartMode==='points'} onClick={()=>setChartMode('points')}>Points</button></div><div className="admin-segment admin-range" aria-label="Date range"><button aria-pressed={range===7} onClick={()=>setRange(7)}>7D</button><button aria-pressed={range===14} onClick={()=>setRange(14)}>14D</button></div></div></div>
          <div className="admin-chart" role="img" aria-label={`${chartMode} over the past ${range} days`}>
            <div className="admin-chart-guides"><span>{maxValue}</span><span>{Math.round(maxValue/2)}</span><span>0</span></div>
            <div className="admin-bars">{series.map((point,index)=><div className="admin-bar-slot" key={point.date}><div className={`admin-bar ${chartMode==='points'?'bar-points':''}`} style={{height:`${Math.max(3,(point.value/maxValue)*100)}%`}} title={`${point.date}: ${point.value} ${chartMode}`}><span>{point.value}</span></div>{(range===7||index%2===0)&&<small>{new Date(`${point.date}T12:00:00`).toLocaleDateString(undefined,{weekday:'short'})}</small>}</div>)}</div>
          </div>
          <div className="admin-chart-caption"><span><i className={chartMode==='points'?'dot-pink':''}/>{chartMode==='attempts'?'Submitted learning attempts':'Points awarded'}</span><strong>{series.reduce((sum,p)=>sum+p.value,0).toLocaleString()} TOTAL</strong></div>
        </article>

        <article className="admin-panel admin-status-panel">
          <div className="admin-panel-head"><div><p className="admin-overline">SIGNAL / 02</p><h2>Completion</h2><p>Journey status</p></div><span className="admin-corner-stamp">{overview.attempts} RUNS</span></div>
          <div className="admin-donut-wrap"><div className="admin-donut" style={{background:donut}}><div><strong>{overview.attempts?Math.round((overview.completed/overview.attempts)*100):0}%</strong><small>DONE</small></div></div><div className="admin-donut-key"><p><i className="key-blue"/><span>Completed</span><b>{overview.completed}</b></p><p><i className="key-pink"/><span>In progress</span><b>{report?.in_progress||0}</b></p></div></div>
          <div className="admin-status-foot"><strong>{overview.groups} STUDY GROUPS</strong><span>organized around curiosity</span></div>
        </article>

        <article className="admin-panel admin-activity-panel">
          <div className="admin-panel-head"><div><p className="admin-overline">SIGNAL / 03</p><h2>Activity radar</h2><p>Select an activity to filter the records below</p></div><span className="admin-icon-box">⌁</span></div>
          <div className="admin-activity-list">{overview.activity_breakdown.map((activity,index)=>{const width=Math.max(4,overview.activity_breakdown[0]?.attempt_count?activity.attempt_count/overview.activity_breakdown[0].attempt_count*100:0);return <button className={`admin-activity-row ${activityFilter===String(activity.id)?'is-selected':''}`} key={activity.id} onClick={()=>setActivityFilter(activityFilter===String(activity.id)?'':String(activity.id))}><span className="activity-rank">0{index+1}</span><span className="activity-info"><strong>{activity.title.replace('[DEMO] ','')}</strong><i><b style={{width:`${width}%`}}/></i></span><span className="activity-count">{activity.attempt_count}</span></button>})}</div>
          <div className="admin-panel-foot"><span>QUIZZES + CHALLENGES</span><button onClick={()=>setActivityFilter('')}>CLEAR FILTER ×</button></div>
        </article>

        <article className="admin-panel admin-score-panel">
          <div className="admin-panel-head"><div><p className="admin-overline">SIGNAL / 04</p><h2>Score spectrum</h2><p>Completed attempt score bands</p></div><span className="admin-score-star">✳</span></div>
          <div className="admin-score-bars">{overview.score_bands.map((band,index)=>{const max=Math.max(1,...overview.score_bands.map(item=>item.value));return <div className="admin-score-row" key={band.label}><span>{band.label}</span><i><b className={`score-fill score-${index}`} style={{width:`${Math.max(band.value?4:0,band.value/max*100)}%`}}/></i><strong>{band.value}</strong></div>})}</div>
          <p className="admin-score-note">Scores use each activity’s own question count.</p>
        </article>

        <article className="admin-panel admin-groups-panel">
          <div className="admin-panel-head"><div><p className="admin-overline">SIGNAL / 05</p><h2>Study crews</h2><p>Tap a group to focus its leaderboard</p></div><span className="admin-group-total">{overview.groups}</span></div>
          <div className="admin-group-list">{overview.groups_list.map((group,index)=><button className={`admin-group-chip group-${index%4} ${selectedGroup===group.name?'is-selected':''}`} key={group.id} onClick={()=>setSelectedGroup(selectedGroup===group.name?'':group.name)}><span><i/>{group.name}</span><strong>{group.student_count.toString().padStart(2,'0')}</strong></button>)}</div>
          <div className="admin-panel-foot"><span>{selectedGroup?`FILTERED / ${selectedGroup}`:'ALL LEARNERS'}</span><button onClick={()=>setSelectedGroup('')}>RESET ×</button></div>
        </article>

        <article className="admin-panel admin-leader-panel">
          <div className="admin-panel-head"><div><p className="admin-overline">SIGNAL / 06</p><h2>Curiosity leaderboard</h2><p>{selectedGroup||'Learners ranked by points earned'}</p></div><span className="admin-trophy">✦</span></div>
          {leaders.length?<ol className="admin-leader-list">{leaders.map((person,index)=><li key={person.username}><span className={`leader-rank leader-rank-${index+1}`}>{String(index+1).padStart(2,'0')}</span><span className="leader-avatar">{person.name.split(' ').map(part=>part[0]).slice(0,2).join('').toUpperCase()}</span><span className="leader-identity"><strong>{person.name}</strong><small>{person.school||person.username}</small></span><b className="leader-points">{person.points}<small>PTS</small></b></li>)}</ol>:<p className="admin-empty">No ranked learners in this group yet.</p>}
          <div className="admin-panel-foot"><span>POINTS ARE CURIOSITY IN MOTION</span><span>TOP 6</span></div>
        </article>

        <article className="admin-panel admin-table-panel">
          <div className="admin-panel-head admin-table-head"><div><p className="admin-overline">MISSION LOG / 07</p><h2>Recent attempts</h2><p>Browse, search and filter submitted work</p></div><div className="admin-table-tools"><input aria-label="Search attempts" placeholder="Find a learner or activity…" value={search} onChange={event=>setSearch(event.target.value)}/><select aria-label="Filter attempt status" value={statusFilter} onChange={event=>setStatusFilter(event.target.value)}><option value="">Every status</option><option value="completed">Completed</option><option value="in progress">In progress</option></select></div></div>
          {activityFilter&&<p className="admin-active-filter">FILTERED BY ACTIVITY <button onClick={()=>setActivityFilter('')}>CLEAR ×</button></p>}
          <div className="admin-table-scroll"><table><thead><tr><th>LEARNER</th><th>ACTIVITY</th><th>GROUP / SCHOOL</th><th>STATUS</th><th>SCORE</th><th>DATE</th></tr></thead><tbody>{filteredRows.map(row=><tr key={row.id}><td><strong>{row.name}</strong><small>@{row.username}</small></td><td>{row.title.replace('[DEMO] ','')}</td><td>{row.school||'—'}<small>{row.level||row.institution||'SCOPE'}</small></td><td><span className={`attempt-state ${row.status==='Completed'?'state-complete':'state-open'}`}>{row.status}</span></td><td>{row.score===null?'—':`${row.score}/${row.total}`}</td><td>{row.submitted_at?new Date(row.submitted_at).toLocaleDateString(undefined,{month:'short',day:'numeric'}):'—'}</td></tr>)}</tbody></table>{!filteredRows.length&&<p className="admin-empty">No attempts match those filters.</p>}</div>
          <div className="admin-panel-foot"><span>SHOWING {filteredRows.length} OF {report?.count||0} MATCHING RECORDS</span><a href="/admin/portal/attempt/">OPEN FULL REPORT ↗</a></div>
        </article>
      </section>
      <p className="admin-data-note">Sample learners and historical activity are marked <b>DEMO</b>. They are stored locally in SQLite and are excluded from hosted databases.</p>
    </>}
  </main>
}
