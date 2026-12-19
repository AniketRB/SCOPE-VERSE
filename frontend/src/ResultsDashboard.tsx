import type {History, User} from './App'
import './results-dashboard.css'


export type PointsEntry = {id:number;activity:string;kind:string;amount:number;created_at:string}

function percent(item:History) {
  if (item.score == null || !item.total) return null
  return Math.round(item.score / item.total * 100)
}

function dateLabel(value:string, options:Intl.DateTimeFormatOptions = {day:'numeric',month:'short'}) {
  return new Date(value).toLocaleDateString(undefined, options)
}

function resultLabel(value:number) {
  if (value >= 75) return 'Good result'
  if (value >= 50) return 'Keep practising'
  return 'Try another approach'
}

export default function ResultsDashboard({user,history,points}:{user:User;history:History[];points:PointsEntry[]}) {
  const released = history.filter(item => item.result_available && percent(item) !== null)
  const chronological = [...released].sort((a,b) => new Date(a.submitted_at).getTime() - new Date(b.submitted_at).getTime()).slice(-8)
  const average = released.length ? Math.round(released.reduce((sum,item) => sum + (percent(item) || 0),0) / released.length) : null
  const topicMap = [...released].sort((a,b)=>new Date(b.submitted_at).getTime()-new Date(a.submitted_at).getTime()).slice(0,12)
  const strongest = [...topicMap].sort((a,b) => (percent(b) || 0) - (percent(a) || 0))[0]
  const growthTopic = [...topicMap].sort((a,b) => (percent(a) || 0) - (percent(b) || 0))[0]
  const chartPoints = chronological.map((item,index) => {
    const x = chronological.length === 1 ? 340 : 68 + index * (544 / (chronological.length - 1))
    const y = 204 - (percent(item) || 0) * 1.62
    return {item,x,y,value:percent(item) || 0}
  })
  const linePoints = chartPoints.map(point => `${point.x},${point.y}`).join(' ')

  return <section className="results-dashboard" aria-label="Your learning results">
    <header className="results-hero">
      <div className="results-hero-copy">
        <p className="eyebrow">YOUR ACTIVITY RECORD</p>
        <h2>Your curiosity<br/><em>has a trajectory.</em></h2>
        <p>See how each expedition adds to your story. Every result is a snapshot of what you know today and a clue about what to explore next.</p>
        <div className="results-hero-tags"><span>✦ {user.momentum} challenge momentum</span><span>↗ {released.length} results mapped</span></div>
      </div>
      <div className="results-hologram" aria-label={average === null ? 'No released results yet' : `Average score ${average} percent`}>
        <span className="hologram-orbit orbit-one"/><span className="hologram-orbit orbit-two"/><span className="hologram-orbit orbit-three"/>
        <div className="hologram-core"><small>AVERAGE ACTIVITY SCORE</small><strong>{average === null ? '—' : `${average}%`}</strong><span>{average === null ? 'Awaiting first result' : `${released.length} ${released.length === 1 ? 'expedition' : 'expeditions'}`}</span></div>
        <span className="hologram-spark spark-one">✦</span><span className="hologram-spark spark-two">✧</span>
      </div>
    </header>

    <div className="results-dashboard-grid">
      <section className="results-card results-trend" aria-labelledby="score-trend-title">
        <div className="results-card-heading"><div><p className="eyebrow">YOUR SCORES, OVER TIME</p><h3 id="score-trend-title">Result timeline</h3></div><span className="results-card-mark">01</span></div>
        {chartPoints.length ? <>
          <div className="results-chart-wrap"><svg className="results-chart" viewBox="0 0 640 250" role="img" aria-label="Scores across released activities, ordered by submission date">
            {[0,25,50,75,100].map(value => {const y=204-value*1.62;return <g key={value}><line x1="58" x2="620" y1={y} y2={y} className="chart-gridline"/><text x="46" y={y+4} className="chart-axis-label" textAnchor="end">{value}%</text></g>})}
            {chartPoints.length > 1 && <polyline points={linePoints} className="chart-line"/>}
            {chartPoints.map(({item,x,y,value})=><g key={item.id}><circle cx={x} cy={y} r="8" className="chart-point"/><text x={x} y="232" className="chart-date-label" textAnchor="middle">{dateLabel(item.submitted_at,{month:'short',day:'numeric'})}</text><title>{item.title}: {value}% on {dateLabel(item.submitted_at,{year:'numeric',month:'long',day:'numeric'})}</title></g>)}
          </svg></div>
          <p className="results-chart-caption">Showing your 8 most recent released results. The full list below keeps every score available.</p>
        </> : <div className="results-empty-chart"><span>✧</span><strong>Your first result will start the line.</strong><p>When an activity result is released, it will appear here with the date you completed it.</p></div>}
      </section>

      <section className="results-card results-momentum-card" aria-labelledby="momentum-title">
        <div className="results-card-heading"><div><p className="eyebrow">KEEP YOUR OWN PACE</p><h3 id="momentum-title">Momentum</h3></div><span className="results-card-mark">02</span></div>
        <div className="momentum-orbit-art" aria-hidden="true"><span>✦</span><i/><b>NEUTON</b></div>
        <div className="momentum-run-count"><strong>{user.momentum}</strong><span>{user.momentum === 1 ? 'eligible challenge in your run' : 'eligible challenges in your run'}</span></div>
        <p className="momentum-note">Each eligible NEUTON challenge you complete adds to your run, regardless of correctness. A missed challenge resets the run; quiet periods pause it.</p>
        <div className="momentum-rail" aria-hidden="true"><span style={{width:`${user.momentum ? Math.min(100,Math.max(18,user.momentum*14)) : 0}%`}}/></div>
        <small className="momentum-footnote">{user.momentum ? 'Your next eligible challenge can keep the signal moving.' : 'Complete a NEUTON challenge when one is available.'}</small>
      </section>

      <section className="results-card results-topic-card" aria-labelledby="topic-map-title">
        <div className="results-card-heading"><div><p className="eyebrow">YOUR RECENT DISCOVERIES</p><h3 id="topic-map-title">Activity results</h3></div><span className="results-card-mark">03</span></div>
        <p className="results-intro">Your 12 most recent released activity results. Different activities can test different topics and difficulty levels.</p>
        {topicMap.length ? <div className="topic-map-grid">{topicMap.map((item,index)=>{const value=percent(item) || 0;return <article className={`topic-map-node topic-map-${value>=75?'strong':value>=50?'growing':'exploring'}`} key={item.id}>
          <span className="topic-node-number">{String(index+1).padStart(2,'0')}</span><span className="topic-node-orbit" aria-hidden="true">✦</span><h4>{item.title}</h4><strong>{value}%</strong><span className="topic-node-status">{resultLabel(value)}</span><div className="topic-node-meter" role="img" aria-label={`${value} percent on ${item.title}`}><span style={{width:`${value}%`}}/></div>
        </article>})}</div> : <div className="results-empty-map"><span>✦</span><p>Complete an activity and its result will become your first point on the map.</p></div>}
        <div className="topic-map-legend"><span><i className="legend-dot strong"/> 75% and above</span><span><i className="legend-dot growing"/> 50–74%</span><span><i className="legend-dot exploring"/> Under 50%</span></div>
      </section>

      <section className="results-card results-growth-card" aria-labelledby="growth-title">
        <div className="results-card-heading"><div><p className="eyebrow">YOUR NEXT HORIZON</p><h3 id="growth-title">Suggested next practice</h3></div><span className="results-card-mark">04</span></div>
        {growthTopic ? <div className="growth-content"><span className="growth-glyph">✧</span><div><strong>{growthTopic.title}</strong><p>{growthTopic.id === strongest?.id ? 'You are building a strong signal here. Try a different kind of activity and see how your skills travel.' : `This result gives you a useful place to grow. Try another activity and see how your understanding develops.`}</p></div></div> : <div className="growth-content"><span className="growth-glyph">✧</span><div><strong>Your next result will reveal a new frontier.</strong><p>Each activity helps you discover what feels familiar and what you would like to explore next.</p></div></div>}
        <div className="growth-foot"><span>✦ {strongest ? `Bright signal: ${strongest.title}` : 'Every explorer starts somewhere'}</span><span>Activity scores describe these attempts, not your overall potential.</span></div>
      </section>

      <section className="results-card results-points-card" aria-labelledby="points-history-title">
        <div className="results-card-heading"><div><p className="eyebrow">EVERY EFFORT COUNTS</p><h3 id="points-history-title">Points history</h3></div><span className="results-points-total">✦ {user.points} total</span></div>
        {points.length ? <div className="points-ledger">{points.slice(0,10).map(entry=><article key={entry.id}><span className={`points-kind-icon ${entry.kind==='correct'?'is-correct':''}`} aria-hidden="true">{entry.kind==='correct'?'✓':'✦'}</span><div><strong>{entry.kind==='correct'?'Correct answers':'Participation'}</strong><small>{entry.activity} · {dateLabel(entry.created_at,{month:'short',day:'numeric',year:'numeric'})}</small></div><b>+{entry.amount}</b></article>)}</div> : <div className="points-empty"><p>Your points history will appear after your first completed activity.</p></div>}
      </section>

      <section className="results-card results-journey-card" aria-labelledby="journey-title">
        <div className="results-card-heading"><div><p className="eyebrow">THE ROUTE YOU HAVE TAKEN</p><h3 id="journey-title">Journey map</h3></div><span className="results-card-mark">05</span></div>
        {history.length ? <ol className="journey-route">{[...history].sort((a,b)=>new Date(a.submitted_at).getTime()-new Date(b.submitted_at).getTime()).map((item,index)=><li key={item.id} className={!item.result_available?'is-pending':''}><span className="journey-node">{String(index+1).padStart(2,'0')}</span><div><strong>{item.title}</strong><small>{dateLabel(item.submitted_at,{month:'short',day:'numeric',year:'numeric'})} · {item.kind==='challenge'?'NEUTON challenge':'Quiz'}</small></div><b>{item.result_available && item.score !== null && item.total ? `${item.score}/${item.total}` : 'Awaiting result'}</b></li>)}</ol> : <div className="points-empty"><p>Your route appears here as you complete activities.</p></div>}
      </section>
    </div>
  </section>
}
