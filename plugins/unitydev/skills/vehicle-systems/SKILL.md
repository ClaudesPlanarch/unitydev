---
name: vehicle-systems
description: Unity vehicles: WheelCollider/raycast suspension, drivetrain, steering, tire friction, anti-roll, AI drivers.
---
# Vehicle systems

Decide and record the model first (`ud remember decision "Vehicles: ..."`): arcade raycast suspension (most controllable), WheelCollider sim-lite, or an existing third-party vehicle asset in the project (extend it, don't replace it).

## WheelCollider setup
- Rigidbody 1000-1600 kg, interpolation on, custom `centerOfMass` low (near axle height) and slightly forward.
- Suspension per wheel: spring k = m_wheel·(2πf)² with f ≈ 1.5-2.5 Hz; damper c = 2ζ·√(k·m_wheel) with ζ ≈ 0.3-0.5; `targetPosition` 0.5; `suspensionDistance` 0.1-0.3 m; `forceAppPointDistance` near 0 to reduce body roll.
- Friction: forward extremum slip ≈ 0.4, sideways extremum slip ≈ 0.2-0.25, asymptote values below extremum; tune grip per surface through `stiffness` (look up the surface under each wheel).
- Stability at speed: `ConfigureVehicleSubsteps(5f, 12, 15)` on one WheelCollider; lower the fixed timestep only with evidence.
- Visual wheels: `GetWorldPose(out pos, out rot)` applied in Update/LateUpdate to separate mesh transforms; never parent meshes under the collider.

## Drivetrain
- Engine torque from an AnimationCurve (RPM -> Nm). Engine RPM = max(idle, average driven-wheel rpm × gear ratio × final drive). Wheel torque = engine torque × gear × final drive × efficiency (0.7-0.85), split across driven wheels (open diff) or biased (limited slip).
- Gearbox: upshift near 85-90% of redline, downshift with hysteresis, 0.1-0.3 s shift cutting torque; reverse only after stopping.
- Brakes: `brakeTorque` with 60-70% front bias; handbrake on the rear axle (lower sideways stiffness for drifts).

## Steering and assists
- Speed-sensitive max steer (e.g. 35° at rest to about 10° at top speed); Ackermann: inner = atan(L / (R − T/2)), outer = atan(L / (R + T/2)).
- Anti-roll bar per axle: travel = (−wheelLocalHitY − radius) / suspensionDistance (1 when airborne); force = (travelL − travelR) × antiRoll, added downward on one side and upward on the other at the wheel positions.
- Downforce ∝ v²; traction control (cut torque when forward slip exceeds a threshold); ABS (pulse brake when slip is high); optional drift assist for arcade handling.

## Arcade raycast model
Per wheel: raycast down; spring force = (rest − hitDistance)·k − (velocity along up)·d; lateral grip force = −dot(pointVelocity, right) × grip × (mass/4) / fixedDeltaTime (clamped); drive force along forward at the contact point.

## AI drivers
Spline or waypoint path, lookahead proportional to speed; steer = signed angle to target / max steer; target speed from upcoming curvature; sensor raycasts for avoidance; rubber-banding as data.

Controller skeleton and starting values (load only when building a new vehicle): `${CLAUDE_SKILL_DIR}/references/wheelcollider-skeleton.md`
