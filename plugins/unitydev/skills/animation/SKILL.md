---
name: animation
description: Unity animation: Animator, blend trees, root motion, IK/Animation Rigging, Timeline, Playables, culling.
---
# Animation

- Parameters: cache `Animator.StringToHash`; gameplay state drives the Animator, never the reverse; smooth with `SetFloat(id, value, dampTime, Time.deltaTime)`.
- Structure: base locomotion blend tree (1D speed, or 2D Freeform Directional for strafing), upper-body layer with an Avatar Mask for actions, additive layer for recoil/breathing; Animator Override Controllers for variants sharing one state machine.
- Transitions: Has Exit Time off for responsive gameplay states; short fixed-duration blends; guard Any State transitions so they can't retrigger; `CrossFadeInFixedTime` for code-driven states.
- Root motion: `applyRootMotion` + `OnAnimatorMove` applying `animator.deltaPosition` through CharacterController.Move or Rigidbody.MovePosition; Update Mode "Animate Physics" when moving Rigidbodies.
- IK: Humanoid `OnAnimatorIK` (IK Pass enabled on the layer) for foot placement (raycast per foot, IK weight from a curve, lower the hips by the largest offset) and look-at. Animation Rigging package (Rig Builder, TwoBoneIKConstraint, MultiAimConstraint) for generic rigs and weapon hand IK.
- Animation Events call methods by name on the Animator's GameObject only; prefer StateMachineBehaviours or curves for logic that must not break silently.
- Timeline for cutscenes and scripted sequences: PlayableDirector bindings per track, Signals for gameplay hooks, Cinemachine track for cameras.
- Playables API for code-driven blending without a controller (many variations, procedural mixing).
- Performance: Culling Mode "Cull Update Transforms" or "Cull Completely" for off-screen characters; Optimize Game Objects in the rig import; fewer bones and Skin Weights quality per platform; GPU skinning; baked vertex animation in a shader for large crowds.
- Import: Humanoid for retargeting, Generic for creatures and props; Optimal keyframe compression; check loop pose and root transform settings per clip.
