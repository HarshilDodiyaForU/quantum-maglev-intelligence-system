# AI-Driven Antigravity Control System

<div align="center">
  <img src="docs/assets/banner_placeholder.png" alt="Antigravity System Banner" width="100%">
</div>

## 🚀 Overview
The **AI-Driven Antigravity Control System** (formerly Quantum Maglev) is an industry-grade cyber-physical platform. It integrates a high-frequency real-time ESP32 hardware controller with a Python-based Digital Twin, featuring an Extended Kalman Filter, hybrid PID/Feedforward control, robust anomaly detection, and an aerospace-grade React mission control dashboard.

## ✨ Engineering Highlights
- **Digital Twin Simulation**: Asynchronous tracking of physical state matching hardware reality.
- **Extended Kalman Filter (EKF)**: Sensor fusion achieving ultra-low latency state estimation.
- **Hybrid Control**: Feedforward compensation coupled with Adaptive PID control.
- **Anomaly Detection**: Online Isolation Forest for failure prediction and safety interlocking.
- **Mission Dashboard**: Real-time React/Vite telemetry visualization.

## 🛠️ System Architecture

```text
+-----------------------+      +-----------------------+      +--------------------------+
|  React Dashboard UI   |      |  Python Digital Twin  |      |      ESP32 Hardware      |
|-----------------------|      |-----------------------|      |--------------------------|
| - 60fps Telemetry     | <--> | - Extended Kalman     | <--> | - 100Hz Control Loop     |
| - Dynamic Tuning      | MQTT | - Isolation Forest ML | MQTT | - High-Freq PWM          |
| - Safety Overrides    |      | - Anomaly Detection   |      | - Hall & IMU Sensors     |
+-----------------------+      +-----------------------+      +--------------------------+
```

## ⚙️ System Modes

1. **Manual Mode**: Direct control using fixed base PID gains.
2. **Assisted Mode**: Adds mathematical Feedforward compensation based on physical laws to offload the integral term.
3. **Auto Mode**: AI Auto-Tuner continuously monitors positional variance and anomaly confidence to dynamically adapt P & D gains for optimal stability.

## 🧪 Failure Testing Scenarios

The system has been rigorously tested against simulated and physical disturbances:
- **Sensor Blackouts**: Hardware sensor dropouts simulate a blind flight. Anti-windup engages and state relies entirely on EKF prediction.
- **Force Spikes**: Impulse disturbances test the derivative response and immediate settling time.
- **Magnetic Interference**: Gradual anomaly introduction triggers the Isolation Forest, scaling gains to an ultra-stiff defensive posture.

## 🚦 Setup Instructions

### Python Backend (Digital Twin & ML Engine)
```bash
cd simulator
python -m venv venv
source venv/Scripts/activate  # Windows
# source venv/bin/activate  # Mac/Linux
pip install -r requirements.txt
python main.py
```

### Dashboard (React UI)
```bash
cd dashboard
npm install
npm run dev
```

### Firmware (ESP32)
- Open `firmware/esp32_control.ino` in Arduino IDE.
- Update WiFi mapping and MQTT broker credentials.
- Flash to an ESP32 WROOM-32.

## 🔮 Future Work
- Model Predictive Control (MPC) implementation.
- Online Reinforcement Learning (RL) for automated trajectory generation.
- Scalability to multi-magnet array levitation.

## 📄 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
