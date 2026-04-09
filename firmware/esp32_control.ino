#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <ArduinoOTA.h>

// --- Configuration ---
const char* ssid = "YOUR_WIFI_SSID";
const char* password = "YOUR_WIFI_PWD";
const char* mqtt_server = "broker.hivemq.com";

const int PWM_PIN = 25;
const int HALL_PIN = 34;
const int SHARP_PIN = 35;
const int LED_GREEN = 2;
const int LED_YELLOW = 4;
const int LED_RED = 5;
const int KILL_SWITCH_PIN = 15;

// Physics / Maths
const float MASS = 0.050; 
const float GRAVITY = 9.81;
const float K_MAG = 0.15;
const float I_MAX = 2.5; 
const float EPSILON = 0.005;
const float DRAG_COEF = 0.02;

// --- Globals ---
WiFiClient espClient;
PubSubClient mqtt(espClient);
Adafruit_MPU6050 mpu;

volatile bool emergency_stop_flag = false;

// Shared State Structure (Queued from Core 1 to Core 0)
struct TelemetryFrame {
    float pos_m, pos_k, vel_k, pwm_total;
    float sp, err, ierr, kp, ki, kd;
    float innov, nis, p00, p11;
};
QueueHandle_t telemetryQueue;

// Control Parameters (Protected by Mutex)
SemaphoreHandle_t controlMutex;
float param_sp = 0.05;
float param_kp = 15.0, param_ki = 0.5, param_kd = 5.0;
String active_mode = "manual";

// --- EKF State (Core 1 only) ---
float x[2] = {0.1, 0.0}; // pos, vel
float P[2][2] = {{0.1, 0.0}, {0.0, 0.1}};
float Q[2][2] = {{1e-4, 0}, {0, 1e-3}};
float R = 9e-6;
float integral_err = 0.0;
float prev_err = 0.0;

// Interrupt
void IRAM_ATTR emergencyStop_ISR() {
    emergency_stop_flag = true;
    ledcWrite(0, 0); // Immediately kill PWM
}

// Matrices Multiplication (2x2 @ 2x2)
void matMul2x2(float A[2][2], float B[2][2], float C[2][2]) {
    for(int i=0; i<2; i++)
        for(int j=0; j<2; j++)
            C[i][j] = A[i][0]*B[0][j] + A[i][1]*B[1][j];
}

void SensorControlTask(void *pvParameters) {
    TickType_t xLastWakeTime = xTaskGetTickCount();
    const TickType_t xFrequency = pdMS_TO_TICKS(10); // 100Hz

    while (true) {
        vTaskDelayUntil(&xLastWakeTime, xFrequency);

        if(emergency_stop_flag) {
            digitalWrite(LED_RED, HIGH);
            continue; // Halted
        }

        // 1. Read Sensors
        int raw_hall = 0;
        for(int i=0; i<16; i++) raw_hall += analogRead(HALL_PIN);
        raw_hall /= 16;
        float pos_meas = 0.15 - (raw_hall / 4095.0) * 0.15; // Simplified map
        
        // Take lock to read params
        float sp, kp, ki, kd;
        xSemaphoreTake(controlMutex, portMAX_DELAY);
        sp = param_sp; kp = param_kp; ki = param_ki; kd = param_kd;
        xSemaphoreGive(controlMutex);

        // 2. EKF Predict
        float dt = 0.01;
        float pwm_val = ledcRead(0) / 4095.0;
        float pos = x[0], vel = x[1];
        
        float fg = MASS * GRAVITY;
        float I_coil = pwm_val * I_MAX;
        float fm = (K_MAG * I_coil) / (pos*pos + EPSILON);
        float accel = (fg - fm - DRAG_COEF * vel) / MASS;

        x[0] += vel * dt;
        x[1] += accel * dt;

        float df2_dx = (2.0 * K_MAG * I_coil * pos) / (MASS * pow(pos*pos + EPSILON, 2));
        float df2_dv = -DRAG_COEF / MASS;

        float F[2][2] = {{1.0, dt}, {df2_dx * dt, 1.0 + df2_dv * dt}};
        float P_temp[2][2];
        float F_T[2][2] = {{F[0][0], F[1][0]}, {F[0][1], F[1][1]}};
        matMul2x2(F, P, P_temp);
        matMul2x2(P_temp, F_T, P);
        P[0][0] += Q[0][0]; P[1][1] += Q[1][1];

        // 3. EKF Update (H = [1, 0])
        float innov = pos_meas - x[0];
        float S = P[0][0] + R;
        float K[2] = {P[0][0] / S, P[1][0] / S};

        x[0] += K[0] * innov;
        x[1] += K[1] * innov;

        float nis = (innov * innov) / S;

        // P = (I - KH)P(I - KH)' + KRK' (Joseph Form 2x2 hardcoded for speed)
        float ikh_00 = 1.0 - K[0], ikh_01 = 0.0;
        float ikh_10 = -K[1], ikh_11 = 1.0;
        float P_new00 = ikh_00*ikh_00*P[0][0] + ikh_00*ikh_01*P[1][0] + ikh_01*ikh_00*P[0][1] + ikh_01*ikh_01*P[1][1] + K[0]*R*K[0];
        float P_new11 = ikh_10*ikh_10*P[0][0] + ikh_10*ikh_11*P[1][0] + ikh_11*ikh_10*P[0][1] + ikh_11*ikh_11*P[1][1] + K[1]*R*K[1];
        P[0][0] = P_new00; P[1][1] = P_new11; // simplified diagonal
        P[0][1] = P[1][0] = 0.0; 

        // 4. Control
        float err = sp - x[0];
        float iff = sqrt((MASS * GRAVITY * (sp*sp + EPSILON)) / K_MAG);
        float pwm_ff = min(1.0f, max(0.0f, iff / I_MAX));

        float p_term = kp * err;
        float d_term = kd * (-x[1]); // negative velocity

        float pwm_raw = pwm_ff + p_term + (ki * integral_err) + d_term;
        float pwm_out = constrain(pwm_raw, 0.0, 0.95);

        if(pwm_raw == pwm_out) integral_err += err * dt; // anti-windup
        integral_err = constrain(integral_err, -2.0, 2.0);
        
        uint32_t duty = (uint32_t)(pwm_out * 4095.0);
        ledcWrite(0, duty);

        // 5. Send to Queue
        TelemetryFrame frame = {
            pos_meas, x[0], x[1], pwm_out,
            sp, err, integral_err, kp, ki, kd,
            innov, nis, P[0][0], P[1][1]
        };
        xQueueOverwrite(telemetryQueue, &frame);
    }
}

void MQTTCommTask(void *pvParameters) {
    int tick_count = 0;
    while(true) {
        if (!mqtt.connected()) {
            Serial.println("MQTT Reconnecting...");
            String cid = "QMIS_ESP32_" + String((uint32_t)ESP.getEfuseMac(), HEX);
            if (mqtt.connect(cid.c_str())) {
                mqtt.subscribe("/qmis/control");
                mqtt.subscribe("/qmis/command");
                mqtt.subscribe("/qmis/tuning");
            } else {
                vTaskDelay(pdMS_TO_TICKS(5000));
                continue;
            }
        }
        mqtt.loop();

        TelemetryFrame frame;
        if(xQueueReceive(telemetryQueue, &frame, 0) == pdTRUE) {
            tick_count++;
            if (tick_count % 4 == 0) { // 100Hz / 4 = 25Hz Publish
                String json = "{\"pos_m\":"+String(frame.pos_m,4) + 
                             ",\"pos_k\":"+String(frame.pos_k,4) +
                             ",\"vel_k\":"+String(frame.vel_k,4) +
                             ",\"pwm\":"+String(frame.pwm_total,4) +
                             ",\"sp\":"+String(frame.sp,4) +
                             ",\"err\":"+String(frame.err,4) +
                             ",\"ierr\":"+String(frame.ierr,4) +
                             ",\"innov\":"+String(frame.innov,4) +
                             ",\"nis\":"+String(frame.nis,4) +
                             ",\"p00\":"+String(frame.p00,6) + "}";
                             
                mqtt.publish("/qmis/telemetry", json.c_str());
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

void mqttCallback(char* topic, byte* payload, unsigned int length) {
    // Basic JSON extraction (Normally use ArduinoJson)
    String p = "";
    for(int i=0; i<length; i++) p += (char)payload[i];
    
    // Simplistic assignment for blueprint
    xSemaphoreTake(controlMutex, portMAX_DELAY);
    if(p.indexOf("\"sp\":") > 0) param_sp = p.substring(p.indexOf("\"sp\":")+5, p.indexOf(",", p.indexOf("\"sp\":"))).toFloat();
    // (Parse Kp, Ki, Kd similarly...)
    xSemaphoreGive(controlMutex);
}

void setup() {
    Serial.begin(115200);
    
    pinMode(LED_GREEN, OUTPUT); pinMode(LED_YELLOW, OUTPUT); pinMode(LED_RED, OUTPUT);
    pinMode(KILL_SWITCH_PIN, INPUT_PULLUP);
    attachInterrupt(digitalPinToInterrupt(KILL_SWITCH_PIN), emergencyStop_ISR, FALLING);
    
    ledcSetup(0, 5000, 12); // PWM Channel 0, 5kHz, 12-bit
    ledcAttachPin(PWM_PIN, 0);

    WiFi.begin(ssid, password);
    while (WiFi.status() != WL_CONNECTED) delay(500);
    
    mqtt.setServer(mqtt_server, 1883);
    mqtt.setCallback(mqttCallback);

    controlMutex = xSemaphoreCreateMutex();
    telemetryQueue = xQueueCreate(1, sizeof(TelemetryFrame));

    xTaskCreatePinnedToCore(SensorControlTask, "SensorTask", 4096, NULL, 10, NULL, 1);
    xTaskCreatePinnedToCore(MQTTCommTask, "MQTTTask", 8192, NULL, 5, NULL, 0);
}

void loop() { vTaskDelete(NULL); } 
