export type MomentumState = 'HIGH' | 'STEADY' | 'LOW' | 'ZERO'
export type MomentumTrend = 'RISING' | 'DECLINING' | 'STABLE'

export type ActivityImpulse = {id: string; torque: number}
export type GyroMotionInput = {
  index: number
  state: MomentumState
  trend?: MomentumTrend
  activityImpulse?: ActivityImpulse
}
