# Hardware Setup

## Pin Connections (ESP32)
Ensure proper voltage stepping as ESP32 GPIOs operate at 3.3V logic.

| Component      | ESP32 Pin      | Description                    |
|----------------|----------------|--------------------------------|
| MPU6050 SDA    | GPIO 21        | I2C Data                       |
| MPU6050 SCL    | GPIO 22        | I2C Clock                      |
| Hall Sensor    | GPIO 34 (ADC)  | Analog Read (Electromagnet gap)|
| PWM Output     | GPIO 25        | Gate control to MOSFET         |
| Kill Switch    | GPIO 15        | Hardware Interrupt (Active Low)|
| LED Array      | GPIO 2, 4, 5   | Status Indicators              |

## Electromagnet Circuit
1. **MOSFET**: Use a logic-level N-Channel MOSFET (e.g., IRLZ44N) capable of handling 3A+ continuous.
2. **Flyback Diode**: **CRITICAL**. Place a Schottky diode (e.g., 1N5822) parallel to the electromagnet coil to prevent back-EMF destruction of the MOSFET.
3. **Power Supply**: Dedicated 12V 5A DC supply for the electromagnet, isolated structurally from the ESP32 logic power.
