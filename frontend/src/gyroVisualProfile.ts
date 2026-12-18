export type VisualProfile = {
  normalizedIndex: number
  targetAngularVelocity: number
  rotationalInertia: number
  accelerationResponse: number
  angularDamping: number
  precessionStrength: number
  wobbleAmplitude: number
  translationAmplitude: number
}

export const GYRO_VISUAL_CONFIG = Object.freeze({
  maximumAngularSpeed: 2.9,
  speedCurveExponent: 0.75,
  rotationalInertia: 0.82,
  accelerationResponseAtZero: 2.2,
  accelerationResponseRange: 2.8,
  angularDampingAtZero: 0.78,
  angularDampingAtHigh: 0.12,
  angularDampingRange: 0.48,
  precessionAtHigh: 0.025,
  precessionRange: 0.34,
  wobbleAtHigh: 0.008,
  wobbleRange: 0.26,
  translationAtHigh: 0.006,
  translationRange: 0.035,
  maximumTranslation: 0.075,
  maximumFrameDelta: 0.08,
  maximumSubstep: 1 / 120,
  linearMass: 0.64,
  translationSpring: 4.2,
  translationDamping: 3.1,
  smoothing: {level: 0.42, wobble: 0.5, precession: 0.58},
})

export function mapMomentumToVisual(index: number): VisualProfile {
  const safeIndex = Number.isFinite(index) ? Math.min(100, Math.max(0, index)) : 0
  const normalizedIndex = safeIndex / 100
  return {
    normalizedIndex,
    targetAngularVelocity: normalizedIndex === 0 ? 0
      : GYRO_VISUAL_CONFIG.maximumAngularSpeed * Math.pow(normalizedIndex, GYRO_VISUAL_CONFIG.speedCurveExponent),
    rotationalInertia: GYRO_VISUAL_CONFIG.rotationalInertia,
    accelerationResponse: GYRO_VISUAL_CONFIG.accelerationResponseAtZero
      + GYRO_VISUAL_CONFIG.accelerationResponseRange * normalizedIndex,
    angularDamping: normalizedIndex === 0 ? GYRO_VISUAL_CONFIG.angularDampingAtZero
      : GYRO_VISUAL_CONFIG.angularDampingAtHigh + (1 - normalizedIndex) * GYRO_VISUAL_CONFIG.angularDampingRange,
    precessionStrength: normalizedIndex === 0 ? 0 : GYRO_VISUAL_CONFIG.precessionAtHigh
      + (1 - normalizedIndex) * GYRO_VISUAL_CONFIG.precessionRange,
    wobbleAmplitude: normalizedIndex === 0 ? 0 : GYRO_VISUAL_CONFIG.wobbleAtHigh
      + Math.pow(1 - normalizedIndex, 1.45) * GYRO_VISUAL_CONFIG.wobbleRange,
    translationAmplitude: normalizedIndex === 0 ? 0 : GYRO_VISUAL_CONFIG.translationAtHigh
      + (1 - normalizedIndex) * GYRO_VISUAL_CONFIG.translationRange,
  }
}
