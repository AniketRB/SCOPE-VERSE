import { useCallback, useLayoutEffect, useRef, useState } from 'react'

export const MISSION_DURATION = 21000
const SOURCE_DURATION = 15800

type Point = { x: number; y: number; angle: number; opacity?: number; scale?: number }
type Orbit = {
  section: HTMLElement
  start: number
  end: number
  orbitStart: number
  orbitEnd: number
  phase: number
  tilt: number
  centerX: number
  centerY: number
  radiusX: number
  radiusY: number
  localRadiusX: number
  localRadiusY: number
  back: HTMLElement
  front: HTMLElement
}

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value))
const radians = (degrees: number) => degrees * Math.PI / 180
const lerp = (from: number, to: number, amount: number) => from + (to - from) * amount
// The source offsets keep existing tracks together; target marks give each planet 2.5s.
const TIMELINE_MARKS = [
  [0,0],[1800,2350],[3100,4000],[4900,6500],[6700,9000],[8500,11500],[10300,14000],
  [12000,15200],[13100,16800],[13200,17000],[13400,17400],[13700,18000],[14000,18500],
  [14200,18800],[14500,19000],[15000,19700],[15300,20400],[SOURCE_DURATION,MISSION_DURATION],
] as const
const missionTime = (time: number) => {
  if (time <= 0) return 0
  if (time >= SOURCE_DURATION) return MISSION_DURATION
  const index = TIMELINE_MARKS.findIndex(([source]) => source >= time)
  const [sourceEnd, targetEnd] = TIMELINE_MARKS[index]
  const [sourceStart, targetStart] = TIMELINE_MARKS[index - 1]
  return targetStart + (targetEnd - targetStart) * (time - sourceStart) / (sourceEnd - sourceStart)
}
const percent = (time: number) => clamp(missionTime(time) / MISSION_DURATION, 0, 1)

function cssLengthToPixels(value: string, viewportWidth: number, viewportHeight: number, fallback: number) {
  const amount = Number.parseFloat(value)
  if (!Number.isFinite(amount)) return fallback
  if (value.trim().endsWith('vw')) return amount * viewportWidth / 100
  if (value.trim().endsWith('vh')) return amount * viewportHeight / 100
  if (value.trim().endsWith('%')) return amount * fallback / 100
  return amount
}

function smoothSegment(start: Point, end: Point, startTime: number, endTime: number, samples = 16, startOpacity = 1, endOpacity = 1) {
  const distance = Math.hypot(end.x - start.x, end.y - start.y)
  const reach = Math.min(distance * .34, Math.max(45, distance * .38))
  const startHeading = radians(start.angle)
  const endHeading = radians(end.angle)
  const c1 = { x:start.x + Math.cos(startHeading) * reach, y:start.y + Math.sin(startHeading) * reach }
  const c2 = { x:end.x - Math.cos(endHeading) * reach, y:end.y - Math.sin(endHeading) * reach }
  const points: Array<{ time:number; point:Point }> = []
  for (let index = 0; index <= samples; index++) {
    const t = index / samples
    const inverse = 1 - t
    const x = inverse ** 3 * start.x + 3 * inverse ** 2 * t * c1.x + 3 * inverse * t ** 2 * c2.x + t ** 3 * end.x
    const y = inverse ** 3 * start.y + 3 * inverse ** 2 * t * c1.y + 3 * inverse * t ** 2 * c2.y + t ** 3 * end.y
    const dx = 3 * inverse ** 2 * (c1.x - start.x) + 6 * inverse * t * (c2.x - c1.x) + 3 * t ** 2 * (end.x - c2.x)
    const dy = 3 * inverse ** 2 * (c1.y - start.y) + 6 * inverse * t * (c2.y - c1.y) + 3 * t ** 2 * (end.y - c2.y)
    const opacity = lerp(startOpacity, endOpacity, t)
    points.push({ time:lerp(startTime, endTime, t), point:{ x, y, angle:Math.atan2(dy, dx) * 180 / Math.PI, opacity, scale:lerp(start.scale ?? 1, end.scale ?? 1, t) } })
  }
  return points
}

// The page rocket, the two depth-layer sprites, the smoke, and scene changes
// all share this one elapsed-time schedule. No CSS animation timer drives flight.
export function useMissionFlight() {
  const [playing, setPlaying] = useState(() => {
    try { return !matchMedia('(prefers-reduced-motion: reduce)').matches && sessionStorage.getItem('scope-mission-seen-v4') !== '1' }
    catch { return false }
  })
  const [running, setRunning] = useState(false)
  const [run, setRun] = useState(0)
  const [smokeOrigin, setSmokeOrigin] = useState({ x:'82%', y:'56%' })
  const rocketRef = useRef<HTMLButtonElement>(null)

  const complete = useCallback(() => {
    setPlaying(false)
    setRunning(false)
    try { sessionStorage.setItem('scope-mission-seen-v4', '1') } catch { /* Storage is optional. */ }
  }, [])

  useLayoutEffect(() => {
    if (!playing) return
    let disposed = false
    let startedAt = 0
    let frame = 0
    let animations: Animation[] = []
    let finishAnimation: Animation | undefined
    const media = matchMedia('(prefers-reduced-motion: reduce)')
    const rocket = rocketRef.current
    const film = document.querySelector<HTMLElement>('.mission-film')
    const smoke = document.querySelector<HTMLElement>('.mission-click-smoke')
    if (!rocket || !film || !smoke) { complete(); return }

    document.body.classList.add('mission-active')
    window.scrollTo({ top:0, behavior:'instant' })
    const initialBox = rocket.getBoundingClientRect()
    let smokeX = `${((initialBox.left + initialBox.width * .2) / window.innerWidth) * 100}%`
    let smokeY = `${((initialBox.top + initialBox.height * .5) / window.innerHeight) * 100}%`
    setSmokeOrigin({ x:smokeX, y:smokeY })

    const onMotionChange = () => { if (media.matches) complete() }
    media.addEventListener('change', onMotionChange)

    const cancelSchedule = () => {
      animations.forEach(animation => animation.cancel())
      animations = []
      finishAnimation = undefined
    }

    const play = (element: Element | null, keyframes: Keyframe[], elapsed: number, duration = MISSION_DURATION, delay = 0) => {
      if (!element) return undefined
      const animation = element.animate(keyframes, { duration, delay, fill:'both', easing:'linear' })
      animations.push(animation)
      if (elapsed > 0) {
        animation.pause()
        animation.currentTime = elapsed
      }
      return animation
    }

    const launchSchedule = (elapsed = 0) => {
      cancelSchedule()
      const width = window.innerWidth
      const height = window.innerHeight
      const heroParent = rocket.offsetParent as HTMLElement | null
      const parentBox = heroParent?.getBoundingClientRect()
      const heroBox = rocket.getBoundingClientRect()
      const heroOrigin = parentBox
        ? { x:parentBox.left + heroParent!.clientLeft + rocket.offsetLeft + rocket.offsetWidth / 2, y:parentBox.top + heroParent!.clientTop + rocket.offsetTop + rocket.offsetHeight / 2 }
        : { x:heroBox.left + heroBox.width / 2, y:heroBox.top + heroBox.height / 2 }
      const rocketWidth = rocket.offsetWidth || heroBox.width || 150
      const rocketHeight = rocket.offsetHeight || heroBox.height || rocketWidth * .42
      const compact = width < 700
      const readViewportLength = (property: string, fallback: number) => cssLengthToPixels(getComputedStyle(film).getPropertyValue(property), width, height, fallback)
      const launchPoint = { x:readViewportLength('--launch-x', (compact ? .32 : .22) * width) + rocketWidth / 2, y:readViewportLength('--launch-y', (compact ? .67 : .73) * height) + rocketHeight / 2, angle:-2 }
      const originPercentX = Number.parseFloat(getComputedStyle(smoke).getPropertyValue('--smoke-origin-x')) || 82
      const originPercentY = Number.parseFloat(getComputedStyle(smoke).getPropertyValue('--smoke-origin-y')) || 56
      const origin = { x:originPercentX * width / 100, y:originPercentY * height / 100 }
      const sections = [...film.querySelectorAll<HTMLElement>('.mission-planet-stop')]
      const orbits: Orbit[] = sections.map((section, index) => {
        const rig = section.querySelector<HTMLElement>('.mission-orbit-back')!
        const back = section.querySelector<HTMLElement>('.mission-orbit-back .mission-orbit-ship')!
        const front = section.querySelector<HTMLElement>('.mission-orbit-front .mission-orbit-ship')!
        const bounds = rig.getBoundingClientRect()
        const rigWidth = rig.offsetWidth || bounds.width
        const rigHeight = rig.offsetHeight || bounds.height
        const shipWidth = back.offsetWidth || rocketWidth
        const shipHeight = back.offsetHeight || rocketHeight
        return {
          section,
          start:Number(section.dataset.start ?? 3100 + index * 1800),
          end:Number(section.dataset.end ?? 4900 + index * 1800),
          orbitStart:Number(section.dataset.start ?? 3100 + index * 1800) + 350,
          orbitEnd:Number(section.dataset.end ?? 4900 + index * 1800) - 350,
          phase:Number(section.dataset.orbitPhase ?? 0),
          tilt:Number(section.dataset.orbitTilt ?? 0),
          centerX:bounds.left + bounds.width / 2,
          centerY:bounds.top + bounds.height / 2,
          radiusX:Math.max(8, rigWidth / 2 - shipWidth / 2),
          radiusY:Math.max(8, rigHeight / 2 - shipHeight / 2),
          localRadiusX:Math.max(8, rigWidth / 2 - shipWidth / 2),
          localRadiusY:Math.max(8, rigHeight / 2 - shipHeight / 2),
          back,
          front,
        }
      })

      const orbitPoint = (orbit: Orbit, progress: number): Point & { localX:number; localY:number; localAngle:number } => {
        const theta = radians(orbit.phase + progress * 360)
        const tilt = radians(orbit.tilt)
        const localX = Math.cos(theta) * orbit.localRadiusX
        const localY = Math.sin(theta) * orbit.localRadiusY
        const xOffset = localX * Math.cos(tilt) - localY * Math.sin(tilt)
        const yOffset = localX * Math.sin(tilt) + localY * Math.cos(tilt)
        const localDx = -Math.sin(theta) * orbit.localRadiusX
        const localDy = Math.cos(theta) * orbit.localRadiusY
        const dx = localDx * Math.cos(tilt) - localDy * Math.sin(tilt)
        const dy = localDx * Math.sin(tilt) + localDy * Math.cos(tilt)
        const angle = Math.atan2(dy, dx) * 180 / Math.PI
        return { x:orbit.centerX + xOffset, y:orbit.centerY + yOffset, angle, localX, localY, localAngle:Math.atan2(localDy, localDx) * 180 / Math.PI }
      }

      const tracks: Animation[] = []
      const pushTrack = (element: Element | null, frames: Keyframe[], duration = MISSION_DURATION, delay = 0) => {
        const animation = play(element, frames, elapsed, duration, delay)
        if (animation) tracks.push(animation)
        return animation
      }
      const at = (time: number, props: Keyframe) => ({ offset:percent(time), ...props })
      const atWindow = (time: number, start: number, end: number, props: Keyframe) => ({ offset:clamp((missionTime(time) - missionTime(start)) / (missionTime(end) - missionTime(start)), 0, 1), ...props })
      const sceneFrames: Keyframe[] = [
        at(0, { opacity:0 }), at(1800, { opacity:0 }), at(2150, { opacity:1 }),
        at(15300, { opacity:1 }), at(SOURCE_DURATION, { opacity:0 }),
      ]
      finishAnimation = pushTrack(film, sceneFrames)
      finishAnimation?.finished.then(() => { if (!disposed) complete() }).catch(() => {})

      const station = film.querySelector('.mission-launch-station')
      const shake: Keyframe[] = [
        at(0, { opacity:1, transform:'translate3d(0,0,0) rotate(0)' }),
        at(1800, { transform:'translate3d(0,0,0) rotate(0)' }),
        at(1910, { transform:'translate3d(-1px,1px,0) rotate(-.25deg)' }),
        at(2020, { transform:'translate3d(1px,-1px,0) rotate(.3deg)' }),
        at(2140, { transform:'translate3d(-1px,1px,0) rotate(-.35deg)' }),
        at(2270, { transform:'translate3d(1px,0,0) rotate(.35deg)' }),
        at(2400, { transform:'translate3d(-1px,-1px,0) rotate(-.25deg)' }),
        at(2550, { transform:'translate3d(1px,1px,0) rotate(.2deg)' }),
        at(2730, { transform:'translate3d(0,0,0) rotate(0)' }),
        at(2940, { opacity:.35, transform:'translate3d(-2vw,2vh,0) scale(.98)' }),
        at(3100, { opacity:0, transform:'translate3d(-8vw,12vh,0) scale(.96)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'translate3d(-8vw,12vh,0) scale(.96)' }),
      ]
      pushTrack(station, shake)

      pushTrack(film.querySelector('.mission-countdown'), [
        at(0, { opacity:0, transform:'translateY(8px)' }), at(900, { opacity:0, transform:'translateY(8px)' }),
        at(1250, { opacity:1, transform:'translateY(0)' }), at(2050, { opacity:1, transform:'translateY(0)' }),
        at(2450, { opacity:0, transform:'translateY(-15px)' }), at(SOURCE_DURATION, { opacity:0, transform:'translateY(-15px)' }),
      ])
      pushTrack(film.querySelector('.mission-launch-plume'), [
        at(0, { opacity:0, transform:'scaleX(.08) scaleY(.45)' }),
        at(1820, { opacity:0, transform:'scaleX(.08) scaleY(.45)' }),
        at(1990, { opacity:.18, transform:'scaleX(.28) scaleY(.55)' }),
        at(2160, { opacity:.42, transform:'scaleX(.58) scaleY(.72)' }),
        at(2290, { opacity:.78, transform:'scaleX(.88) scaleY(.9)' }),
        at(2460, { opacity:1, transform:'scaleX(1.12) scaleY(1.08)' }),
        at(2640, { opacity:.76, transform:'scaleX(.86) scaleY(.9)' }),
        at(2870, { opacity:.42, transform:'scaleX(.56) scaleY(.72)' }),
        at(3100, { opacity:0, transform:'scaleX(.16) scaleY(.45)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'scaleX(.2)' }),
      ])
      pushTrack(film.querySelector('.mission-launch-smoke'), [
        at(0, { opacity:0, transform:'translate3d(0,10px,0) scale(.55)' }),
        at(1820, { opacity:0, transform:'translate3d(0,10px,0) scale(.55)' }),
        at(2020, { opacity:.18, transform:'translate3d(0,4px,0) scale(.72)' }),
        at(2220, { opacity:.48, transform:'translate3d(-4px,0,0) scale(.9)' }),
        at(2440, { opacity:.62, transform:'translate3d(-1vw,-4px,0) scale(1)' }),
        at(2680, { opacity:.34, transform:'translate3d(-2vw,-8px,0) scale(1.08)' }),
        at(2970, { opacity:0, transform:'translate3d(-3vw,-12px,0) scale(1.16)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'translate3d(-3vw,-12px,0) scale(1.16)' }),
      ])
      pushTrack(film.querySelector('.mission-stars'), [
        at(0, { opacity:.72, transform:'scale(1)' }), at(1800, { opacity:.9, transform:'scale(1.015)' }),
        at(10300, { opacity:1, transform:'scale(1.04)' }), at(15300, { opacity:.85, transform:'scale(1.1)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'scale(1.16)' }),
      ])

      const route: Array<{ time:number; point:Point }> = [
        { time:0, point:{ ...heroOrigin, angle:0, opacity:1 } },
        { time:450, point:{ ...heroOrigin, angle:-1, opacity:1 } },
        { time:1600, point:{ ...heroOrigin, angle:0, opacity:.35 } },
        { time:1800, point:{ ...heroOrigin, angle:0, opacity:0 } },
        { time:2150, point:{ x:launchPoint.x, y:launchPoint.y, angle:0, opacity:0 } },
        { time:2220, point:{ x:launchPoint.x, y:launchPoint.y, angle:0, opacity:1, scale:.98 } },
        { time:2280, point:{ x:launchPoint.x, y:launchPoint.y + 5, angle:0, opacity:1, scale:.98 } },
        { time:2350, point:{ x:launchPoint.x + 1, y:launchPoint.y - 1, angle:-2, opacity:1, scale:1 } },
        { time:2430, point:{ x:launchPoint.x + 5, y:launchPoint.y - 13, angle:-7, opacity:1, scale:1 } },
        { time:2530, point:{ x:launchPoint.x + 17, y:launchPoint.y - 39, angle:-17, opacity:1, scale:1.015 } },
      ]
      let currentPoint: Point = { x:launchPoint.x + 17, y:launchPoint.y - 39, angle:-17, opacity:1, scale:1.015 }
      let currentTime = 2530
      const firstOrbitPoint = orbitPoint(orbits[0], 0)
      route.push(...smoothSegment(currentPoint, firstOrbitPoint, currentTime, orbits[0].orbitStart, 20))
      for (let index = 0; index < orbits.length; index++) {
        const orbit = orbits[index]
        const sectionStyle = getComputedStyle(orbit.section)
        const enterX = sectionStyle.getPropertyValue('--planet-enter-x').trim() || '0'
        const enterY = sectionStyle.getPropertyValue('--planet-enter-y').trim() || '0'
        const exitX = sectionStyle.getPropertyValue('--planet-exit-x').trim() || '0'
        const exitY = sectionStyle.getPropertyValue('--planet-exit-y').trim() || '0'
        const sectionEnter = `translate3d(${enterX},${enterY},0)`
        const sectionExit = `translate3d(${exitX},${exitY},0)`
        const slideIn = orbit.start + 340
        const slideOut = orbit.end - 340
        pushTrack(orbit.section, [
          at(0, { opacity:0, transform:sectionEnter }),
          at(orbit.start, { opacity:0, transform:sectionEnter, easing:'cubic-bezier(.22,.7,.15,1)' }),
          at(slideIn, { opacity:1, transform:'translate3d(0,0,0)' }),
          at(slideOut, { opacity:1, transform:'translate3d(0,0,0)', easing:'cubic-bezier(.65,0,.8,.4)' }),
          at(orbit.end, { opacity:0, transform:sectionExit }),
          at(SOURCE_DURATION, { opacity:0, transform:sectionExit }),
        ])
        const artwork = orbit.section.querySelector<HTMLElement>('.mission-world-art')
        pushTrack(artwork, [
          at(0, { transform:'rotate(-7deg) scale(.84)' }),
          at(orbit.start, { transform:'rotate(-7deg) scale(.84)', easing:'cubic-bezier(.2,.72,.22,1)' }),
          at(orbit.start + 450, { transform:'rotate(2deg) scale(1.05)' }),
          at(orbit.start + 700, { transform:'rotate(0deg) scale(1)' }),
          at(orbit.end - 340, { transform:'rotate(0deg) scale(1)' }),
          at(orbit.end, { transform:'rotate(-2deg) scale(.96)' }),
          at(SOURCE_DURATION, { transform:'rotate(-2deg) scale(.96)' }),
        ])

        const discovery = orbit.section.querySelector<HTMLElement>('.mission-discovery')
        if (discovery) {
          const panel = orbit.section.querySelector<HTMLElement>('.mission-planet-copy')
          const revealStart = orbit.start + 400
          const revealEnd = orbit.start + 560
          const departureStart = orbit.end - 250
          pushTrack(discovery, [
            at(0, { opacity:0, transform:'translate(-50%,-50%) scale(.82)' }),
            at(orbit.orbitStart + 70, { opacity:0, transform:'translate(-50%,-50%) scale(.82)' }),
            at(orbit.orbitStart + 280, { opacity:1, transform:'translate(-50%,-50%) scale(1)' }),
            at(departureStart, { opacity:1, transform:'translate(-50%,-50%) scale(1)' }),
            at(orbit.end, { opacity:0, transform:'translate(-50%,-50%) scale(1.04)' }),
            at(SOURCE_DURATION, { opacity:0, transform:'translate(-50%,-50%) scale(1.04)' }),
          ])
          pushTrack(panel, [
            at(0, { opacity:0, transform:'translate3d(18px,8px,0) rotate(-1deg) scale(.97)' }),
            at(revealStart, { opacity:0, transform:'translate3d(18px,8px,0) rotate(-1deg) scale(.97)' }),
            at(revealEnd, { opacity:1, transform:'translate3d(0,0,0) rotate(-1deg) scale(1)' }),
            at(departureStart, { opacity:1, transform:'translate3d(0,0,0) rotate(-1deg) scale(1)' }),
            at(orbit.end, { opacity:0, transform:'translate3d(-12px,0,0) rotate(-1deg) scale(.98)' }),
            at(SOURCE_DURATION, { opacity:0, transform:'translate3d(-12px,0,0) rotate(-1deg) scale(.98)' }),
          ])

          const lines = [...discovery.querySelectorAll<SVGElement>('.discovery-line')]
          lines.forEach((line, lineIndex) => {
            const drawStart = orbit.orbitStart + 100 + lineIndex * 90
            pushTrack(line, [
              at(0, { opacity:0, strokeDashoffset:100 }),
              at(drawStart, { opacity:0, strokeDashoffset:100 }),
              at(drawStart + 90, { opacity:1, strokeDashoffset:100 }),
              at(drawStart + 330, { opacity:1, strokeDashoffset:0 }),
              at(orbit.end, { opacity:1, strokeDashoffset:0 }),
              at(SOURCE_DURATION, { opacity:0, strokeDashoffset:0 }),
            ])
          })

          const nodes = [...discovery.querySelectorAll<SVGElement>('.discovery-node')]
          nodes.forEach((node, nodeIndex) => {
            const appear = orbit.orbitStart + 300 + nodeIndex * 65
            pushTrack(node, [
              at(0, { opacity:0, transform:'scale(.1)' }),
              at(appear, { opacity:0, transform:'scale(.1)' }),
              at(appear + 90, { opacity:1, transform:'scale(1.35)' }),
              at(appear + 175, { opacity:1, transform:'scale(1)' }),
              at(orbit.end, { opacity:1, transform:'scale(1)' }),
              at(SOURCE_DURATION, { opacity:0, transform:'scale(1)' }),
            ])
          })

          const pieces = [...discovery.querySelectorAll<SVGElement>('.discovery-piece')]
          pieces.forEach((piece, pieceIndex) => {
            const appear = orbit.orbitStart + 240 + pieceIndex * 70
            pushTrack(piece, [
              at(0, { opacity:0, transform:'scale(.1) rotate(-35deg)' }),
              at(appear, { opacity:0, transform:'scale(.1) rotate(-35deg)' }),
              at(appear + 130, { opacity:1, transform:'scale(1.15) rotate(5deg)' }),
              at(appear + 240, { opacity:1, transform:'scale(1) rotate(0deg)' }),
              at(orbit.end, { opacity:1, transform:'scale(1) rotate(0deg)' }),
              at(SOURCE_DURATION, { opacity:0, transform:'scale(1) rotate(0deg)' }),
            ])
          })

          const patterns = [...discovery.querySelectorAll<SVGElement>('.discovery-pattern')]
          patterns.forEach(pattern => pushTrack(pattern, [
            at(0, { opacity:0, transform:'scale(.5) rotate(-15deg)' }),
            at(orbit.orbitStart + 460, { opacity:0, transform:'scale(.5) rotate(-15deg)' }),
            at(orbit.orbitStart + 700, { opacity:1, transform:'scale(1.08) rotate(4deg)' }),
            at(orbit.orbitStart + 820, { opacity:1, transform:'scale(1) rotate(0deg)' }),
            at(orbit.end, { opacity:1, transform:'scale(1) rotate(0deg)' }),
            at(SOURCE_DURATION, { opacity:0, transform:'scale(1) rotate(0deg)' }),
          ]))

          const symbols = [...discovery.querySelectorAll<SVGElement>('.discovery-symbols text')]
          symbols.forEach((symbol, symbolIndex) => {
            const appear = orbit.orbitStart + 380 + symbolIndex * 75
            pushTrack(symbol, [
              at(0, { opacity:0, transform:'translateY(7px) scale(.7)' }),
              at(appear, { opacity:0, transform:'translateY(7px) scale(.7)' }),
              at(appear + 140, { opacity:1, transform:'translateY(0) scale(1)' }),
              at(orbit.end, { opacity:1, transform:'translateY(0) scale(1)' }),
              at(SOURCE_DURATION, { opacity:0, transform:'translateY(-4px) scale(.9)' }),
            ])
          })

          const marker = discovery.querySelector<SVGElement>('.discovery-marker')
          pushTrack(marker, [
            at(0, { opacity:0, transform:'scale(.1) rotate(-35deg)' }),
            at(orbit.orbitStart + 620, { opacity:0, transform:'scale(.1) rotate(-35deg)' }),
            at(orbit.orbitStart + 820, { opacity:1, transform:'scale(.84) rotate(12deg)' }),
            at(orbit.orbitStart + 960, { opacity:1, transform:'scale(.68) rotate(0deg)' }),
            at(orbit.end, { opacity:1, transform:'scale(.68) rotate(0deg)' }),
            at(SOURCE_DURATION, { opacity:0, transform:'scale(.6) rotate(10deg)' }),
          ])
        }
        const orbitFramesBack: Keyframe[] = []
        const orbitFramesFront: Keyframe[] = []
        const count = 48
        for (let step = 0; step <= count; step++) {
          const progress = step / count
          const time = lerp(orbit.orbitStart, orbit.orbitEnd, progress)
          const position = orbitPoint(orbit, progress)
          const tilt = radians(orbit.tilt)
          const screenY = position.localX * Math.sin(tilt) + position.localY * Math.cos(tilt)
          const frontWeight = clamp(.5 + screenY / Math.max(24, orbit.radiusY * .16), 0, 1)
          const edgeFade = Math.min(1, (time - orbit.orbitStart) / 48, (orbit.orbitEnd - time) / 48)
          const transform = `translate3d(${position.localX}px,${position.localY}px,0) translate(-50%,-50%) rotate(${position.localAngle}deg) scale(${.86 + frontWeight * .14})`
          orbitFramesBack.push({ offset:percent(time), opacity:(1 - frontWeight) * edgeFade, transform })
          orbitFramesFront.push({ offset:percent(time), opacity:frontWeight * edgeFade, transform })
          route.push({ time, point:{ x:position.x, y:position.y, angle:position.angle, opacity:0 } })
        }
        pushTrack(orbit.back, orbitFramesBack)
        pushTrack(orbit.front, orbitFramesFront)
        currentPoint = orbitPoint(orbit, 1)
        currentTime = orbit.orbitEnd
        if (index + 1 < orbits.length) {
          const next = orbits[index + 1]
          const nextPoint = orbitPoint(next, 0)
          const transferEnd = next.orbitStart
          const transfer = smoothSegment(currentPoint, nextPoint, currentTime, transferEnd, 16, 0, 1)
          route.push(...transfer)
          currentPoint = nextPoint
          currentTime = transferEnd
        }
      }

      const lastOrbit = orbits[orbits.length - 1]
      const lightPath: Array<{ time:number; x:number; y:number; angle?:number; scale?:number; opacity?:number }> = [
        { time:10300, x:.7 * width, y:.3 * height }, { time:10700, x:.82 * width, y:.24 * height },
        { time:11100, x:.74 * width, y:.37 * height }, { time:11500, x:.68 * width, y:.39 * height },
        { time:12000, x:.62 * width, y:.43 * height }, { time:12600, x:.53 * width, y:.49 * height },
        { time:13200, x:.5 * width, y:.5 * height, scale:.88 }, { time:13800, x:.58 * width, y:.44 * height },
        { time:14500, x:.77 * width, y:.32 * height, scale:.78, opacity:.8 },
        { time:15000, x:1.02 * width, y:.2 * height, scale:.55, opacity:0 },
        { time:15300, x:1.2 * width, y:.1 * height, scale:.4, opacity:0 },
        { time:15500, x:heroOrigin.x, y:heroOrigin.y, opacity:0 },
        { time:SOURCE_DURATION, x:heroOrigin.x, y:heroOrigin.y, angle:0, opacity:1 },
      ]
      currentPoint = orbitPoint(lastOrbit, 1)
      currentTime = lastOrbit.orbitEnd
      for (const waypoint of lightPath) {
        if (waypoint.time <= currentTime) continue
        const target: Point = { x:waypoint.x, y:waypoint.y, angle:waypoint.angle ?? Math.atan2(waypoint.y - currentPoint.y, waypoint.x - currentPoint.x) * 180 / Math.PI, scale:waypoint.scale ?? 1, opacity:waypoint.opacity ?? 1 }
        const segment = smoothSegment(currentPoint, target, currentTime, waypoint.time, Math.max(5, Math.ceil((waypoint.time - currentTime) / 70)), currentPoint.opacity ?? 1, target.opacity ?? 1)
        route.push(...segment)
        currentPoint = { ...target, angle:segment.at(-1)?.point.angle ?? target.angle }
        currentTime = waypoint.time
      }

      route.sort((a, b) => a.time - b.time)
      const deduplicatedRoute: typeof route = []
      route.forEach(entry => {
        const previous = deduplicatedRoute.at(-1)
        if (previous && Math.abs(previous.time - entry.time) < .5) deduplicatedRoute[deduplicatedRoute.length - 1] = entry
        else deduplicatedRoute.push(entry)
      })
      let previousHeading = 0
      const rocketFrames: Keyframe[] = deduplicatedRoute.map(entry => {
        const point = entry.point
        let heading = point.angle ?? previousHeading
        while (heading - previousHeading > 180) heading -= 360
        while (heading - previousHeading < -180) heading += 360
        previousHeading = heading
        return {
          offset:percent(entry.time),
          transform:`translate3d(${point.x - heroOrigin.x}px,${point.y - heroOrigin.y}px,0) rotate(${heading}deg) scale(${point.scale ?? 1})`,
          opacity:point.opacity ?? 1,
        }
      })
      pushTrack(rocket, rocketFrames)

      const trail = rocket.querySelector('.mission-rocket-trail')
      pushTrack(trail, [
        at(0, { opacity:0, transform:'scaleX(.1) scaleY(.5)' }), at(2150, { opacity:0, transform:'scaleX(.12) scaleY(.55)' }),
        at(2220, { opacity:.12, transform:'scaleX(.38) scaleY(.7)' }),
        at(2300, { opacity:.32, transform:'scaleX(.58) scaleY(.78)' }),
        at(2420, { opacity:.66, transform:'scaleX(.82) scaleY(.92)' }),
        at(2530, { opacity:.92, transform:'scaleX(1.08) scaleY(1.08)' }),
        at(2700, { opacity:1, transform:'scaleX(1.18) scaleY(1.12)' }),
        at(2900, { opacity:.84, transform:'scaleX(1) scaleY(1)' }),
        at(3100, { opacity:.72, transform:'scaleX(.9) scaleY(.92)' }), at(10300, { opacity:.72, transform:'scaleX(.9) scaleY(.94)' }),
        at(12000, { opacity:.5, transform:'scaleX(.76) scaleY(.84)' }), at(12500, { opacity:.92, transform:'scaleX(1.05) scaleY(1.06)' }),
        at(14800, { opacity:.8, transform:'scaleX(.92) scaleY(.98)' }), at(15100, { opacity:0, transform:'scaleX(.12) scaleY(.4)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'scaleX(.12) scaleY(.4)' }),
      ])

      rocket.querySelectorAll<HTMLElement>('.mission-rocket-trail i').forEach((flame, index) => {
        const phase = [90, 45, 0][index] ?? 0
        const strength = [1.04, .9, .72][index] ?? 1
        pushTrack(flame, [
          at(0, { opacity:0, transform:'scaleX(.1)' }),
          at(2160, { opacity:0, transform:'scaleX(.1)' }),
          at(2220 + phase, { opacity:.38, transform:`scaleX(${.46 * strength})` }),
          at(2330 + phase, { opacity:.76, transform:`scaleX(${.82 * strength})` }),
          at(2480 + phase, { opacity:.94, transform:`scaleX(${1.16 * strength})` }),
          at(2660 + phase, { opacity:.82, transform:`scaleX(${.94 * strength})` }),
          at(2880 + phase, { opacity:.58, transform:`scaleX(${.72 * strength})` }),
          at(3100, { opacity:.45, transform:`scaleX(${.66 * strength})` }),
          at(SOURCE_DURATION, { opacity:.45, transform:`scaleX(${.66 * strength})` }),
        ])
      })

      const sparkGroup = rocket.querySelector('.mission-rocket-sparks')
      const sparkGroupFrames: Keyframe[] = [at(0, { opacity:0 }), at(2150, { opacity:0 }), at(2250, { opacity:1 }), at(14900, { opacity:.6 }), at(15100, { opacity:0 }), at(SOURCE_DURATION, { opacity:0 })]
      pushTrack(sparkGroup, sparkGroupFrames)
      rocket.querySelectorAll<HTMLElement>('.mission-rocket-sparks i').forEach((spark, index) => {
        const frames: Keyframe[] = [at(0, { opacity:0, transform:'translate3d(0,0,0) scale(.4)' })]
        const ignitionTimes = [2280, 2500, 2820, 3180, 4750, 5000, 6750, 7000, 8550, 8800, 10350, 10800, 11400, 12200, 13200, 14100]
        ignitionTimes.forEach((time, pulse) => {
          const pulseTime = time + index * 65 + (pulse % 2) * 40
          const dx = -12 - index * 4
          const dy = (index - 1) * 8
          frames.push(at(pulseTime, { opacity:0, transform:'translate3d(0,0,0) scale(.3)' }))
          frames.push(at(pulseTime + 40, { opacity:.9, transform:`translate3d(${dx}px,${dy}px,0) scale(1)` }))
          frames.push(at(pulseTime + 130, { opacity:0, transform:`translate3d(${dx * 1.5}px,${dy * 1.5}px,0) scale(.55)` }))
        })
        frames.push(at(SOURCE_DURATION, { opacity:0, transform:'translate3d(-24px,0,0) scale(.4)' }))
        pushTrack(spark, frames)
      })

      const countLabels = film.querySelectorAll<HTMLElement>('.mission-counter label span')
      countLabels.forEach((label, index) => {
        const starts = [0, 3100, 4900, 6700, 8500, 10300]
        const ends = [2300, 4850, 6650, 8450, 10250, 12400]
        const start = starts[index] ?? 0
        const end = ends[index] ?? SOURCE_DURATION
        pushTrack(label, [at(0, { opacity:0 }), at(start, { opacity:0 }), at(start + 100, { opacity:1 }), at(Math.max(start + 110, end - 100), { opacity:1 }), at(end, { opacity:0 }), at(SOURCE_DURATION, { opacity:0 })])
      })
      const progressBar = film.querySelector<HTMLElement>('.mission-counter i b')
      pushTrack(progressBar, [at(0, { transform:'scaleX(0)' }), at(15000, { transform:'scaleX(1)' }), at(SOURCE_DURATION, { transform:'scaleX(1)' })])

      const farLight = film.querySelector('.mission-far-light')
      pushTrack(farLight, [
        atWindow(10300,10300,12200, { opacity:0, transform:'translate3d(34vw,10vh,0) rotate(28deg)' }),
        atWindow(10800,10300,12200, { opacity:.42, transform:'translate3d(12vw,2vh,0) rotate(28deg)' }),
        atWindow(11400,10300,12200, { opacity:.9, transform:'translate3d(-4vw,-2vh,0) rotate(28deg)' }),
        atWindow(11800,10300,12200, { opacity:.62, transform:'translate3d(-13vw,2vh,0) rotate(28deg)' }),
        atWindow(12200,10300,12200, { opacity:0, transform:'translate3d(-18vw,2vh,0) rotate(28deg)' }),
      ],missionTime(12200) - missionTime(10300),missionTime(10300))
      film.querySelectorAll<HTMLElement>('.mission-far-light i').forEach((ray, index) => {
        const left = [-14, -6, -20][index] ?? -14
        const right = [8, -13, 12][index] ?? 8
        const frames = [atWindow(10300,10300,12200, { opacity:0, transform:'translate3d(0,0,0) scaleX(.6)' }), atWindow(10750,10300,12200, { opacity:.7, transform:`translate3d(${left}vw,-1vh,0) rotate(-28deg) scaleX(1)` }), atWindow(11200,10300,12200, { opacity:1, transform:`translate3d(${right}vw,1vh,0) rotate(-28deg) scaleX(1.15)` }), atWindow(11800,10300,12200, { opacity:.6, transform:`translate3d(${left}vw,0,0) rotate(-28deg) scaleX(.8)` }), atWindow(12200,10300,12200, { opacity:0, transform:`translate3d(${left}vw,0,0) rotate(-28deg) scaleX(.8)` })]
        pushTrack(ray, frames,missionTime(12200) - missionTime(10300),missionTime(10300))
      })
      pushTrack(film.querySelector('.mission-final-whisper'), [
        at(0, { opacity:0, transform:'translateY(18px)' }), at(10300, { opacity:0, transform:'translateY(18px)' }),
        at(10800, { opacity:1, transform:'translateY(0)' }), at(11800, { opacity:1, transform:'translateY(0)' }),
        at(12200, { opacity:0, transform:'translateY(-8px)' }), at(SOURCE_DURATION, { opacity:0 }),
      ])
      const convergence = document.querySelector<HTMLElement>('.mission-convergence')
      pushTrack(convergence, [
        at(0, { opacity:0 }), at(11900, { opacity:0 }), at(12000, { opacity:1 }),
        at(13200, { opacity:1 }), at(14100, { opacity:1 }), at(14500, { opacity:0 }), at(SOURCE_DURATION, { opacity:0 }),
      ])
      const convergencePoints = [[15,25],[85,25],[15,75],[85,75]]
      const convergenceColors = ['#5276ff','#27c58f','#ff4f9b','#72dfff']
      const convergenceMotifs = [...document.querySelectorAll<HTMLElement>('.mission-convergence-motif')]
      convergenceMotifs.forEach((motif, index) => {
        const [x, y] = convergencePoints[index]
        const dx = (50 - x) * width / 100
        const dy = (50 - y) * height / 100
        const offset = index * 35
        const centered = `translate(-50%,-50%) translate3d(${dx}px,${dy}px,0) scale(.28)`
        pushTrack(motif, [
          at(0, { opacity:0, transform:'translate(-50%,-50%) translate3d(0,0,0) scale(1)', backgroundColor:convergenceColors[index] }),
          at(12000 + offset, { opacity:0, transform:'translate(-50%,-50%) translate3d(0,0,0) scale(1)', backgroundColor:convergenceColors[index] }),
          at(12100 + offset, { opacity:1, transform:'translate(-50%,-50%) translate3d(0,0,0) scale(1)', backgroundColor:convergenceColors[index], easing:'cubic-bezier(.42,0,.58,1)' }),
          at(13100, { opacity:.86, transform:centered, backgroundColor:'#ffe500' }),
          at(13300, { opacity:0, transform:`translate(-50%,-50%) translate3d(${dx}px,${dy}px,0) scale(.08)`, backgroundColor:'#ffe500' }),
          at(SOURCE_DURATION, { opacity:0, transform:`translate(-50%,-50%) translate3d(${dx}px,${dy}px,0) scale(.08)` }),
        ])
      })
      document.querySelectorAll<SVGElement>('.convergence-trace').forEach((trace, index) => {
        pushTrack(trace, [
          at(0, { opacity:0, strokeDashoffset:100 }), at(12000 + index * 35, { opacity:0, strokeDashoffset:100 }),
          at(12100 + index * 35, { opacity:.8, strokeDashoffset:100 }), at(13000, { opacity:.5, strokeDashoffset:0 }),
          at(13300, { opacity:0, strokeDashoffset:0 }), at(SOURCE_DURATION, { opacity:0, strokeDashoffset:0 }),
        ])
      })
      pushTrack(document.querySelector<SVGElement>('.mission-convergence-emblem'), [
        at(0, { opacity:0, transform:'translate(-50%,-50%) scale(.1)' }), at(13000, { opacity:0, transform:'translate(-50%,-50%) scale(.1)' }),
        at(13200, { opacity:1, transform:'translate(-50%,-50%) scale(.28)', easing:'cubic-bezier(.16,1,.3,1)' }),
        at(13600, { opacity:1, transform:'translate(-50%,-50%) scale(1.04)' }), at(14000, { opacity:1, transform:'translate(-50%,-50%) scale(.98)' }),
        at(14200, { opacity:1, transform:'translate(-50%,-50%) scale(1.04)' }), at(14500, { opacity:0, transform:'translate(-50%,-50%) scale(1.08)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'translate(-50%,-50%) scale(1.08)' }),
      ])
      pushTrack(document.querySelector<SVGElement>('.convergence-rays'), [
        at(0, { opacity:0, transform:'scale(.3)' }), at(13200, { opacity:0, transform:'scale(.3)' }),
        at(13600, { opacity:1, transform:'scale(1.1)' }), at(14000, { opacity:.7, transform:'scale(.94)' }),
        at(14200, { opacity:.8, transform:'scale(1)' }), at(14500, { opacity:0, transform:'scale(1.08)' }), at(SOURCE_DURATION, { opacity:0 }),
      ])
      pushTrack(document.querySelector<SVGElement>('.convergence-spark'), [
        at(0, { opacity:0, transform:'scale(.1)' }), at(13000, { opacity:0, transform:'scale(.1)' }),
        at(13200, { opacity:1, transform:'scale(1.2)' }), at(13400, { opacity:0, transform:'scale(2)' }), at(SOURCE_DURATION, { opacity:0 }),
      ])
      pushTrack(document.querySelector<SVGElement>('.convergence-star'), [
        at(0, { opacity:0, transform:'scale(.05)' }), at(13100, { opacity:0, transform:'scale(.05)' }),
        at(13400, { opacity:1, transform:'scale(.35)' }), at(13700, { opacity:1, transform:'scale(1.04)' }),
        at(14000, { opacity:1, transform:'scale(.97)' }), at(14200, { opacity:1, transform:'scale(1.04)' }),
        at(14500, { opacity:0, transform:'scale(1.08)' }), at(SOURCE_DURATION, { opacity:0, transform:'scale(1.08)' }),
      ])
      const transitionWipe = document.querySelector<HTMLElement>('.mission-transition-wipe')
      pushTrack(transitionWipe, [
        at(0, { opacity:0, clipPath:'circle(0% at 50% 50%)' }), at(14200, { opacity:0, clipPath:'circle(0% at 50% 50%)' }),
        at(14500, { opacity:1, clipPath:'circle(18% at 50% 50%)', easing:'cubic-bezier(.2,.72,.22,1)' }),
        at(15000, { opacity:1, clipPath:'circle(160% at 50% 50%)' }), at(15300, { opacity:1, clipPath:'circle(160% at 50% 50%)' }),
        at(SOURCE_DURATION, { opacity:0, clipPath:'circle(160% at 50% 50%)' }),
      ])
      pushTrack(document.querySelector<HTMLElement>('.mission-final-card'), [
        at(0, { opacity:0, transform:'translateY(8px) scale(.98)' }), at(14700, { opacity:0, transform:'translateY(8px) scale(.98)' }),
        at(15100, { opacity:1, transform:'translateY(0) scale(1)' }), at(15300, { opacity:1, transform:'translateY(0) scale(1)' }),
        at(SOURCE_DURATION, { opacity:0, transform:'translateY(-4px) scale(1.01)' }),
      ])
      pushTrack(document.querySelector('.mission-film-skip'), [at(0, { opacity:1, visibility:'visible' }), at(15000, { opacity:1 }), at(15300, { opacity:0, visibility:'hidden' }), at(SOURCE_DURATION, { opacity:0, visibility:'hidden' })])

      const puffNodes = [...smoke.querySelectorAll<HTMLElement>('.mission-smoke-puff')]
      puffNodes.forEach(puff => {
        const targetX = Number.parseFloat(puff.style.getPropertyValue('--puff-x')) / 100 * width
        const targetY = Number.parseFloat(puff.style.getPropertyValue('--puff-y')) / 100 * height
        const size = Number.parseFloat(puff.style.getPropertyValue('--puff-size')) || 1
        const stagger = clamp(Number.parseFloat(puff.style.getPropertyValue('--puff-delay')) || 0, 0, 280)
        const dx = targetX - origin.x
        const dy = targetY - origin.y
        const transformAt = (x:number, y:number, scale:number, rotate = '0deg') => `translate3d(${x}px,${y}px,0) translate(-50%,-50%) scale(${scale * size}) rotate(${rotate})`
        const puffFrames: Keyframe[] = [
          at(0, { opacity:0, transform:transformAt(0,0,.04,'-5deg') }),
          at(120 + stagger, { opacity:0, transform:transformAt(0,0,.04,'-5deg') }),
          at(360 + stagger, { opacity:.78, transform:transformAt(dx * .08,dy * .08,.34,'2deg') }),
          at(1500 + stagger, { opacity:1, transform:transformAt(dx,dy,1.22) }),
          at(1800, { opacity:1, transform:transformAt(dx,dy,1.28) }),
          at(2200, { opacity:1, transform:transformAt(dx,dy,1.28) }),
          at(2700, { opacity:.62, transform:transformAt(dx * 1.04,dy * 1.04,1.34,'3deg') }),
          at(3100, { opacity:0, transform:transformAt(dx * 1.12,dy * 1.12,1.38,'5deg') }),
          at(SOURCE_DURATION, { opacity:0, transform:transformAt(dx * 1.12,dy * 1.12,1.38,'5deg') }),
        ]
        pushTrack(puff, puffFrames)
      })
      const ignition = smoke.querySelector('.mission-smoke-ignition')
      pushTrack(ignition, [
        at(0, { opacity:0, transform:'translate(-50%,-50%) scale(.2)' }), at(180, { opacity:1, transform:'translate(-50%,-50%) scale(1.2)' }),
        at(700, { opacity:.8, transform:'translate(-50%,-50%) scale(2.4)' }), at(1200, { opacity:0, transform:'translate(-50%,-50%) scale(3.2)' }),
        at(SOURCE_DURATION, { opacity:0 }),
      ])

      const skipButton = document.querySelector<HTMLElement>('.mission-film-skip')
      if (skipButton) skipButton.style.pointerEvents = 'auto'

      const now = Number(document.timeline.currentTime ?? performance.now())
      animations = tracks
      if (elapsed > 0) {
        for (const animation of animations) {
          animation.pause()
          animation.currentTime = elapsed
          animation.startTime = now - elapsed
        }
      } else {
        for (const animation of animations) animation.startTime = now
      }
      if (!startedAt || elapsed === 0) startedAt = now
      setRunning(true)
    }

    const resize = () => {
      if (!startedAt || disposed) return
      const now = Number(document.timeline.currentTime ?? performance.now())
      const elapsed = clamp(now - startedAt, 0, MISSION_DURATION)
      if (elapsed >= MISSION_DURATION) { complete(); return }
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => { try { launchSchedule(elapsed) } catch { complete() } })
    }
    window.addEventListener('resize', resize)

    const preload = async () => {
      await document.fonts.ready
      const images = [...document.querySelectorAll<HTMLImageElement>('img[data-mission-asset]')]
      const readiness = await Promise.all(images.map(async image => {
        try {
          if (typeof image.decode === 'function') await image.decode()
          else if (!image.complete) await new Promise<void>((resolve, reject) => {
            image.addEventListener('load', () => resolve(), { once:true })
            image.addEventListener('error', () => reject(new Error('Image failed to load')), { once:true })
          })
          return true
        } catch { return false }
      }))
      if (disposed) return
      images.forEach((image, index) => {
        if (readiness[index]) return
        image.hidden = true
        if (image.dataset.missionAsset === 'rocket') rocket.classList.add('mission-rocket-fallback')
        else image.closest('.mission-planet-stop')?.classList.add('has-art-fallback')
      })
      if (media.matches || !rocket.animate) { complete(); return }
      frame = requestAnimationFrame(() => { if (!disposed) { try { launchSchedule() } catch { complete() } } })
    }
    void preload()

    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      cancelSchedule()
      window.removeEventListener('resize', resize)
      media.removeEventListener('change', onMotionChange)
      document.body.classList.remove('mission-active')
    }
  }, [playing, run, complete])

  const replay = () => {
    if (playing || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const bounds = rocketRef.current?.getBoundingClientRect()
    if (bounds) setSmokeOrigin({ x:`${((bounds.left + bounds.width * .2) / window.innerWidth) * 100}%`, y:`${((bounds.top + bounds.height / 2) / window.innerHeight) * 100}%` })
    setRun(value => value + 1)
    setPlaying(true)
  }
  return { playing, running, run, rocketRef, smokeOrigin, replay, skip:complete }
}
