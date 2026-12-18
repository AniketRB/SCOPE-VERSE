import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import './admin-dashboard.css'

type ProfileRecord = {id:number;name:string;username:string;school:string;level:string;groups:string[];points:number}
type ResponseData = {profiles:ProfileRecord[]}

export default function AdminProfiles() {
  const [profiles,setProfiles] = useState<ProfileRecord[]>([])
  const [error,setError] = useState('')
  const [search,setSearch] = useState('')
  const [group,setGroup] = useState('')
  const [level,setLevel] = useState('')
  const [sort,setSort] = useState<'name'|'points'>('name')
  const [selected,setSelected] = useState<ProfileRecord|null>(null)

  useEffect(()=>{
    let active=true
    fetch('/api/admin/profiles/',{credentials:'same-origin'}).then(async response=>{
      const data=await response.json() as ResponseData|{error?:string}
      if(!response.ok)throw new Error('error' in data?data.error:'Could not load the learner directory.')
      if(active)setProfiles((data as ResponseData).profiles)
    }).catch(reason=>{if(active)setError((reason as Error).message)} )
    return()=>{active=false}
  },[])

  const groups=useMemo(()=>Array.from(new Set(profiles.flatMap(profile=>profile.groups))).sort(),[profiles])
  const levels=useMemo(()=>Array.from(new Set(profiles.map(profile=>profile.level).filter(Boolean))).sort(),[profiles])
  const filtered=useMemo(()=>profiles.filter(profile=>{
    const query=search.trim().toLowerCase()
    return (!query||`${profile.name} ${profile.username} ${profile.school} ${profile.level}`.toLowerCase().includes(query))
      &&(!group||profile.groups.includes(group))&&(!level||profile.level===level)
  }).sort((a,b)=>sort==='points'?b.points-a.points||a.name.localeCompare(b.name):a.name.localeCompare(b.name)),[profiles,search,group,level,sort])
  const schools=new Set(profiles.map(profile=>profile.school).filter(Boolean)).size
  const points=profiles.reduce((total,profile)=>total+profile.points,0)

  return <main className="admin-portal admin-directory">
    <header className="admin-portal-head">
      <div><p className="admin-overline"><span className="admin-pulse"/> SCOPE / PEOPLE</p><h1>Learner <em>directory</em></h1><p>Find the people exploring, learning, and earning their way through SCOPE.</p></div>
      <div className="admin-head-actions"><Link className="admin-native-link" to="/manage">← MISSION OVERVIEW</Link></div>
    </header>
    {error&&<p className="admin-error" role="alert">{error}</p>}
    {!error&&!profiles.length&&<section className="admin-loading" role="status">Loading learner profiles…</section>}
    {profiles.length>0&&<>
      <section className="directory-stats" aria-label="Directory summary">
        <article><span>PROFILES</span><strong>{profiles.length}</strong></article>
        <article><span>LEARNING CREWS</span><strong>{groups.length}</strong></article>
        <article><span>SCHOOLS</span><strong>{schools}</strong></article>
        <article><span>POINTS IN MOTION</span><strong>{points.toLocaleString()}</strong></article>
      </section>
      <section className="admin-panel directory-panel">
        <div className="directory-toolbar"><div><p className="admin-overline">ROSTER / {String(filtered.length).padStart(2,'0')} RESULTS</p><h2>All learners</h2><p>Search and sort the student profiles in your learning universe.</p></div><div className="directory-controls">
          <input aria-label="Search learners" placeholder="Search name, username, school…" value={search} onChange={event=>setSearch(event.target.value)}/>
          <select aria-label="Filter by crew" value={group} onChange={event=>setGroup(event.target.value)}><option value="">All crews</option>{groups.map(name=><option key={name}>{name}</option>)}</select>
          <select aria-label="Filter by level" value={level} onChange={event=>setLevel(event.target.value)}><option value="">All levels</option>{levels.map(name=><option key={name}>{name}</option>)}</select>
          <select aria-label="Sort learners" value={sort} onChange={event=>setSort(event.target.value as 'name'|'points')}><option value="name">Name A–Z</option><option value="points">Points: high to low</option></select>
        </div></div>
        <div className="directory-grid">{filtered.map((profile,index)=><button type="button" className={`directory-card directory-tone-${index%4} ${selected?.id===profile.id?'is-selected':''}`} key={profile.id} onClick={()=>setSelected(selected?.id===profile.id?null:profile)}>
          <span className="directory-avatar">{profile.name.split(/\s+/).map(part=>part[0]).slice(0,2).join('').toUpperCase()}</span>
          <span className="directory-identity"><strong>{profile.name}</strong><small>@{profile.username}</small><small>{profile.school||'School not listed'} · {profile.level||'Level not listed'}</small></span>
          <span className="directory-points"><strong>{profile.points}</strong><small>PTS</small></span>
          <span className="directory-group-row">{profile.groups.length?profile.groups.map(item=><i key={item}>{item}</i>):<i>Independent explorer</i>}</span>
        </button>)}</div>
        {!filtered.length&&<p className="admin-empty">No learner profiles match those filters.</p>}
        {selected&&<aside className="directory-selection" aria-live="polite"><span className="directory-avatar">{selected.name.split(/\s+/).map(part=>part[0]).slice(0,2).join('').toUpperCase()}</span><div><small>SELECTED EXPLORER</small><strong>{selected.name}</strong><span>@{selected.username} · {selected.school||'School not listed'} · {selected.level||'Level not listed'}</span></div><button onClick={()=>setSelected(null)}>CLOSE ×</button></aside>}
      </section>
      <p className="admin-data-note">Demo records are sample learners stored in the local database.</p>
    </>}
  </main>
}
