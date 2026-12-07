# WheelCollider car skeleton (Unity 2021.3+; uses `linearVelocity` on Unity 6)
Starting values for a 1300 kg road car: spring 35000, damper 4500, suspensionDistance 0.2, wheel mass 20, radius 0.34, forward stiffness 1.5, sideways stiffness 1.8, maxMotorTorque via curve peak ~280 Nm, gears {3.2, 2.1, 1.5, 1.15, 0.92}, final drive 3.7, antiRoll 5000.

```csharp
using UnityEngine;

[RequireComponent(typeof(Rigidbody))]
public sealed class CarController : MonoBehaviour
{
    [System.Serializable] public struct Axle { public WheelCollider left, right; public Transform leftMesh, rightMesh; public bool motor, steering; }

    [SerializeField] Axle[] axles;
    [SerializeField] Vector3 centerOfMassOffset = new Vector3(0f, -0.4f, 0.1f);
    [SerializeField] AnimationCurve torqueCurve = AnimationCurve.EaseInOut(800f, 180f, 6500f, 260f);
    [SerializeField] float[] gearRatios = { 3.2f, 2.1f, 1.5f, 1.15f, 0.92f };
    [SerializeField] float finalDrive = 3.7f, efficiency = 0.8f, idleRpm = 800f, redlineRpm = 6800f;
    [SerializeField] float maxSteerLow = 35f, maxSteerHigh = 10f, steerFadeSpeed = 40f; // m/s
    [SerializeField] float brakeTorque = 3000f, antiRoll = 5000f, downforce = 2f;

    Rigidbody body;
    int gear;
    float throttle, steer, brake;
    public float EngineRpm { get; private set; }

    void Awake()
    {
        body = GetComponent<Rigidbody>();
        body.centerOfMass += centerOfMassOffset;
        if (axles.Length > 0) axles[0].left.ConfigureVehicleSubsteps(5f, 12, 15);
    }

    // Feed from input or AI: throttle/brake 0..1, steer -1..1.
    public void SetInput(float throttleInput, float steerInput, float brakeInput)
    {
        throttle = Mathf.Clamp01(throttleInput);
        steer = Mathf.Clamp(steerInput, -1f, 1f);
        brake = Mathf.Clamp01(brakeInput);
    }

    void FixedUpdate()
    {
#if UNITY_6000_0_OR_NEWER
        float speed = body.linearVelocity.magnitude;
#else
        float speed = body.velocity.magnitude;
#endif
        float steerAngle = steer * Mathf.Lerp(maxSteerLow, maxSteerHigh, speed / steerFadeSpeed);

        float wheelRpm = 0f; int driven = 0;
        foreach (var a in axles) if (a.motor) { wheelRpm += a.left.rpm + a.right.rpm; driven += 2; }
        wheelRpm = driven > 0 ? wheelRpm / driven : 0f;
        float ratio = gearRatios[gear] * finalDrive;
        EngineRpm = Mathf.Clamp(Mathf.Abs(wheelRpm) * ratio, idleRpm, redlineRpm);
        UpdateGear();

        float wheelTorque = driven > 0 ? torqueCurve.Evaluate(EngineRpm) * ratio * efficiency * throttle / driven : 0f;
        foreach (var a in axles)
        {
            if (a.steering) { a.left.steerAngle = steerAngle; a.right.steerAngle = steerAngle; }
            if (a.motor) { a.left.motorTorque = wheelTorque; a.right.motorTorque = wheelTorque; }
            a.left.brakeTorque = a.right.brakeTorque = brake * brakeTorque;
            ApplyAntiRoll(a.left, a.right);
        }
        body.AddForce(-transform.up * downforce * speed * speed);
    }

    void UpdateGear()
    {
        if (EngineRpm > redlineRpm * 0.9f && gear < gearRatios.Length - 1) gear++;
        else if (EngineRpm < redlineRpm * 0.4f && gear > 0) gear--;
    }

    void ApplyAntiRoll(WheelCollider l, WheelCollider r)
    {
        float travelL = 1f, travelR = 1f;
        bool groundedL = l.GetGroundHit(out WheelHit hitL), groundedR = r.GetGroundHit(out WheelHit hitR);
        if (groundedL) travelL = (-l.transform.InverseTransformPoint(hitL.point).y - l.radius) / l.suspensionDistance;
        if (groundedR) travelR = (-r.transform.InverseTransformPoint(hitR.point).y - r.radius) / r.suspensionDistance;
        float force = (travelL - travelR) * antiRoll;
        if (groundedL) body.AddForceAtPosition(l.transform.up * -force, l.transform.position);
        if (groundedR) body.AddForceAtPosition(r.transform.up * force, r.transform.position);
    }

    void LateUpdate()
    {
        foreach (var a in axles) { SyncMesh(a.left, a.leftMesh); SyncMesh(a.right, a.rightMesh); }
    }

    static void SyncMesh(WheelCollider c, Transform mesh)
    {
        if (mesh == null) return;
        c.GetWorldPose(out Vector3 pos, out Quaternion rot);
        mesh.SetPositionAndRotation(pos, rot);
    }
}
```
Next steps usually needed: reverse gear and brake-to-reverse logic, shift delay with torque cut, surface-dependent friction, traction control/ABS, engine audio from `EngineRpm`.
