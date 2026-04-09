# Data Flow Architecture

The system treats data inherently as streams, traversing through domains.

1. **Hardware Ingestion**: Hall effect ADC -> Microcontroller Core 1.
2. **Real-time Processing**: Core 1 calculates PWM duty -> pushes telemetry struct to Queue.
3. **Transmission**: Core 0 depletes Queue -> marshals to JSON -> MQTT Broker (`/qmis/telemetry`).
4. **Subscription**: Python Digital Twin and React Dashboard ingest via asynchronous MQTT clients.
5. **Machine Learning Bus**: Digital Twin derives abstract features -> Isolation Forest -> MQTT Control Override Topic.
6. **Storage**: Data Logger parses structured dictates to CSV for offline analysis.
