import {useEffect, useRef, useState} from 'react'
import {
  AmbientLight,
  DirectionalLight,
  OrthographicCamera,
  Quaternion,
  Scene,
  SRGBColorSpace,
  Vector3,
  WebGLRenderer,
} from 'three'
import {GyroMotionController} from './gyroMotion'
import type {GyroMotionInput} from './gyroTypes'
import {buildGyro, disposeGyro} from './gyroGeometry'

const ZERO_MOTION: GyroMotionInput = {index: 0, state: 'ZERO', trend: 'STABLE'}

function GyroFallback() {
  return <svg className="gyro-fallback" viewBox="0 0 320 250" aria-hidden="true">
    <ellipse cx="164" cy="214" rx="100" ry="17" fill="#242239"/>
    <path d="M112 35 C54 43 43 102 68 160 C88 207 128 217 167 194 C210 170 239 120 218 72 C201 33 159 20 112 35Z" fill="none" stroke="#11121c" strokeWidth="17" strokeLinecap="round"/>
    <path d="M112 35 C54 43 43 102 68 160 C88 207 128 217 167 194 C210 170 239 120 218 72 C201 33 159 20 112 35Z" fill="none" stroke="#252d58" strokeWidth="9" strokeLinecap="round"/>
    <path d="M92 49 C145 22 203 54 218 100 C232 143 200 184 150 193 C105 201 68 169 67 125 C66 94 75 63 92 49Z" fill="none" stroke="#11121c" strokeWidth="14" strokeLinecap="round"/>
    <path d="M92 49 C145 22 203 54 218 100 C232 143 200 184 150 193 C105 201 68 169 67 125 C66 94 75 63 92 49Z" fill="none" stroke="#b9a3ee" strokeWidth="7" strokeLinecap="round"/>
    <path d="M129 64 C165 47 190 66 186 98 C183 126 201 145 177 167 C156 187 118 176 112 149 C106 126 88 111 99 88 C106 74 115 69 129 64Z" fill="#f3ca57" stroke="#11121c" strokeWidth="6"/>
    <path d="M173 151 L213 184" stroke="#11121c" strokeWidth="11" strokeLinecap="round"/>
    <path d="M213 168 L241 179 L229 209 L199 201 L191 183Z" fill="#fff0b9" stroke="#11121c" strokeWidth="6" strokeLinejoin="round"/>
    <circle cx="148" cy="121" r="23" fill="#11121c" stroke="#11121c" strokeWidth="6"/>
    <circle cx="148" cy="121" r="16" fill="#78cdb3" stroke="#fffdf5" strokeWidth="4"/>
    <circle cx="148" cy="121" r="5" fill="#11121c"/>
  </svg>
}

export default function MomentumGyro({motion}: {motion?: GyroMotionInput}) {
  const hostRef = useRef<HTMLDivElement>(null)
  const motionRef = useRef(motion)
  motionRef.current = motion
  const controllerRef = useRef<GyroMotionController | null>(null)
  const renderRef = useRef<() => void>(() => {})
  const scheduleRef = useRef<() => void>(() => {})
  const reducedMotionRef = useRef(false)
  const [ready, setReady] = useState(false)
  const [webglFailed, setWebglFailed] = useState(false)

  useEffect(() => {
    const host = hostRef.current
    if (!host) return

    let disposed = false
    let renderer: WebGLRenderer | null = null
    let scene: Scene | null = null
    let gyroMaterials: ReturnType<typeof buildGyro>['materials'] | null = null
    let gyroModel: ReturnType<typeof buildGyro> | null = null
    let controller: GyroMotionController | null = null
    let resizeObserver: ResizeObserver | null = null
    let intersectionObserver: IntersectionObserver | null = null
    let animationFrame: number | null = null
    let lastFrameTime = 0
    let isElementVisible = true
    let isPageVisible = !document.hidden
    let prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let isReducedMotion = prefersReducedMotion.matches
    let onPageVisibility = () => {}
    let onReducedMotionChange = (_event: MediaQueryListEvent) => {}
    let previousWidth = 0
    let previousHeight = 0
    let windowResize: (() => void) | null = null

    const canvas = host.querySelector('canvas')
    if (!canvas) return
    const onContextCreationError = () => {
      if (!disposed) setWebglFailed(true)
    }
    const onContextLost = (event: Event) => {
      event.preventDefault()
      if (animationFrame !== null) cancelAnimationFrame(animationFrame)
      animationFrame = null
      if (!disposed) setWebglFailed(true)
    }
    canvas.addEventListener('webglcontextcreationerror', onContextCreationError)
    canvas.addEventListener('webglcontextlost', onContextLost)

    try {
      const contextOptions: WebGLContextAttributes = {alpha: true, antialias: true, powerPreference: 'low-power'}
      const context = canvas.getContext('webgl2', contextOptions) ?? canvas.getContext('webgl', contextOptions)
      if (!context) throw new Error('WebGL is unavailable')
      renderer = new WebGLRenderer({canvas, context, alpha: true, antialias: true, powerPreference: 'low-power'})
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5))
      renderer.outputColorSpace = SRGBColorSpace
      renderer.setClearColor(0x000000, 0)
      renderer.setScissorTest(false)

      scene = new Scene()
      scene.add(new AmbientLight('#ffffff', 2.05))
      const key = new DirectionalLight('#fff5d8', 3.1)
      key.position.set(-3.5, 6, 5)
      scene.add(key)
      const fill = new DirectionalLight('#bcc8ff', 1.15)
      fill.position.set(4, 1.5, -4)
      scene.add(fill)

      const gyro = buildGyro(scene)
      gyroModel = gyro
      gyroMaterials = gyro.materials
      controller = new GyroMotionController(motionRef.current ?? ZERO_MOTION)
      controllerRef.current = controller
      controller.setReducedMotion(isReducedMotion)
      const camera = new OrthographicCamera(-2, 2, 2, -2, 0.1, 100)
      camera.position.set(5.3, 4.3, 6.6)
      camera.lookAt(new Vector3(0, -0.04, 0))

      const outerDelta = new Quaternion()
      const innerDelta = new Quaternion()
      const outerPitch = new Quaternion()
      const innerPitch = new Quaternion()
      const rootPitch = new Quaternion()
      const rootRoll = new Quaternion()
      const spinAxis = new Vector3(0, 1, 0)
      const pitchAxis = new Vector3(1, 0, 0)
      const precessionAxis = new Vector3(0, 1, 0)
      const rollAxis = new Vector3(0, 0, 1)
      const applyMotion = () => {
        if (!gyroModel || !controller) return
        const pose = controller.snapshot
        gyroModel.root.position.set(...pose.position)
        rootPitch.setFromAxisAngle(pitchAxis, pose.rootPitch)
        rootRoll.setFromAxisAngle(rollAxis, pose.rootRoll)
        gyroModel.root.quaternion.copy(rootRoll).multiply(rootPitch)
        outerPitch.setFromAxisAngle(pitchAxis, pose.outerTiltX)
        outerDelta.setFromAxisAngle(precessionAxis, pose.outerTiltY).multiply(outerPitch)
        gyroModel.outerGimbal.quaternion.copy(gyroModel.baseQuaternions.outer).premultiply(outerDelta)
        innerPitch.setFromAxisAngle(pitchAxis, pose.innerTiltX)
        innerDelta.setFromAxisAngle(precessionAxis, pose.innerTiltY).multiply(innerPitch)
        gyroModel.innerGimbal.quaternion.copy(gyroModel.baseQuaternions.inner).multiply(innerDelta)
        gyroModel.rotorSpin.quaternion.setFromAxisAngle(spinAxis, pose.rotorAngle)
      }
      const renderCurrent = () => {
        if (disposed || !isElementVisible || !isPageVisible || !renderer || !scene) return
        applyMotion()
        renderer.render(scene, camera)
      }
      const cancelLoop = () => {
        if (animationFrame !== null) cancelAnimationFrame(animationFrame)
        animationFrame = null
        lastFrameTime = 0
      }
      const canAnimate = () => isElementVisible && isPageVisible && !isReducedMotion && !disposed
      const animate = (timestamp: number) => {
        animationFrame = null
        if (!canAnimate() || !controller) return
        const elapsed = lastFrameTime ? (timestamp - lastFrameTime) / 1000 : 1 / 60
        lastFrameTime = timestamp
        controller.advance(elapsed)
        renderCurrent()
        if (controller.isAnimating) animationFrame = requestAnimationFrame(animate)
        else lastFrameTime = 0
      }
      const schedule = () => {
        if (!canAnimate() || !controller?.isAnimating || animationFrame !== null) return
        if (!lastFrameTime) lastFrameTime = 0
        animationFrame = requestAnimationFrame(animate)
      }
      renderRef.current = renderCurrent
      scheduleRef.current = schedule

      const draw = (width: number, height: number) => {
        if (disposed || !isElementVisible || !isPageVisible || !renderer || !scene || width <= 0 || height <= 0) return
        if (Math.abs(width - previousWidth) < 1 && Math.abs(height - previousHeight) < 1) {
          renderCurrent()
          schedule()
          return
        }
        previousWidth = width
        previousHeight = height
        const aspect = width / height
        const viewHeight = Math.max(3.85, 3.55 / aspect)
        camera.left = -(viewHeight * aspect) / 2
        camera.right = (viewHeight * aspect) / 2
        camera.top = viewHeight / 2
        camera.bottom = -viewHeight / 2
        camera.updateProjectionMatrix()
        renderer.setSize(Math.round(width), Math.round(height), false)
        renderCurrent()
        schedule()
        setReady(true)
      }

      onPageVisibility = () => {
        isPageVisible = !document.hidden
        if (isPageVisible) {
          renderCurrent()
          schedule()
        } else cancelLoop()
      }
      onReducedMotionChange = (event: MediaQueryListEvent) => {
        isReducedMotion = event.matches
        reducedMotionRef.current = isReducedMotion
        controller?.setReducedMotion(isReducedMotion)
        if (isReducedMotion) cancelLoop()
        renderCurrent()
        schedule()
      }
      document.addEventListener('visibilitychange', onPageVisibility)
      prefersReducedMotion.addEventListener('change', onReducedMotionChange)
      reducedMotionRef.current = isReducedMotion

      if (typeof ResizeObserver !== 'undefined') {
        resizeObserver = new ResizeObserver((entries) => {
          const entry = entries[0]
          if (entry) draw(entry.contentRect.width, entry.contentRect.height)
        })
        resizeObserver.observe(host)
      } else {
        windowResize = () => draw(host.clientWidth, host.clientHeight)
        window.addEventListener('resize', windowResize)
      }

      if (typeof IntersectionObserver !== 'undefined') {
        isElementVisible = false
        intersectionObserver = new IntersectionObserver((entries) => {
          isElementVisible = Boolean(entries[0]?.isIntersecting)
          if (isElementVisible) draw(host.clientWidth, host.clientHeight)
          else cancelLoop()
        }, {rootMargin: '80px'})
        intersectionObserver.observe(host)
      }

      // Draw once even before the first observer notification; visibility callbacks
      // will skip work for offscreen mounts and redraw when the stage enters view.
      if (!intersectionObserver) draw(host.clientWidth, host.clientHeight)
      setWebglFailed(false)
    } catch {
      setWebglFailed(true)
    }

    return () => {
      disposed = true
      resizeObserver?.disconnect()
      intersectionObserver?.disconnect()
      if (animationFrame !== null) cancelAnimationFrame(animationFrame)
      document.removeEventListener('visibilitychange', onPageVisibility)
      prefersReducedMotion.removeEventListener('change', onReducedMotionChange)
      if (windowResize) window.removeEventListener('resize', windowResize)
      canvas.removeEventListener('webglcontextcreationerror', onContextCreationError)
      canvas.removeEventListener('webglcontextlost', onContextLost)
      if (scene && gyroMaterials) disposeGyro(scene, gyroMaterials)
      renderer?.dispose()
      controllerRef.current = null
      renderRef.current = () => {}
      scheduleRef.current = () => {}
    }
  }, [])

  useEffect(() => {
    const controller = controllerRef.current
    if (!controller) return
    controller.setInput(motion ?? ZERO_MOTION)
    controller.setReducedMotion(reducedMotionRef.current)
    renderRef.current()
    scheduleRef.current()
  }, [motion?.index, motion?.state, motion?.trend, motion?.activityImpulse?.id, motion?.activityImpulse?.torque])

  return <div ref={hostRef} className={`momentum-gyro${ready ? ' is-ready' : ''}${webglFailed ? ' is-fallback' : ''}`} data-momentum-index={motion?.index} data-momentum-state={motion?.state} role="img" aria-label="GYRO, a mechanical gyroscope sculpture with a spinning asymmetric rotor and intersecting gimbal rings.">
    <GyroFallback/>
    <canvas className="momentum-gyro-canvas" aria-hidden="true" style={{opacity:ready && !webglFailed ? 1 : 0}}/>
  </div>
}
