"""
Simulator and Digital Twin Main Entry Point.

Runs the real-time Python-based Digital Twin loop bridging simulated physics with
telemetry routing over MQTT. Incorporates Hybrid control (Feedforward + Adaptive PID),
EKF sensor fusion, and asynchronous data logging.
"""
import time
import json
import math
import random
from collections import deque
import paho.mqtt.client as mqtt
import numpy as np

# ML and Filtering Imports
from data_logger import AsyncDataLogger
from kalman import AntigravityKalmanFilter
from ml_engine import MLEngine

# --- CONFIGURATION ---
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
SESSION_ID = "proto3"
TOPIC_TELEMETRY = f"antigravity/{SESSION_ID}/telemetry"
TOPIC_TUNING = f"antigravity/{SESSION_ID}/tuning"
TOPIC_CONTROL = f"antigravity/{SESSION_ID}/control"
TOPIC_DISTURBANCE = f"antigravity/{SESSION_ID}/disturbance"

MASS = 0.1; GRAVITY = 9.81; C_MAG = 0.0001
DT = 0.01; TELEMETRY_DOWNSAMPLING = 4
MIN_DISTANCE = 0.005

# --- SYSTEM STATE ---
state = {
    'y': 0.1, 'v': 0.0,
    'setpoint': 0.04, 'enabled': True, 'mode': 'manual',
    'Kp': 1500.0, 'Ki': 50.0, 'Kd': 100.0,
    'active_Kp': 500.0, 'active_Ki': 50.0, 'active_Kd': 100.0,
    'u_pwm': 0.0, 'noise_std': 0.0002, 'delay_steps': 2,
    'sensor_blackout': 0, 
    'KF_y': 0.1, 'KF_v': 0.0 # Track KF state
}

control_state = {
    'integral': 0.0, 'prev_error': 0.0,
    'y_history': deque(maxlen=200),
    'prediction_error_hist': deque([0.0]*50, maxlen=50)
}

sensor_buffer = deque([state['y']] * max(1, state['delay_steps']), maxlen=max(1, state['delay_steps']))
last_predicted_y = state['y']

client = mqtt.Client()

# Core Services
logger = AsyncDataLogger("telemetry_dataset.csv")
kf = AntigravityKalmanFilter(dt=DT, process_noise_std=0.01, meas_noise_std=state['noise_std'])
ml_engine = MLEngine(logger)

def on_connect(c, u, f, rc):
    c.subscribe(TOPIC_TUNING)
    c.subscribe(TOPIC_CONTROL)
    c.subscribe(TOPIC_DISTURBANCE)

def on_message(c, u, msg):
    try:
        payload = json.loads(msg.payload.decode('utf-8'))
        t = msg.topic
        if t == TOPIC_TUNING:
            if 'Kp' in payload: state['Kp'] = float(payload['Kp'])
            if 'Ki' in payload: state['Ki'] = float(payload['Ki'])
            if 'Kd' in payload: state['Kd'] = float(payload['Kd'])
            if 'noise_std' in payload: 
                state['noise_std'] = float(payload['noise_std'])
                kf.R[0,0] = state['noise_std']**2 # dynamically update KF noise
            if 'delay_steps' in payload:
                 global sensor_buffer 
                 sensor_buffer = deque(sensor_buffer, maxlen=max(1, int(payload['delay_steps'])))
        elif t == TOPIC_CONTROL:
            if 'setpoint' in payload: state['setpoint'] = float(payload['setpoint']) / 1000.0
            if 'enabled' in payload: state['enabled'] = bool(payload['enabled'])
            if 'mode' in payload: state['mode'] = payload['mode']
        elif t == TOPIC_DISTURBANCE:
            if payload.get('type') == 'force_spike': state['v'] += float(payload.get('magnitude', 0.5))
            elif payload.get('type') == 'blackout': state['sensor_blackout'] = int(payload.get('duration', 50))
    except Exception as e: pass

client.on_connect = on_connect; client.on_message = on_message
client.connect(MQTT_BROKER, MQTT_PORT, 60); client.loop_start()

def clamp(val, mn, mx): return max(mn, min(val, mx))

def run_simulation():
    global state, control_state, sensor_buffer, last_predicted_y

    next_time = time.time()   # ✅ ADD THIS LINE

    frame_count = 0
    while True:
        loop_start_time = time.time()
        frame_count += 1
        
        # 1. Physics Engine
        true_y = max(state['y'], MIN_DISTANCE); true_v = state['v']
        fg = MASS * GRAVITY; fm = C_MAG * state['u_pwm'] / (true_y ** 2)
        accel = (fg - fm) / MASS
        state['v'] += accel * DT; state['v'] *= 0.98
        state['y'] += state['v'] * DT
        if state['y'] > 0.1: state['y'] = 0.1; state['v'] = 0.0
        if state['y'] <= MIN_DISTANCE: state['y'] = MIN_DISTANCE; state['v'] *= -0.2
        
        # 2. Sensors
        if state['sensor_blackout'] > 0:
            state['sensor_blackout'] -= 1; noisy_y = sensor_buffer[-1]
        else:
            noisy_y = true_y + random.gauss(0, state['noise_std'])
        sensor_buffer.append(noisy_y)
        measured_y = sensor_buffer[0]
        
        # 3. Kalman Filter (Use non-linear calculated expected acceleration)
        nonlinear_accel = (MASS * GRAVITY - C_MAG * state['u_pwm'] / max(MIN_DISTANCE, state['y'])**2) / MASS
        kf.predict(nonlinear_accel)
        kf.update(measured_y)
        est_y, est_v = kf.get_state()
        state['KF_y'] = max(MIN_DISTANCE, est_y)
        state['KF_v'] = est_v
        
        # 4. Intelligence / Anomaly Detection
        pred_err = abs(last_predicted_y - state['KF_y'])
        control_state['prediction_error_hist'].append(pred_err)
        error = state['KF_y'] - state['setpoint']
        ml_confidence, is_anomaly = ml_engine.evaluate_state(pred_err, kf.innovation, state['u_pwm'], error, state['KF_v'])
        
        # 5. Hybrid Control (Using Filtered States!)
        error = state['KF_y'] - state['setpoint']
        u_ff = (MASS * GRAVITY * (state['setpoint']**2)) / C_MAG
        gain_scale = (state['setpoint'] / 0.04) ** 2
        var_pos = np.var(list(control_state['y_history'])[-50:]) if len(control_state['y_history'])>10 else 0
        
        if state['mode'] == 'manual':
            state['active_Kp'] = state['Kp']
            state['active_Kd'] = state['Kd']
            u_base = 0.0
        elif state['mode'] == 'assisted': 
            state['active_Kp'] = state['Kp'] * gain_scale
            state['active_Kd'] = state['Kd']
            u_base = u_ff
        elif state['mode'] == 'auto':
            # ML Auto-Tuner applies specific gains based on variance & confidence
            new_kp, _, new_kd = ml_engine.auto_tune_gains(state['Kp'], state['Ki'], state['Kd'], is_anomaly, pred_err, var_pos)
            state['Kp'] = new_kp; state['Kd'] = new_kd # push to base
            state['active_Kp'] = new_kp * gain_scale
            state['active_Kd'] = new_kd
            u_base = u_ff
            
            # Emergency ML->Control Override
            if is_anomaly or ml_confidence < 40:
                state['active_Kp'] *= 0.85
                state['active_Kd'] *= 1.3
            
        if state['enabled']:
            if state['sensor_blackout'] > 0:
                control_state['integral'] *= 0.98 # Real anti-windup decay during blackout
            else:
                control_state['integral'] = clamp(control_state['integral'] + error*DT, -10.0, 10.0)
            
            derivative = (error - control_state['prev_error']) / DT
            # Optional: use KF velocity for derivative -> derivative = state['KF_v']
            u_fb = state['active_Kp']*error + state['Ki']*control_state['integral'] + state['active_Kd']*state['KF_v']
            state['u_pwm'] = clamp(u_base + u_fb, 0.0, 1.0)
            control_state['prev_error'] = error
        else:
            state['u_pwm'] = 0.0; control_state['integral'] = 0.0; control_state['prev_error'] = 0.0
            
        last_predicted_y = state['KF_y'] + DT * state['KF_v']
        control_state['y_history'].append(state['KF_y'])

        # 6. Logging Pipeline Extractor
        avg_pred_err = sum(control_state['prediction_error_hist'])/50.0
        logger.log({
            "timestamp": time.time(),
            "y_actual": true_y, "y_measured": measured_y, "y_estimated": state['KF_y'], "v_estimated": state['KF_v'],
            "setpoint": state['setpoint'], "control_signal": state['u_pwm'], 
            "prediction_error": avg_pred_err, "innovation": float(kf.innovation), 
            "active_Kp": state['active_Kp'], "active_Kd": state['active_Kd'], 
            "disturbance_active": state['sensor_blackout'] > 0, "mode": state['mode']
        })
        
        # 7. Telemetry Out
        if frame_count % TELEMETRY_DOWNSAMPLING == 0:
            client.publish(TOPIC_TELEMETRY, json.dumps({
                'time': time.time(),
                'y_actual': true_y * 1000,
                'y_measured': measured_y * 1000,
                'y_estimated': state['KF_y'] * 1000,
                'velocity': state['KF_v'] * 1000,
                'setpoint': state['setpoint'] * 1000,
                'control_signal': state['u_pwm'] * 100,
                'prediction_error': avg_pred_err * 1000,
                'variance': float(var_pos), # Send variance for dashboard math
                'ml_confidence': round(ml_confidence, 1),
                'anomaly_flag': bool(is_anomaly),
                'mode': state['mode']
            }))
            
        # 8. Fixed Timestep Loop Timing
        next_time += DT
        sleep_time = next_time - time.time()
        if sleep_time > 0:
            time.sleep(sleep_time)

if __name__ == '__main__':
    try: 
        global next_time
        next_time = time.time()
        run_simulation()
    except KeyboardInterrupt:
        logger.stop(); ml_engine.stop(); client.loop_stop(); client.disconnect()
