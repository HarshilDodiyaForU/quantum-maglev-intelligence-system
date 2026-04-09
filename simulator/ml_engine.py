"""
Machine Learning Anomaly Detection Engine.

Uses scikit-learn's Isolation Forest to monitor the control loop execution in real-time.
Continuously warm-starts the model to adapt to new baseline states and dynamically
tunes the PID gains based on confidence interval scores.
"""
import time
import threading
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from collections import deque

class MLEngine:
    def __init__(self, data_logger):
        self.logger = data_logger
        self.model = None
        self.running = True
        
        self.training_interval = 10.0 # Train every 10 seconds
        self.latest_confidence = 100.0
        self.is_training = False
        
        self.feature_history = deque(maxlen=50) # Maintain short history of features
        
        self.train_thread = threading.Thread(target=self._training_loop, daemon=True)
        self.model_lock = threading.Lock()
        self.train_thread.start()

    def _training_loop(self):
        """ Background thread constantly training Isolation Forest on new CSV logs """
        while self.running:
            time.sleep(self.training_interval)
            
            # Fetch recent dataset from data_logger
            df = self.logger.get_recent_data(n_rows=2000)
            
            if len(df) < 500:
                continue # Not enough data
            
            # Prepare feature vector: Expand to 5 key signals
            try:
                features = df[['prediction_error', 'innovation', 'control_signal', 'y_estimated', 'v_estimated']].copy()
                # Derive absolute errors and velocity
                features['error'] = abs(features['y_estimated'] - df['setpoint'])
                features['abs_pred_err'] = abs(features['prediction_error'])
                features['abs_innov'] = abs(features['innovation'])
                features['abs_ctrl'] = abs(features['control_signal'])
                features['abs_vel'] = abs(features['v_estimated'])
                
                final_features = features[['abs_pred_err', 'abs_innov', 'abs_ctrl', 'error', 'abs_vel']]
                final_features.fillna(0, inplace=True)
                
                # Setup Isolation Forest
                self.is_training = True
                iso_forest = IsolationForest(contamination=0.05, n_estimators=50, random_state=42)
                iso_forest.fit(final_features)
                
                # Atomic swap with lock
                with self.model_lock:
                    self.model = iso_forest
                self.is_training = False
                
            except Exception as e:
                self.is_training = False
                print(f"[ML Engine] Training Failed: {e}")

    def evaluate_state(self, prediction_error, innovation, control_signal, error, KF_velocity):
        """ Called rapidly at 100Hz from physics loop """
        feature_vec = [abs(prediction_error), abs(innovation), abs(control_signal), abs(error), abs(KF_velocity)]
        self.feature_history.append(feature_vec)
        
        with self.model_lock:
            local_model = self.model
            
        if local_model is None or len(self.feature_history) < 10:
            return 100.0, False # Defaults
            
        try:
            X_test = pd.DataFrame(
                [feature_vec],
                columns=['abs_pred_err', 'abs_innov', 'abs_ctrl', 'error', 'abs_vel']
            )
            
            anomaly_score = local_model.score_samples(X_test)[0] 
            confidence = max(0.0, min(100.0, (anomaly_score + 0.8) * 125.0))
            is_anomaly = local_model.predict(X_test)[0] == -1
            
            self.latest_confidence = confidence
            return confidence, is_anomaly
            
        except Exception as e:
            return 100.0, False
            
    def auto_tune_gains(self, current_Kp, current_Ki, current_Kd, is_anomaly, prediction_error, state_variance):
        """ Upgraded Smart Adaptive Heuristic """
        if is_anomaly:
            new_Kp = current_Kp * 0.9
            new_Kd = current_Kd * 1.2
            return max(100.0, new_Kp), current_Ki, min(1000.0, new_Kd)
            
        elif abs(prediction_error) > 0.005: 
            # Prediction slipping, steepen derivative handling
            return current_Kp, current_Ki, min(1000.0, current_Kd * 1.1)
            
        elif state_variance > 0.0005:
            # Steady state variance slipping
            return max(100.0, current_Kp * 0.98), min(200.0, current_Ki * 1.05), current_Kd
            
        else:
            # Stable, ease off stiffness
            return min(3000.0, current_Kp * 1.01), current_Ki, current_Kd

    def stop(self):
        self.running = False
        self.train_thread.join(timeout=2.0)
