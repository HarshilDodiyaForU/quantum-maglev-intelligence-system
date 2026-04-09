# Control Loop Timing Hierarchy

Hard deadlines define the physical performance bounds of the Antigravity Maglev.

### 1. Electrical Action (200 µs)
- PWM Base Frequency: 5kHz.
- The coil current switching interval happens independently via EPS32 LEDC hardware timers.

### 2. Inner Digital Loop (10 ms)
- ESP32 SensorTask / Python Physics Core.
- Execution Rate: 100 Hz.
- Deadlines: EKF Predict/Update + Feedforward PID execution + PWM Duty application.

### 3. Telemetry Stream (40 ms)
- Downsampled JSON serialization.
- Publish Rate: 25 Hz.

### 4. Overarching AI Loop (200 ms)
- Isolation Forest prediction sequence.
- Rate: 5 Hz.
- The MLEngine requires sufficient sampling history to derive statistical meaning, running too fast obscures variance trends.
