import {Vector3} from 'three'
import type {GyroMotionInput} from './gyroTypes'
import {GYRO_VISUAL_CONFIG, mapMomentumToVisual} from './gyroVisualProfile'

export type MotionSnapshot = {
  rotorAngle: number
  angularVelocity: number
  angularAcceleration: number
  appliedTorque: number
  angularMomentum: number
  phase: number
  outerTiltX: number
  outerTiltY: number
  innerTiltX: number
  innerTiltY: number
  rootPitch: number
  rootRoll: number
  position: [number, number, number]
  velocity: [number, number, number]
  linearMomentum: [number, number, number]
}

const TWO_PI = Math.PI * 2
const ZERO_INPUT: GyroMotionInput = {index: 0, state: 'ZERO', trend: 'STABLE'}

export class GyroMotionController {
  private input: GyroMotionInput = ZERO_INPUT
  private profile = mapMomentumToVisual(0)
  private targetAngularVelocity = 0
  private angularVelocity = 0
  private angularAcceleration = 0
  private appliedTorque = 0
  private rotorAngle = 0
  private phase = 0
  private currentLevel = 0
  private currentWobble = 0
  private currentPrecession = 0
  private readonly position = new Vector3()
  private readonly velocity = new Vector3()
  private readonly acceleration = new Vector3()
  private readonly targetPosition = new Vector3()
  private pendingImpulseTorque = 0
  private lastImpulseId: string | null = null
  private trendPulse = 0
  private trendPulseEnvelope = 0
  private reducedMotion = false

  constructor(input: GyroMotionInput = ZERO_INPUT) {
    this.setInput(input)
  }

  setInput(input: GyroMotionInput) {
    const index = Number.isFinite(input.index) ? Math.min(100, Math.max(0, input.index)) : 0
    if (index > 0 && input.trend && input.trend !== this.input.trend) {
      this.trendPulse = input.trend === 'RISING' ? 0.18 : input.trend === 'DECLINING' ? -0.12 : 0
      this.trendPulseEnvelope = this.trendPulse === 0 ? 0 : 1
    } else if (index === 0) {
      this.trendPulse = 0
      this.trendPulseEnvelope = 0
    }
    this.input = {...input, index}
    this.profile = mapMomentumToVisual(index)
    this.targetAngularVelocity = this.profile.targetAngularVelocity

    const impulse = input.activityImpulse
    if (impulse && impulse.id && impulse.id !== this.lastImpulseId) {
      const torque = Number.isFinite(impulse.torque) ? Math.min(2.5, Math.max(-2.5, impulse.torque)) : 0
      this.pendingImpulseTorque += torque
      this.lastImpulseId = impulse.id
    } else if (!impulse) {
      this.lastImpulseId = null
    }
  }

  setReducedMotion(enabled: boolean) {
    this.reducedMotion = enabled
    if (enabled) {
      this.angularVelocity = 0
      this.angularAcceleration = 0
      this.appliedTorque = 0
      this.pendingImpulseTorque = 0
      this.trendPulse = 0
      this.trendPulseEnvelope = 0
      this.currentLevel = 0
      this.currentWobble = 0
      this.currentPrecession = 0
      this.position.set(0, 0, 0)
      this.velocity.set(0, 0, 0)
      this.acceleration.set(0, 0, 0)
      this.targetPosition.set(0, 0, 0)
    }
  }

  get isAnimating() {
    if (this.reducedMotion) return false
    return this.targetAngularVelocity > 0.001
      || Math.abs(this.angularVelocity) > 0.004
      || Math.abs(this.pendingImpulseTorque) > 0.008
      || this.currentLevel > 0.002
      || this.currentWobble > 0.0015
      || this.currentPrecession > 0.0015
      || this.position.lengthSq() > 0.000002
      || this.velocity.lengthSq() > 0.00001
  }

  get snapshot(): MotionSnapshot {
    const {angularVelocity: omega} = this
    return {
      rotorAngle: this.rotorAngle,
      angularVelocity: omega,
      angularAcceleration: this.angularAcceleration,
      appliedTorque: this.appliedTorque,
      angularMomentum: this.profile.rotationalInertia * omega,
      phase: this.phase,
      outerTiltX: this.currentWobble * Math.sin(this.phase * 0.73),
      outerTiltY: this.currentPrecession * Math.sin(this.phase),
      innerTiltX: this.currentWobble * 0.62 * Math.sin(this.phase * 0.81 + 0.88),
      innerTiltY: this.currentPrecession * 0.74 * Math.sin(this.phase * 1.13 + 0.46),
      rootPitch: this.currentWobble * 0.24 * Math.sin(this.phase * 0.59 + 0.2),
      rootRoll: this.currentWobble * 0.2 * Math.sin(this.phase * 0.67 + 1.1),
      position: [this.position.x, this.position.y, this.position.z],
      velocity: [this.velocity.x, this.velocity.y, this.velocity.z],
      linearMomentum: [GYRO_VISUAL_CONFIG.linearMass * this.velocity.x,
        GYRO_VISUAL_CONFIG.linearMass * this.velocity.y,
        GYRO_VISUAL_CONFIG.linearMass * this.velocity.z],
    }
  }

  advance(elapsedSeconds: number) {
    if (this.reducedMotion || !Number.isFinite(elapsedSeconds) || elapsedSeconds <= 0) return this.snapshot
    const frameTime = Math.min(elapsedSeconds, GYRO_VISUAL_CONFIG.maximumFrameDelta)
    const steps = Math.max(1, Math.ceil(frameTime / GYRO_VISUAL_CONFIG.maximumSubstep))
    const dt = frameTime / steps
    for (let step = 0; step < steps; step += 1) {
      const levelResponse = 1 - Math.exp(-dt / GYRO_VISUAL_CONFIG.smoothing.level)
      const wobbleResponse = 1 - Math.exp(-dt / GYRO_VISUAL_CONFIG.smoothing.wobble)
      const precessionResponse = 1 - Math.exp(-dt / GYRO_VISUAL_CONFIG.smoothing.precession)
      this.currentLevel += (this.profile.normalizedIndex - this.currentLevel) * levelResponse
      this.currentWobble += (this.profile.wobbleAmplitude - this.currentWobble) * wobbleResponse
      this.currentPrecession += (this.profile.precessionStrength - this.currentPrecession) * precessionResponse

      const driveScale = 1 + Math.max(0, this.trendPulse * this.trendPulseEnvelope)
      const dampingScale = 1 + Math.max(0, -this.trendPulse * this.trendPulseEnvelope)
      const driveTorque = (this.targetAngularVelocity - this.angularVelocity)
        * this.profile.accelerationResponse * driveScale
        + this.pendingImpulseTorque
      const dampingTorque = this.profile.angularDamping * dampingScale * this.angularVelocity
      this.appliedTorque = driveTorque
      // Angular acceleration follows alpha = net torque / inertia; L = I * omega is
      // used below to bound torque-driven precession at low spin rates.
      this.angularAcceleration = (driveTorque - dampingTorque) / this.profile.rotationalInertia
      this.angularVelocity = Math.min(GYRO_VISUAL_CONFIG.maximumAngularSpeed + 0.25,
        Math.max(-0.35, this.angularVelocity + this.angularAcceleration * dt))
      this.rotorAngle = (this.rotorAngle + this.angularVelocity * dt) % TWO_PI
      this.pendingImpulseTorque *= Math.exp(-dt * 3.2)
      this.trendPulseEnvelope *= Math.exp(-dt / 0.85)

      const angularMomentum = Math.abs(this.profile.rotationalInertia * this.angularVelocity)
      const torquePrecession = Math.min(1.3, Math.abs(driveTorque) / (angularMomentum + 0.25))
      const precessionRate = this.targetAngularVelocity > 0
        ? Math.abs(this.angularVelocity) * 0.24 + torquePrecession * this.profile.precessionStrength
        : Math.abs(this.angularVelocity) * 0.24
      this.phase = (this.phase + precessionRate * dt) % TWO_PI

      const amplitude = this.profile.translationAmplitude * Math.min(1, this.currentLevel * 1.8)
      this.targetPosition.set(
        amplitude * Math.sin(this.phase * 0.71),
        amplitude * 0.62 * Math.sin(this.phase * 0.53 + 0.8),
        amplitude * 0.48 * Math.cos(this.phase * 0.64 + 0.35),
      )
      if (this.targetAngularVelocity === 0) this.targetPosition.set(0, 0, 0)
      this.acceleration.copy(this.targetPosition).sub(this.position).multiplyScalar(GYRO_VISUAL_CONFIG.translationSpring)
        .addScaledVector(this.velocity, -GYRO_VISUAL_CONFIG.translationDamping)
        .multiplyScalar(1 / GYRO_VISUAL_CONFIG.linearMass)
      this.velocity.addScaledVector(this.acceleration, dt)
      this.position.addScaledVector(this.velocity, dt)
      this.position.set(
        Math.max(-GYRO_VISUAL_CONFIG.maximumTranslation, Math.min(GYRO_VISUAL_CONFIG.maximumTranslation, this.position.x)),
        Math.max(-GYRO_VISUAL_CONFIG.maximumTranslation, Math.min(GYRO_VISUAL_CONFIG.maximumTranslation, this.position.y)),
        Math.max(-GYRO_VISUAL_CONFIG.maximumTranslation, Math.min(GYRO_VISUAL_CONFIG.maximumTranslation, this.position.z)),
      )
    }

    if (this.targetAngularVelocity === 0
      && Math.abs(this.angularVelocity) < 0.004
      && Math.abs(this.pendingImpulseTorque) < 0.008
      && this.currentLevel < 0.002
      && this.currentWobble < 0.0015
      && this.currentPrecession < 0.0015
      && this.position.lengthSq() < 0.000002
      && this.velocity.lengthSq() < 0.00001) {
      this.angularVelocity = 0
      this.angularAcceleration = 0
      this.appliedTorque = 0
      this.pendingImpulseTorque = 0
      this.currentLevel = 0
      this.currentWobble = 0
      this.currentPrecession = 0
      this.position.set(0, 0, 0)
      this.velocity.set(0, 0, 0)
      this.acceleration.set(0, 0, 0)
      this.targetPosition.set(0, 0, 0)
    }
    return this.snapshot
  }
}
