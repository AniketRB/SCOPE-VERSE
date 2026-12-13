import { useCallback, useLayoutEffect, useRef, useState } from 'react'

export const MISSION_DURATION = 18000

// Animate the landing-page rocket itself. Its last frame is its natural layout
// position, so removing the film never swaps rockets or changes coordinates.
export function useMissionFlight() {
  const [playing, setPlaying] = useState(() => {
    try { return !matchMedia('(prefers-reduced-motion: reduce)').matches && sessionStorage.getItem('scope-mission-seen-v2') !== '1' }
    catch { return false }
  })
  const [running, setRunning] = useState(false)
  const [run, setRun] = useState(0)
  const rocketRef = useRef<HTMLButtonElement>(null)
  const complete = useCallback(() => {
    setPlaying(false)
    setRunning(false)
    try { sessionStorage.setItem('scope-mission-seen-v2', '1') } catch { /* Storage is optional. */ }
  }, [])

  useLayoutEffect(() => {
    if (!playing) return
    let disposed = false
    let flight: Animation | undefined
    let frame = 0
    document.body.classList.add('mission-active')
    window.scrollTo({ top: 0, behavior: 'instant' })
    const media = matchMedia('(prefers-reduced-motion: reduce)')
    const onMotionChange = () => { if (media.matches) complete() }
    media.addEventListener('change', onMotionChange)
    const rocket = rocketRef.current!
    const keyframes = (): Keyframe[] => {
      const art = rocket.offsetParent as HTMLElement
      const box = art.getBoundingClientRect()
      const x = box.left + art.clientLeft + rocket.offsetLeft
      const y = box.top + art.clientTop + rocket.offsetTop
      const w = window.innerWidth
      const h = window.innerHeight
      const sky = Math.max(80, h * .54 - rocket.offsetHeight)
      const at = (offset: number, left: number, top: number, angle: number, scale = 1): Keyframe => ({
        offset, transform: `translate3d(${left - x}px,${top - y}px,0) rotate(${angle}deg) scale(${scale})`, opacity: 1,
        easing: 'cubic-bezier(.4,0,.2,1)',
      })
      return [
        at(0, -.3*w, .75*sky, -18), at(.12, .2*w, .5*sky, -22),
        at(.25, .58*w, .35*sky, 8), at(.32, .42*w, .8*sky, 18),
        at(.4, .62*w, .25*sky, -20), at(.47, .68*w, .7*sky, 10),
        at(.57, .44*w, .4*sky, -12), at(.67, .65*w, .5*sky, -5),
        at(.74, 1.16*w, .25*sky, -16),
        { ...at(.79, 1.16*w, .25*sky, -16), opacity: 0 },
        { ...at(.82, x + .25*w, y - .15*h, -12), opacity: 0 },
        at(.87, x + .14*w, y - .08*h, -8),
        at(.98, x, y, 0), { offset: 1, transform: 'none', opacity: 1 },
      ]
    }
    const resize = () => (flight?.effect as KeyframeEffect | null)?.setKeyframes(keyframes())
    window.addEventListener('resize', resize)
    const image = rocket.querySelector('img')!
    Promise.all([document.fonts.ready, image.decode().catch(() => {})]).then(() => {
      if (disposed) return
      frame = requestAnimationFrame(() => {
        if (disposed) return
        if (media.matches || !rocket.animate) { complete(); return }
        flight = rocket.animate(keyframes(), { duration: MISSION_DURATION, fill: 'both' })
        setRunning(true)
        flight.finished.then(() => { if (!disposed) complete() }).catch(() => {})
      })
    })
    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      flight?.cancel()
      window.removeEventListener('resize', resize)
      media.removeEventListener('change', onMotionChange)
      document.body.classList.remove('mission-active')
    }
  }, [playing, run, complete])

  const replay = () => {
    if (playing || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    setRun(value => value + 1)
    setPlaying(true)
  }
  return { playing, running, run, rocketRef, replay, skip: complete }
}
