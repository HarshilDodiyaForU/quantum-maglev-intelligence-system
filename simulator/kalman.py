"""
Kalman Filter Module for Sensor Fusion.

Implements an Extended Kalman Filter to estimate position and velocity of the 
levitating payload by fusing noisy Hall Effect sensor data with physical kinematics.
"""
import numpy as np

class AntigravityKalmanFilter:
    def __init__(self, dt, process_noise_std=0.01, meas_noise_std=0.005):
        self.dt = dt
        
        # State vector: [position, velocity]
        self.x = np.array([[0.1], [0.0]])
        
        # State transition matrix
        self.F = np.array([
            [1.0, dt],
            [0.0, 1.0]
        ])
        
        # Control input matrix (control input u is acceleration)
        self.B = np.array([
            [0.5 * dt**2],
            [dt]
        ])
        
        # Measurement matrix (we only measure position)
        self.H = np.array([[1.0, 0.0]])
        
        # Covariance matrix
        self.P = np.eye(2) * 0.1
        
        # Process noise covariance Q
        # Assumes acceleration noise
        q = process_noise_std**2
        self.Q = np.array([
            [0.25 * dt**4, 0.5 * dt**3],
            [0.5 * dt**3, dt**2]
        ]) * q
        
        # Measurement noise covariance R
        self.R = np.array([[meas_noise_std**2]])
        
        # Metrics
        self.innovation = 0.0

    def predict(self, accel_input):
        """ predict the next state using the kinematic model and known acceleration """
        u = np.array([[accel_input]])
        
        # x = Fx + Bu
        self.x = np.dot(self.F, self.x) + np.dot(self.B, u)
        
        # P = FPF^T + Q
        self.P = np.dot(np.dot(self.F, self.P), self.F.T) + self.Q
        
        return self.x

    def update(self, measured_y):
        """ update state with noisy sensor measurement """
        z = np.array([[measured_y]])
        
        # Innovation y = z - Hx
        y = z - np.dot(self.H, self.x)
        self.innovation = y[0, 0]
        
        # Innovation covariance S = HPH^T + R
        S = np.dot(np.dot(self.H, self.P), self.H.T) + self.R
        
        # Kalman Gain K = PH^TS^-1
        K = np.dot(np.dot(self.P, self.H.T), np.linalg.inv(S))
        
        # Update state x = x + Ky
        self.x = self.x + np.dot(K, y)
        
        # Update covariance P = (I - KH)P
        I = np.eye(self.P.shape[0])
        self.P = np.dot(I - np.dot(K, self.H), self.P)
        
        return self.x

    def get_state(self):
        return self.x[0, 0], self.x[1, 0]
