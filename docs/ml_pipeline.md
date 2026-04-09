# Machine Learning Pipeline

The Anomaly Detection Engine operates parallel to the hard real-time loops. 

## Isolation Forest
We employ an unstructured Isolation Forest to trace multi-dimensional system behaviors. Unlike explicit boundary checking, this allows the AI to determine subtle correlations (e.g. slight positional variance alongside abnormal PWM draw) that signify impending failure.

## Feature Engineering
Inputs processed per window:
1. **Prediction Error**: $|y_{ekf} - y_{actual}|$ (Kalman innovation proxy).
2. **Control Effort Variations**: RMS of $u_{pwm}$.
3. **Tracking Error**: Positional error magnitude.
4. **Velocity Magnitude**: State momentum.

## Retraining Strategy
The `MLEngine` maintains a rolling deque in memory. As the hardware runs successfully, nominal operating data is ingested. The Isolation Forest is partially fit (warm-started) when the system confirms robust hold state over a 10-second sliding window, adjusting perfectly to changing coil temperature dynamics.
