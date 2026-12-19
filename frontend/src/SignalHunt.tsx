import {useCallback,useEffect,useRef,useState} from 'react'
import {api,post} from './api'
import './signal-hunt.css'

type SignalSet={enabled:boolean;signal_date:string;refresh_at:string;patterns:number[][];best_score:number|null;plays:number;personal_best:number|null;days_played:number;score:number|null}
type Phase='idle'|'watch'|'repeat'|'round-result'|'saving'|'done'
const signals=[{name:'Star',icon:'✦',key:'1'},{name:'Moon',icon:'☾',key:'2'},{name:'Planet',icon:'◒',key:'3'},{name:'Comet',icon:'↗',key:'4'}]

export default function SignalHunt(){
 const [game,setGame]=useState<SignalSet|null>(null);const [error,setError]=useState('');const [phase,setPhase]=useState<Phase>('idle');const [round,setRound]=useState(0);const [lit,setLit]=useState<number|null>(null);const [guess,setGuess]=useState<number[]>([]);const [answers,setAnswers]=useState<number[][]>([]);const [message,setMessage]=useState('');const [revision,setRevision]=useState(0)
 const pads=useRef<HTMLDivElement>(null)
 const mounted=useRef(true);const saving=useRef(false)
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[])
 useEffect(()=>{let active=true;api<SignalSet>('/api/signal-hunt/').then(g=>{if(active){setGame(g);setError('')}},e=>{if(active)setError(e.message)});return()=>{active=false}},[revision])
 useEffect(()=>{
  if(phase!=='watch'||!game)return
  const timers:number[]=[];const sequence=game.patterns[round]
  sequence.forEach((value,index)=>{timers.push(window.setTimeout(()=>setLit(value),400+index*950));timers.push(window.setTimeout(()=>setLit(null),1000+index*950))})
  timers.push(window.setTimeout(()=>{setLit(null);setPhase('repeat')},400+sequence.length*950))
  const pause=()=>{if(document.hidden){setPhase('idle');setLit(null);setMessage('The signal paused while you were away. Start a fresh run when you are ready.')}}
  document.addEventListener('visibilitychange',pause)
  return()=>{timers.forEach(clearTimeout);document.removeEventListener('visibilitychange',pause)}
 },[phase,round,game])
 useEffect(()=>{if(phase==='repeat')pads.current?.querySelector('button')?.focus({preventScroll:true})},[phase])
 const choose=useCallback((value:number)=>{
  if(phase!=='repeat'||!game)return
  const next=[...guess,value];setGuess(next)
  if(next.length===game.patterns[round].length){setAnswers([...answers,next]);setPhase('round-result')}
 },[phase,game,guess,round,answers])
 function start(){setRound(0);setGuess([]);setAnswers([]);setLit(null);setMessage('');setError('');setPhase('watch')}
 function next(){setRound(r=>r+1);setGuess([]);setPhase('watch')}
 async function save(){
  if(!game||saving.current)return
  saving.current=true;setPhase('saving');setError('')
  try{const result=await post<SignalSet>('/api/signal-hunt/',{signal_date:game.signal_date,answers});if(mounted.current){setGame(result);setPhase('done')}}
  catch(e){if(mounted.current){setError((e as Error).message);setPhase('round-result')}}
  finally{saving.current=false}
 }
 function reload(){setPhase('idle');setError('');setGame(null);setRevision(n=>n+1)}
 if(game&&!game.enabled)return null
 const playing=phase==='watch'||phase==='repeat'||phase==='round-result'||phase==='saving'
 const matched=game&&answers[round]&&answers[round].every((v,i)=>v===game.patterns[round][i])
 return <section id="signal-hunt" className="signal-hunt" aria-labelledby="signal-hunt-title" onKeyDown={e=>{if(phase==='repeat'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&['1','2','3','4'].includes(e.key)){e.preventDefault();choose(Number(e.key)-1)}}}>
  <div className="signal-story"><p className="eyebrow">A LITTLE PLAY. A NEW DISCOVERY.</p><h2 id="signal-hunt-title">NEUTON’s<br/><em>Signal Hunt</em></h2><p>“I picked up a strange transmission. Can you send it back?”</p><p>Watch the lights, remember their order, then tap the same signals. Three rounds. One fresh signal set every day.</p><div className="signal-record"><span><strong>{game?.best_score==null?'—':`${game.best_score}/3`}</strong>Today’s best</span><span><strong>{game?.personal_best==null?'—':`${game.personal_best}/3`}</strong>Personal best</span><span><strong>{game?.days_played||0}</strong>Signal days played</span></div><small>Practice for the fun of it. Quiz points and challenge Momentum are tracked separately.</small></div>
  <div className="signal-console">
   {error&&<div className="signal-error" role="alert"><p>{error}</p><button onClick={reload}>Reload today’s signal ↻</button></div>}
   {!game&&!error&&<p role="status">Tuning into today’s signal…</p>}
   {game&&<><header><span>TRANSMISSION / {game.signal_date}</span><b>{playing?`ROUND ${round+1} / 3`:'NEUTON / LIVE'}</b></header><p className="signal-instruction" role="status" aria-live="polite">{phase==='idle'?'Ready to tune in?':phase==='watch'?'Watch the signal…':phase==='repeat'?`Your turn · ${guess.length} of ${game.patterns[round].length} signals entered`:phase==='round-result'?(matched?'Signal received. Perfect match!':'A different signal! Take a look, then keep going.'):phase==='saving'?'Saving your run…':`Transmission complete: ${game.score} of 3 signals matched.`}</p>
   <div ref={pads} className="signal-pads" aria-label="Signal controls">{signals.map((s,i)=><button key={s.name} className={`signal-pad signal-${i}${lit===i?' is-lit':''}`} aria-label={`${s.name}, key ${s.key}`} aria-disabled={phase!=='repeat'} tabIndex={phase==='repeat'?0:-1} onClick={()=>choose(i)}><span aria-hidden="true">{s.icon}</span><strong>{s.name}</strong><kbd>{s.key}</kbd></button>)}</div><span className="sr-only" role="status" aria-live="polite">{lit===null?'':signals[lit].name}</span>
   {phase==='repeat'&&<div className="signal-input-progress" aria-label={`${guess.length} signals entered`}>{game.patterns[round].map((_,i)=><i key={i} className={i<guess.length?'filled':''}>{guess[i]!=null?signals[guess[i]].icon:'·'}</i>)}</div>}
   {phase==='round-result'&&<div className="signal-round-review"><p>The transmission: <strong>{game.patterns[round].map(i=>signals[i].name).join(' → ')}</strong></p><p>Your reply: {answers[round].map(i=>signals[i].name).join(' → ')}</p></div>}
   <div className="signal-actions">{phase==='idle'&&<button className="button button-primary" onClick={start}>{game.plays?'Try today’s signal again →':'Start Signal Hunt →'}</button>}{phase==='round-result'&&(round<2?<button className="button button-primary" onClick={next}>Next signal →</button>:<button className="button button-primary" onClick={()=>void save()}>Save my run →</button>)}{phase==='done'&&<><p>{game.score===3?'“Flawless transmission! Even my apple is impressed.”':'“Every explorer starts with a little static. Have another go!”'}</p><button className="button button-primary" onClick={start}>Play again ↻</button></>}</div>
   {message&&<p role="status">{message}</p>}<footer>Fresh signals arrive at midnight India time. {game.plays>0?`${game.plays} ${game.plays===1?'run':'runs'} saved today.`:'Your first run is waiting.'}</footer></>}
  </div>
 </section>
}
