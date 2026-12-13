import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import type { Activity, History, User } from './App'
import './student-portal.css'

type Dashboard = { activities: Activity[]; history: History[]; user: User }
const activityName = (kind: string) => kind === 'challenge' ? 'NEUTON challenge' : 'Quiz'

export default function StudentPortal({user, load}: {user: User; load: () => Promise<Dashboard>}) {
  const [data, setData] = useState<Dashboard>({activities: [], history: [], user})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('all')
  const [level, setLevel] = useState('')
  async function refresh() {
    try { setData(await load()) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'We couldn’t load your portal. Please try again.') }
    finally { setLoading(false) }
  }
  useEffect(() => {
    let active = true
    load().then(next => {if (active) setData(next)}, reason => {if (active) setError(reason instanceof Error ? reason.message : 'We couldn’t load your portal. Please try again.')}).finally(() => {if (active) setLoading(false)})
    return () => {active = false}
  }, [load])
  const current = data.user
  const levels = [...new Set(data.activities.map(a => a.level).filter(Boolean))].sort()
  const available = data.activities.filter(a => a.available && !a.submitted)
  const challenges = available.filter(a => a.kind === 'challenge')
  const filtered = data.activities.filter(a => (kind === 'all' || a.kind === kind) && (!level || a.level === level) && `${a.title} ${a.description} ${a.institution}`.toLowerCase().includes(query.trim().toLowerCase()))
  const hasFilters = Boolean(query || level || kind !== 'all')
  const clearFilters = () => {setQuery(''); setLevel(''); setKind('all')}
  const firstName = current.full_name.trim().split(/\s+/)[0] || current.username
  const initials = current.full_name.trim().split(/\s+/).slice(0,2).map(name => name[0]).join('').toUpperCase() || '?'
  return <main className="student-space">
    <nav className="student-breadcrumb" aria-label="Breadcrumb"><Link to="/">SCOPE</Link><span aria-hidden="true">/</span><span>My universe</span></nav>
    <section className="student-welcome">
      <div><p className="eyebrow">A little curiosity. A world of possibility.</p><h1>Hey {firstName},<br/>what’s next?</h1><p>Your next discovery could be one question away.</p><div className="student-welcome-actions"><a className="button button-primary" href="#explore-activities">Explore activities <span aria-hidden="true">↗</span></a><a href="#activity-history">My results</a><Link to="/profile">Edit my profile</Link></div></div>
      <div className="student-welcome-art" aria-hidden="true"><span className="student-orbit"/><span className="student-orbit second"/><span className="student-spark">✦</span><span className="student-art-label">YOUR<br/>UNIVERSE.</span><span className="student-tiny-star">✳</span></div>
    </section>
    {new URLSearchParams(window.location.search).has('expired') && <p role="status" className="student-notice">Time is up. Answers saved before the deadline have been recorded.</p>}
    <section className="student-stats" aria-label="Your progress">
      {[['✦',current.points,'Points collected','From taking part and answering correctly'],['↗',current.momentum,'Challenge momentum','Consecutive eligible challenges completed'],['🍎',current.apples,'Apples collected','A little encouragement from NEUTON']].map(([icon,value,title,description]) => <article key={title}><span className="student-stat-icon" aria-hidden="true">{icon}</span><div><strong>{value}</strong><h2>{title}</h2><p>{description}</p></div></article>)}
    </section>
    <div className="student-layout">
      <div className="student-main">
        <section className="student-panel student-explore" id="explore-activities" aria-labelledby="explore-title">
          <div className="student-section-heading"><div><p className="eyebrow">Pick your next adventure</p><h2 id="explore-title">Explore activities</h2></div>{!loading && !error && <span className="student-count">{available.length} ready to try</span>}</div>
          <div className="student-search-row"><label className="student-search"><span>Find an activity</span><input type="search" placeholder="Search quizzes, challenges, or hosts" value={query} onChange={e => setQuery(e.target.value)}/></label><label className="student-level"><span>Learning level</span><select aria-label="Learning level" value={level} onChange={e => setLevel(e.target.value)}><option value="">All levels</option>{levels.map(value => <option key={value}>{value}</option>)}</select></label></div>
          <div className="student-tabs" role="group" aria-label="Activity type">{[['all','Everything'],['quiz','Quizzes'],['challenge','NEUTON challenges']].map(([value,label]) => <button key={value} type="button" aria-pressed={kind === value} onClick={() => setKind(value)}>{label}</button>)}</div>
          {loading ? <div className="student-empty" role="status"><span aria-hidden="true">✳</span><h3>Gathering your next adventures…</h3><p>Your activities will appear here in a moment.</p></div> : error ? <div className="student-empty" role="alert"><h3>Let’s try that again</h3><p>{error}</p><button className="button button-secondary" type="button" onClick={() => {setLoading(true);setError('');void refresh()}}>Reload activities</button></div> : filtered.length ? <><p className="student-results-count" aria-live="polite">{filtered.length} {filtered.length === 1 ? 'activity' : 'activities'} to explore</p><div className="student-activity-grid">{filtered.map(activity => <article className={`student-activity ${activity.kind === 'challenge' ? 'is-challenge' : ''}`} key={activity.id}>
            <div className="student-activity-top"><span className="student-kind">{activityName(activity.kind)}</span><span className={`student-status ${activity.submitted ? 'is-complete' : activity.available ? 'is-open' : ''}`}>{activity.submitted ? 'Completed' : activity.available ? 'Open now' : 'Not open'}</span></div>
            <h3>{activity.title}</h3><p className="student-activity-description">{activity.description || 'Bring your curiosity and see what you discover.'}</p>
            <ul className="student-activity-meta" aria-label="Activity details"><li>{activity.duration_minutes} min</li><li>{activity.level || 'All levels'}</li>{activity.institution && <li>Hosted by {activity.institution}</li>}</ul>
            {activity.available && !activity.submitted ? <Link className="button button-primary" to={'/activity/'+activity.id}>{activity.kind === 'challenge' ? 'Take the challenge' : 'Start quiz'} <span aria-hidden="true">→</span></Link> : activity.submitted ? <a className="student-history-link" href="#activity-history">See your activity history <span aria-hidden="true">↗</span></a> : <p className="student-closed-note">Come back when submissions open.</p>}
          </article>)}</div></> : <div className="student-empty"><span aria-hidden="true">✦</span><h3>{hasFilters ? 'No activities match just yet' : 'Your next adventure is on its way'}</h3><p>{hasFilters ? 'Try a different search or explore all available activities.' : 'New quizzes and NEUTON challenges will appear here when they’re published.'}</p>{hasFilters && <button type="button" className="button button-secondary" onClick={clearFilters}>Clear filters</button>}</div>}
        </section>
        <section className="student-panel student-history" id="activity-history" aria-labelledby="history-title"><div className="student-section-heading"><div><p className="eyebrow">Every attempt is part of your story</p><h2 id="history-title">Your activity history</h2></div></div>
          {loading ? <p role="status">Loading your activity history…</p> : error ? <p>Your history will appear when your portal reconnects.</p> : data.history.length ? <div className="student-history-list">{data.history.map(item => <article key={item.id}><span className={`student-history-icon ${item.kind === 'challenge' ? 'is-challenge' : ''}`} aria-hidden="true">{item.kind === 'challenge' ? '✳' : '?'}</span><div><h3>{item.title}</h3><p>{activityName(item.kind)}{item.submitted_at && <> · {new Date(item.submitted_at).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'})}</>}</p></div><div className="student-history-score">{item.result_available ? <><strong>{item.score} / {item.total}</strong><Link to={'/result/'+item.id}>View result →</Link></> : <span>Result pending</span>}</div></article>)}</div> : <div className="student-empty student-history-empty"><h3>A fresh start. Plenty to discover.</h3><p>Your completed activities and released results will stay here, ready to revisit.</p><a href="#explore-activities" className="student-history-link">Find your first activity →</a></div>}
        </section>
      </div>
      <aside className="student-sidebar" aria-label="Your profile and NEUTON">
        <section className="student-panel student-profile"><div className="student-profile-top"><span className="student-avatar" aria-hidden="true">{initials}</span><span className="student-profile-label">EXPLORER PROFILE</span></div><h2>{current.full_name}</h2><p className="student-handle">@{current.username}</p><dl><div><dt>School / organization</dt><dd>{current.school || 'Add your school or organization'}</dd></div><div><dt>Learning level</dt><dd>{current.level || 'Add your learning level'}</dd></div></dl><Link className="button button-secondary" to="/profile">Edit profile <span aria-hidden="true">↗</span></Link></section>
        <section className="student-panel student-neuton"><div className="student-neuton-art"><img src="/assets/neuton.png" alt="NEUTON with an apple"/></div><p className="eyebrow">A challenge from NEUTON</p><h2>{loading ? 'A little brain stretch?' : challenges.length ? 'Ready when you are.' : 'Good ideas take a moment.'}</h2><p>{loading ? 'New questions. Fresh perspectives.' : challenges.length ? 'Complete a challenge to carry your momentum forward. Getting it right is a bonus.' : 'Check the activity list for upcoming challenges. Your momentum pauses when none are eligible.'}</p>{challenges.length > 0 && <Link className="button button-primary" to={'/activity/'+challenges[0].id}>Meet your next challenge →</Link>}<div className="student-neuton-note"><span aria-hidden="true">🍎</span><span>Your apples live right here in your profile.</span></div></section>
      </aside>
    </div>
  </main>
}
