import { useMissionFlight, MISSION_DURATION } from './useMissionFlight'
import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { createPortal } from 'react-dom'

const steps = [
  ['01', 'Create your profile', 'One profile for everything you discover on SCOPE.'],
  ['02', 'Explore the multiverse', 'Find quizzes, meet NEUTON, and discover new challenges.'],
  ['03', 'Make it your journey', 'Collect apples, see your progress, and keep discovering.'],
]
const faqs = [
  ['What is SCOPE?', 'SCOPE is a space for curious minds to explore activities, try quizzes and discover something new.'],
  ['Who can join?', 'Learners from different backgrounds and levels can create a profile and explore available activities.'],
  ['What is NEUTON’s Challenge?', 'NEUTON presents challenges you can attempt during their open window. Your results appear when they are released.'],
  ['What is Momentum?', 'Momentum tracks consecutive NEUTON challenges you complete, whether your answer is right or wrong.'],
  ['Where are my results?', 'Your profile keeps your activity history and available results together.'],
]

const worlds = [
  { className: 'planet-logos', image: '/planets/logos.svg', alt: 'Violet geometric planet with connected logic nodes', eyebrow: '01 / LOGIC SYSTEMS', name: 'LOGOS', message: 'The planet of logic. Trace the patterns, test the proof, and find the clean path through every problem.', badge: 'THINK. CONNECT. SOLVE.', discovery: 'logos', start: 3100, end: 4900, orbitPhase: 240, orbitTilt: -18, fallback: '#a899ff' },
  { className: 'planet-verdant', image: '/planets/verdant.svg', alt: 'Green knowledge planet with booklike terraces and branching trees', eyebrow: '02 / KNOWLEDGE GARDENS', name: 'VERDANT', message: 'A living world of knowledge. Every idea takes root, branches out, and connects to something new.', badge: 'LEARN. GROW. DISCOVER.', discovery: 'verdant', start: 4900, end: 6700, orbitPhase: 60, orbitTilt: 18, fallback: '#70d99a' },
  { className: 'planet-inegnia', image: '/planets/inegnia.svg', alt: 'Pink creativity planet with paintbrush and colorful cut paper', eyebrow: '03 / CREATIVE ORBIT', name: 'INEGNIA', message: 'The creativity planet. Remix what you know, follow the unexpected, and turn strange ideas into bright ones.', badge: 'IMAGINE. EXPERIMENT. CREATE.', discovery: 'inegnia', start: 6700, end: 8500, orbitPhase: 240, orbitTilt: -18, fallback: '#ff78ad' },
  { className: 'planet-quanta', image: '/planets/quanta.svg', alt: 'Blue science and mathematics planet with equations and atom orbits', eyebrow: '04 / SCIENCE + MATHEMATICS', name: 'QUANTA', message: 'From atoms to equations, explore the rules that shape the universe—and the questions still waiting.', badge: 'QUESTION. CALCULATE. UNDERSTAND.', discovery: 'quanta', start: 8500, end: 10300, orbitPhase: 60, orbitTilt: 18, fallback: '#5276ff' },
]

type DiscoveryKind = typeof worlds[number]['discovery']

function PlanetDiscovery({ type }: { type: DiscoveryKind }) {
  if (type === 'logos') return <div className="mission-discovery mission-discovery-logos" aria-hidden="true"><svg viewBox="0 0 100 100">
    <g className="discovery-lines"><path className="discovery-line" pathLength="100" d="M8 46h16V26h18m-6 0v-9h12M63 17h16v18h14M9 72h19V58h13v-9h18m-2 20h17v14h18"/><path className="discovery-line" pathLength="100" d="M74 48h13V61h8M16 32h9v-9m37 37h10v11"/></g>
    <g className="discovery-nodes"><circle className="discovery-node" cx="24" cy="26" r="2"/><circle className="discovery-node" cx="63" cy="17" r="2"/><circle className="discovery-node" cx="79" cy="35" r="2"/><circle className="discovery-node" cx="28" cy="72" r="2"/><circle className="discovery-node" cx="77" cy="83" r="2"/></g>
    <path className="discovery-pattern" d="M40 39h19v19H40z M44 54l6-12 6 12z"/><path className="discovery-marker" d="M84 68l2.4 5.6 5.6 2.4-5.6 2.4-2.4 5.6-2.4-5.6-5.6-2.4 5.6-2.4z"/>
  </svg></div>
  if (type === 'verdant') return <div className="mission-discovery mission-discovery-verdant" aria-hidden="true"><svg viewBox="0 0 100 100">
    <g className="discovery-lines"><path className="discovery-line" pathLength="100" d="M50 92V55m0 18L32 57m18 8 18-17M50 55 38 37m12 18 13-20m-31 22-9-10m45-1 12-11"/></g>
    <g className="discovery-leaves"><path className="discovery-piece" d="M31 58q-17-2-14-17 15 0 14 17z"/><path className="discovery-piece" d="M67 48q2-17 17-15 1 15-17 15z"/><path className="discovery-piece" d="M38 38q-15-8-8-20 14 5 8 20z"/><path className="discovery-piece" d="M63 36q4-16 18-13-1 15-18 13z"/></g>
    <g className="discovery-book"><path className="discovery-piece" d="M27 72q12-5 23 2v14q-11-7-23-2z"/><path className="discovery-piece" d="M73 72q-12-5-23 2v14q11-7 23-2z"/><path className="discovery-line" pathLength="100" d="M50 74v15"/></g>
    <path className="discovery-marker" d="M83 16l2.2 5.1 5.1 2.2-5.1 2.2-2.2 5.1-2.2-5.1-5.1-2.2 5.1-2.2z"/>
  </svg></div>
  if (type === 'inegnia') return <div className="mission-discovery mission-discovery-inegnia" aria-hidden="true"><svg viewBox="0 0 100 100">
    <g className="discovery-creations"><path className="discovery-piece" d="M15 37 22 24l7 13z"/><rect className="discovery-piece" x="73" y="20" width="10" height="10"/><circle className="discovery-piece" cx="18" cy="69" r="5"/><path className="discovery-piece" d="m73 65 5-5 5 5-5 5z"/><path className="discovery-piece" d="M39 14h12v3H39z"/></g>
    <g className="discovery-lines"><path className="discovery-line" pathLength="100" d="M23 37 39 45m22-20-8 17m25-10-14 13M25 67l16-10m33 10L63 58m-12 18v-9"/></g>
    <path className="discovery-pattern" d="M42 41h17v17H42z M48 37l8 8-8 8-8-8z"/><path className="discovery-marker" d="M84 39l2.4 5.6 5.6 2.4-5.6 2.4-2.4 5.6-2.4-5.6-5.6-2.4 5.6-2.4z"/>
  </svg></div>
  return <div className="mission-discovery mission-discovery-quanta" aria-hidden="true"><svg viewBox="0 0 100 100">
    <g className="discovery-lines"><ellipse className="discovery-line" pathLength="100" cx="50" cy="50" rx="38" ry="15" transform="rotate(-32 50 50)"/><ellipse className="discovery-line" pathLength="100" cx="50" cy="50" rx="38" ry="15" transform="rotate(32 50 50)"/><path className="discovery-line" pathLength="100" d="M18 76h19V62h13v-9h16v15h16"/></g>
    <g className="discovery-nodes"><circle className="discovery-node" cx="22" cy="34" r="2"/><circle className="discovery-node" cx="78" cy="34" r="2"/><circle className="discovery-node" cx="22" cy="66" r="2"/><circle className="discovery-node" cx="78" cy="66" r="2"/><circle className="discovery-node discovery-node-core" cx="50" cy="50" r="2.7"/></g>
    <g className="discovery-symbols"><text x="10" y="19">π</text><text x="76" y="22">Σ</text><text x="12" y="91">√</text><text x="79" y="88">Δ</text></g>
    <path className="discovery-marker" d="M50 7l2.2 5.1 5.1 2.2-5.1 2.2-2.2 5.1-2.2-5.1-5.1-2.2 5.1-2.2z"/>
  </svg></div>
}

function MissionConvergence() {
  return <div className="mission-convergence" aria-hidden="true">
    <svg className="mission-convergence-traces" viewBox="0 0 100 100" preserveAspectRatio="none">
      <path className="convergence-trace convergence-trace-logos" pathLength="100" d="M15 25 50 50"/>
      <path className="convergence-trace convergence-trace-verdant" pathLength="100" d="M85 25 50 50"/>
      <path className="convergence-trace convergence-trace-inegnia" pathLength="100" d="M15 75 50 50"/>
      <path className="convergence-trace convergence-trace-quanta" pathLength="100" d="M85 75 50 50"/>
    </svg>
    <span className="mission-convergence-motif convergence-motif-logos"><svg viewBox="0 0 48 48"><path d="M10 24h8V12h12v8h8M18 24v12h12v-8h8"/><circle cx="10" cy="24" r="3"/><circle cx="30" cy="12" r="3"/><circle cx="38" cy="32" r="3"/></svg></span>
    <span className="mission-convergence-motif convergence-motif-verdant"><svg viewBox="0 0 48 48"><path d="M24 39V12m0 18L13 19m11 5 12-11"/><path d="M13 19c0 8 5 11 11 11 0-7-4-11-11-11Zm23-8c-7 0-11 4-12 12 7 0 12-4 12-12Z"/></svg></span>
    <span className="mission-convergence-motif convergence-motif-inegnia"><svg viewBox="0 0 48 48"><path d="m24 7 4.5 11.5L41 24l-12.5 5.5L24 41l-4.5-11.5L7 24l12.5-5.5z"/><path d="M24 19v10m-5-5h10"/></svg></span>
    <span className="mission-convergence-motif convergence-motif-quanta"><svg viewBox="0 0 48 48"><ellipse cx="24" cy="24" rx="18" ry="7"/><ellipse cx="24" cy="24" rx="18" ry="7" transform="rotate(60 24 24)"/><circle cx="24" cy="24" r="3"/></svg></span>
    <svg className="mission-convergence-emblem" viewBox="0 0 100 100">
      <g className="convergence-rays"><path d="M50 26V12m0 62v14M26 50H12m62 0h14M33 33 23 23m44 44 10 10m0-44L67 33M33 67 23 77"/></g>
      <path className="convergence-spark" d="M50 43v14M43 50h14"/>
      <path className="convergence-star" d="m50 31 6.4 12.6L70 50l-13.6 6.4L50 70l-6.4-13.6L30 50l13.6-6.4z"/>
    </svg>
  </div>
}

const smokeRandom = (seed: number) => {
  const value = Math.sin(seed * 127.1 + 311.7) * 43758.5453123
  return value - Math.floor(value)
}

export default function Home() {
  const { playing, running, run, rocketRef, smokeOrigin, replay, skip } = useMissionFlight()
  const smokePuffs = Array.from({ length: 20 }, (_, index) => {
    const column = index % 5
    const row = Math.floor(index / 5)
    const random = (salt: number) => smokeRandom(run * salt + index * (salt + 3))
    const x = Math.max(1, Math.min(99, (column + .5) * 20 + (random(37) - .5) * 12))
    const y = Math.max(2, Math.min(98, (row + .5) * 25 + (random(53) - .5) * 14))
    const size = .78 + random(71) * .44
    const palette = ['#d8dbe2', '#eef0f2', '#b8bec8', '#c9cdd5']
    const color = palette[Math.floor(random(97) * palette.length)]
    const radius = Array.from({ length: 8 }, (_, part) => `${Math.round(28 + random(131 + part) * 46)}%`)
    const lobeRadius = (salt: number) => {
      const values = Array.from({ length: 8 }, (_, part) => `${Math.round(25 + random(salt + part) * 55)}%`)
      return `${values.slice(0, 4).join(' ')} / ${values.slice(4).join(' ')}`
    }
    const originX = Number.parseFloat(smokeOrigin.x)
    const originY = Number.parseFloat(smokeOrigin.y)
    const distance = Math.hypot((x - originX) / 100, (y - originY) / 100)
    const delay = Math.round(distance * 250 + random(113) * 55)
    return {
      x, y, size, color, delay,
      radius: `${radius.slice(0, 4).join(' ')} / ${radius.slice(4).join(' ')}`,
      lobeOneWidth: `${38 + random(151) * 38}%`,
      lobeOneHeight: `${38 + random(157) * 48}%`,
      lobeOneLeft: `${4 + random(163) * 43}%`,
      lobeOneTop: `${-35 + random(167) * 17}%`,
      lobeOneRadius: lobeRadius(173),
      lobeTwoWidth: `${32 + random(181) * 42}%`,
      lobeTwoHeight: `${34 + random(191) * 52}%`,
      lobeTwoRight: `${3 + random(199) * 42}%`,
      lobeTwoTop: `${-29 + random(211) * 18}%`,
      lobeTwoRadius: lobeRadius(223),
      tiltStart: `${Math.round(-12 + random(227) * 24)}deg`,
      tiltEnd: `${Math.round(-8 + random(229) * 16)}deg`,
    }
  })
  return <main className={`mission-home${playing ? ' mission-playing' : ''}${running ? ' mission-running' : ''}`} style={{ '--mission-duration': `${MISSION_DURATION}ms` } as CSSProperties}>
    {playing && createPortal(<>
      <div key={run} className={`mission-film${running ? ' is-running' : ''}`} style={{ '--mission-duration': `${MISSION_DURATION}ms` } as CSSProperties} role="region" aria-label="SCOPE planet exploration intro">
      <div className="mission-backdrop" aria-hidden="true" />
      <div className="mission-stars" aria-hidden="true" />
      <div className="mission-scenery" aria-hidden="true">
        <div className="mission-launch-station"><div className="mission-station-tower"/><div className="mission-station-deck"/><div className="mission-station-platform"/><span className="mission-station-label">SCOPE / FLIGHT DECK</span></div>
        <div className="mission-countdown"><span>MISSION CONTROL / SEQUENCE</span><strong>3 — 2 — 1</strong><span>IGNITION</span></div>
        <div className="mission-launch-plume"/><div className="mission-launch-smoke"/>
        <div className="mission-planets">{worlds.map(world => {
          return <section className={`mission-planet-stop ${world.className}`} key={world.name} data-world={world.name} data-start={world.start} data-end={world.end} data-orbit-phase={world.orbitPhase} data-orbit-tilt={world.orbitTilt} style={{ '--orbit-phase': `${world.orbitPhase}deg`, '--orbit-tilt': `${world.orbitTilt}deg`, '--planet-fallback-color': world.fallback } as CSSProperties}>
          <span className="mission-orbit-line"/>
          <div className="mission-orbit-rig mission-orbit-back" aria-hidden="true"><span className="mission-orbit-ship"><img src="/assets/rocket.png" alt=""/></span></div>
          <img className="mission-world-art" data-mission-asset={world.name} src={world.image} alt={world.alt}/>
          <PlanetDiscovery type={world.discovery}/>
          <div className="mission-orbit-rig mission-orbit-front" aria-hidden="true"><span className="mission-orbit-ship"><img src="/assets/rocket.png" alt=""/></span></div>
          <div className="mission-planet-copy"><small>{world.eyebrow}</small><h2>{world.name}</h2><p>{world.message}</p><b>{world.badge}</b></div>
        </section>})}</div>
        <div className="mission-far-light" aria-hidden="true"><i/><i/><i/></div><div className="mission-final-whisper"><small>THE NEXT QUESTION</small><strong>OUT THERE,<br/>A NEW LIGHT.</strong><p>Somewhere beyond the frame, something begins.</p></div>
      </div>
      <div className="mission-counter" aria-hidden="true"><label><span className="countdown-label">LIFTOFF IMMINENT</span><span className="count-world-1">WORLD 01 / 04 · LOGOS</span><span className="count-world-2">WORLD 02 / 04 · VERDANT</span><span className="count-world-3">WORLD 03 / 04 · INEGNIA</span><span className="count-world-4">WORLD 04 / 04 · QUANTA</span><span className="count-departure">INTO THE UNKNOWN</span></label><i><b/></i></div>
      </div>
      <MissionConvergence/>
      <div key={`transition-${run}`} className="mission-transition-wipe" aria-hidden="true">
        <div className="mission-final-card"><p>WELCOME TO SCOPE</p><strong>YOUR CURIOSITY<br/><em>HAS A UNIVERSE.</em></strong><span>LET'S EXPLORE <b>→</b></span></div>
      </div>
      <button className="mission-film-skip" style={{ '--mission-duration': `${MISSION_DURATION}ms` } as CSSProperties} type="button" onClick={skip}>Skip intro <span>×</span></button>
      <div key={`smoke-${run}`} className="mission-click-smoke" style={{ '--smoke-origin-x': smokeOrigin.x, '--smoke-origin-y': smokeOrigin.y } as CSSProperties} aria-hidden="true">
        <i className="mission-smoke-ignition" />
        {smokePuffs.map((puff, index) => <i className="mission-smoke-puff" key={index} style={{ '--puff-x': `${puff.x}%`, '--puff-y': `${puff.y}%`, '--puff-size': puff.size, '--puff-color': puff.color, '--puff-delay': `${puff.delay}ms`, '--puff-radius': puff.radius, '--lobe-one-width': puff.lobeOneWidth, '--lobe-one-height': puff.lobeOneHeight, '--lobe-one-left': puff.lobeOneLeft, '--lobe-one-top': puff.lobeOneTop, '--lobe-one-radius': puff.lobeOneRadius, '--lobe-two-width': puff.lobeTwoWidth, '--lobe-two-height': puff.lobeTwoHeight, '--lobe-two-right': puff.lobeTwoRight, '--lobe-two-top': puff.lobeTwoTop, '--lobe-two-radius': puff.lobeTwoRadius, '--puff-tilt-start': puff.tiltStart, '--puff-tilt-end': puff.tiltEnd } as CSSProperties}><b/></i>)}
      </div>
    </>, document.body)}
    <section className="lp-hero mission-hero" id="top">
      <div className="lp-hero-copy mission-hero-copy">
        <p className="lp-eyebrow lp-scope-label"><span>SCOPE</span><strong>Student Competency &amp; Potential Evaluation</strong></p>
        <h1>YOUR NEXT<br/>CHAPTER<br/><em className="lp-headline-em">STARTS <span className="lp-headline-here">HERE.</span></em></h1>
        <p className="lp-lead">Discover what you know, take on new challenges, and see how far curiosity can take you.</p>
        <div className="lp-actions"><Link className="lp-button lp-button-primary" to="/register">Create your profile <span>→</span></Link><a className="lp-button lp-button-secondary" href="#journey">Explore SCOPE <span>↓</span></a></div>
        <p className="student-signin-prompt">Already have a profile? <Link className="student-signin-button" to="/login">Sign in to your portal →</Link></p>
      </div>
      <div className="lp-hero-art mission-hero-art"><div className="mission-art-background"><div className="lp-art-grid"/><div className="mission-planet" aria-hidden="true"><span/><i/><b/></div><div className="mission-art-stars" aria-hidden="true">✦ <span>✳</span> ·</div></div>
        <div className="lp-art-card"><span>SCOPE</span><strong>KNOW<br/>YOUR<br/>POTENTIAL</strong><small>Student Competency &amp; Potential Evaluation</small></div>
        <button ref={rocketRef} className="mission-rocket-button" type="button" onClick={replay} disabled={playing} aria-label="Replay the SCOPE rocket mission"><span className="mission-rocket-trail" aria-hidden="true"><i className="mission-flame-outer"/><i className="mission-flame-middle"/><i className="mission-flame-core"/></span><span className="mission-rocket-sparks" aria-hidden="true"><i/><i/><i/></span><img data-mission-asset="rocket" src="/assets/rocket.png" alt=""/></button>
      </div>
    </section>
    <section className="lp-marquee" aria-label="SCOPE highlights"><div>DISCOVER <span>★</span> EXPLORE <span>★</span> THINK <span>★</span> GROW <span>★</span> YOUR LEARNING UNIVERSE <span>★</span></div></section>
    <section className="lp-section lp-how" id="journey"><div className="lp-section-heading"><div><p className="lp-kicker">Your journey starts here</p><h2>HOW IT WORKS</h2></div><span className="lp-heading-stamp">3 SIMPLE<br/>STEPS</span></div><div className="lp-step-grid">{steps.map(([number,title,description],i)=><article className={'lp-step '+(['','lp-step-pink','lp-step-green'][i])} key={number}><span className="lp-step-number">{number}</span><h3>{title}</h3><p>{description}</p></article>)}</div></section>
    <section className="lp-section lp-about" id="about"><div className="lp-about-grid"><div className="lp-about-art" aria-label="A universe of curiosity"><span>✦</span><strong>YOUR UNIVERSE</strong><small>DISCOVER / EXPLORE / GROW</small></div><div className="lp-about-copy"><p className="lp-kicker">A universe of curiosity</p><h2>LEARN.<br/>DISCOVER.<br/><em>MOVE FORWARD.</em></h2><p><strong>Every journey starts with a question.</strong> SCOPE brings quizzes, challenges and your progress together in one colorful place.</p><p>There is always something new to explore. Follow your curiosity, take your time, and find your own way forward.</p><Link className="lp-button lp-button-primary" to="/register">Start exploring <span>→</span></Link></div></div></section>
    <section className="lp-section lp-faq" id="faq"><div className="lp-section-heading"><div><p className="lp-kicker">Need to know</p><h2>FREQUENTLY ASKED</h2></div></div><div className="lp-faq-list">{faqs.map(([q,a])=><details key={q}><summary>{q}<span>+</span></summary><p>{a}</p></details>)}</div></section>
  </main>
}
