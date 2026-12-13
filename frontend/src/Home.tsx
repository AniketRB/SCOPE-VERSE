import { useMissionFlight, MISSION_DURATION } from './useMissionFlight'
import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'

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

export default function Home() {
  const { playing, running, run, rocketRef, replay, skip } = useMissionFlight()
  return <main className={`mission-home${playing ? ' mission-playing' : ''}${running ? ' mission-running' : ''}`} style={{ '--mission-duration': `${MISSION_DURATION}ms` } as CSSProperties}>
    {playing && <div key={run} className="mission-film" role="region" aria-label="SCOPE mission introduction">
      <button className="mission-film-skip" type="button" onClick={skip}>Skip intro <span>×</span></button>
      <div className="mission-backdrop" aria-hidden="true" />
      <div className="mission-stars" aria-hidden="true" />
      <div className="mission-moon" aria-hidden="true"><span /><i /></div>
      <div className="mission-launchpad" aria-hidden="true"><span>LAUNCH PAD 01</span><i /><i /><b /></div>
      <div className="mission-orbital-world" aria-hidden="true"><i /><b /><span>NEW WORLDS AHEAD</span></div>
      <div className="mission-satellite" aria-hidden="true"><i /><span>&#10022;</span><i /></div>
      <div className="mission-discovery" aria-hidden="true"><span>?</span><span>&#9823;</span><span>&#10022;</span><span>&#127822;</span><i /></div>
      <div className="mission-asteroid mission-asteroid-one" aria-hidden="true" />
      <div className="mission-asteroid mission-asteroid-two" aria-hidden="true" />
      <div className="mission-asteroid mission-asteroid-three" aria-hidden="true" />
      <div className="mission-nebula" aria-hidden="true"><i /><i /><i /><i /><i /><i /></div>
      <div className="mission-scenes" aria-hidden="true">
        <div><span>MISSION 01 / 05 · LIFT OFF</span><strong>EVERY JOURNEY<br />STARTS SOMEWHERE.</strong><p>Curiosity: ready for launch.</p></div>
        <div><span>MISSION 02 / 05 · THE ORBITAL GARDEN</span><strong>A SMALL ROCKET.<br />SOME BIG IDEAS.</strong><p>New world spotted. Curiosity levels: ridiculous.</p></div>
        <div><span>MISSION 03 / 05 · ASTEROID FIELD</span><strong>THINK FAST.<br />DODGE FASTER.</strong><p>A little challenge makes the journey fun.</p></div>
        <div><span>MISSION 04 / 05 · THE COLOUR CURRENT</span><strong>TAKE THE<br />SCENIC ROUTE.</strong><p>Through rivers of stardust. No ordinary shortcuts.</p></div>
        <div><span>MISSION 05 / 05 · THE DISCOVERY ARCHIPELAGO</span><strong>SO MANY WORLDS.<br />YOUR NEXT MOVE?</strong><p>Questions, challenges, and one very opinionated apple.</p></div>
      </div>
      <div className="mission-final-card" aria-hidden="true"><p>WELCOME TO SCOPE</p><strong>YOUR CURIOSITY<br /><em>HAS A UNIVERSE.</em></strong><span>LET’S EXPLORE →</span></div>
      <div className="mission-arrival-glow" aria-hidden="true" /><div className="mission-progress" aria-hidden="true"><span>MISSION IN PROGRESS</span><i /></div>
    </div>}
    <section className="lp-hero mission-hero" id="top">
      <div className="lp-hero-copy mission-hero-copy">
        <p className="lp-eyebrow lp-scope-label"><span>SCOPE</span><strong>Student Competency &amp; Potential Evaluation</strong></p>
        <h1>YOUR NEXT<br />CHAPTER<br /><em className="lp-headline-em">STARTS <span className="lp-headline-here">HERE.</span></em></h1>
        <p className="lp-lead">Discover what you know, take on new challenges, and see how far curiosity can take you.</p>
        <div className="lp-actions"><Link className="lp-button lp-button-primary" to="/register">Create your profile <span>→</span></Link><a className="lp-button lp-button-secondary" href="#journey">Explore SCOPE <span>↓</span></a></div>
      </div>
      <div className="lp-hero-art mission-hero-art"><div className="lp-art-grid" /><div className="mission-planet" aria-hidden="true"><span /><i /><b /></div><div className="mission-art-stars" aria-hidden="true">✦ <span>✳</span> ·</div>
        <div className="lp-art-card"><span>SCOPE</span><strong>KNOW<br />YOUR<br />POTENTIAL</strong><small>Student Competency &amp; Potential Evaluation</small></div>
        <button ref={rocketRef} className="mission-rocket-button" type="button" onClick={replay} disabled={playing} aria-label="Replay the SCOPE rocket mission"><span className="mission-rocket-trail" aria-hidden="true" /><img src="/assets/rocket.png" alt="" /></button>
      </div>
    </section>
    <section className="lp-marquee" aria-label="SCOPE highlights"><div>DISCOVER <span>★</span> EXPLORE <span>★</span> THINK <span>★</span> GROW <span>★</span> YOUR LEARNING UNIVERSE <span>★</span></div></section>
    <section className="lp-section lp-how" id="journey"><div className="lp-section-heading"><div><p className="lp-kicker">Your journey starts here</p><h2>HOW IT WORKS</h2></div><span className="lp-heading-stamp">3 SIMPLE<br />STEPS</span></div><div className="lp-step-grid">{steps.map(([number,title,description],i)=><article className={'lp-step '+(['','lp-step-pink','lp-step-green'][i])} key={number}><span className="lp-step-number">{number}</span><h3>{title}</h3><p>{description}</p></article>)}</div></section>
    <section className="lp-section lp-about" id="about"><div className="lp-about-grid"><div className="lp-about-art" aria-label="A universe of curiosity"><span>✦</span><strong>YOUR UNIVERSE</strong><small>DISCOVER / EXPLORE / GROW</small></div><div className="lp-about-copy"><p className="lp-kicker">A universe of curiosity</p><h2>LEARN.<br />DISCOVER.<br /><em>MOVE FORWARD.</em></h2><p><strong>Every journey starts with a question.</strong> SCOPE brings quizzes, challenges and your progress together in one colorful place.</p><p>There is always something new to explore. Follow your curiosity, take your time, and find your own way forward.</p><Link className="lp-button lp-button-primary" to="/register">Start exploring <span>→</span></Link></div></div></section>
    <section className="lp-section lp-faq" id="faq"><div className="lp-section-heading"><div><p className="lp-kicker">Need to know</p><h2>FREQUENTLY ASKED</h2></div></div><div className="lp-faq-list">{faqs.map(([q,a])=><details key={q}><summary>{q}<span>+</span></summary><p>{a}</p></details>)}</div></section>
  </main>
}
