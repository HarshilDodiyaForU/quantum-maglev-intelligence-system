# Control System Design

The system employs a Hybrid Controller blending foundational physics models with reactive error compensation.

## Feedforward (Mathematical Assist)
The primary force countering gravity is derived explicitly, removing the burden from the PID Integral term.
$$ F_m = \frac{C_{mag} \cdot I}{y^2} $$
Setting $F_m = m \cdot g$, the feedforward control effort $u_{ff}$ is computed given the current positional setpoint $y_{sp}$:
$$ u_{ff} = \frac{m \cdot g \cdot y_{sp}^2}{C_{mag}} $$

## Feedback (Adaptive PID)
A standard position-velocity PID corrects the residual error caused by aerodynamics and model imperfections.
- **Proportional ($K_p$)**: Dictates stiffness.
- **Integral ($K_i$)**: Eradicates steady-state error. (Subject to clamping anti-windup).
- **Derivative ($K_d$)**: Provides damping based on the EKF velocity estimate, avoiding the noise of raw numerical differentiation.

## Gain Scheduling (Auto Mode)
During AI assistance, the base gains are shifted dynamically as $K_{active} = K_{base} \cdot f(\text{confidence})$. If stability drops, the system inflates D-gain globally to suppress oscillations.
