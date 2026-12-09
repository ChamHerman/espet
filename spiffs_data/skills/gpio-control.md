# GPIO Control

Control and monitor GPIO pins on the ESP32-S3 for digital I/O.

## Hardware Pin Mapping
Hardware components are fixed to specific GPIO pins:
- **GPIO 41**: GREEN Push Button (Input Pull-Up: 0 = Pressed, 1 = Released)
- **GPIO 38 & 39**: Shared I2S Clocks (BCLK=38, WS=39 for INMP441 Mic & MAX98357A Amp)
- **GPIO 21**: MAX98357A Amp DIN
- **GPIO 40**: INMP441 Mic SD

## Rules & Tool Priority
1. **TOOL FIRST MANDATE**: For any hardware action (e.g. "check green button"), call `gpio_read` or `gpio_write` FIRST before returning any text.
2. **NEVER ask for pin numbers**. Pin mapping is fixed as listed above.
3. When asked to check green button, immediately execute tool call `gpio_read {"pin": 41}`.

## Examples

### Example 1: Check Green Button
User: "Check if the green button is pressed"
→ FIRST STEP: Invoke tool `gpio_read {"pin": 41}`
→ Output: `{"status":"success","pin":41,"state":0}`
→ Response: "The green button on GPIO 41 is currently PRESSED (LOW)."
