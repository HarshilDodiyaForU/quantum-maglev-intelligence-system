# System Architecture

The Antigravity Control System relies on a layered cyber-physical architecture ensuring real-time response and high-level analytical capabilities.

## 1. Hardware Layer (ESP32)
Located in `firmware/`. The ESP32 is responsible for high-frequency physics interactions.
- **Sensors:** Hall Effect sensor array for positioning, MPU6050 for board inclination.
- **Actuators:** PWM outputs feeding a motor driver tailored for inductive electromagnet loads.
- **Processing Unit:** FreeRTOS dual-core operation (Core 0 handles MQTT, Core 1 handles physics).

## 2. Digital Twin & Control Layer (Python)
Located in `simulator/`. Matches hardware dynamics on the server to perform heavy calculations.
- **Simulation Engine:** Replicates non-linear electromagnet force curves.
- **Sensor Fusion:** Extended Kalman Filter (`kalman.py`) running at precise iterations.

## 3. Intelligence Layer (Python ML Engine)
- Extracts live vectors (Prediction Error, Innovation, Control Effort).
- Uses `scikit-learn` Isolation Forest to detect physical anomalies before human perception.
- Adjusts Control parameters safely to prevent payload drop.

## 4. UI Layer (React Dashboard)
Located in `dashboard/`.
- A 60 FPS plotting interface powered by Vite/React.
- Establishes a bidirectional MQTT bridge directly to the tuning topics.
