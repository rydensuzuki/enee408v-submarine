# Continuous USB motor controls

## First setup: upload the updated firmware

The continuous controls require the updated **motor_test** firmware. Keep motor PSU off, close the GUI connection and Serial Monitor, then Build and Upload motor_test in PlatformIO. This firmware retains the old timed MOTOR/AXIS/MIX commands and adds continuous SET commands with a 1-second firmware heartbeat timeout. The source effort ceiling is ±0.50.

Double-click **Motor Controls.command** in School → ENEE408v → submarine-code. It opens the controls in your Mac browser. Select the ESP32 USB port, close other serial tools, and click Connect. Wait for Ready · stopped, confirm the test setup, and check the reported PWM range. Old firmware is detected and continuous buttons remain disabled until you upload the update. Opening USB may reset the ESP32. Nothing runs automatically on connect or reconnect.

## Manual controls

The five motors are HL (horizontal left), HR (horizontal right), VL (vertical left), VR (vertical right), and LAT (lateral). Signed sliders and number fields use PWM percentages: +30% corresponds to effort +0.30, −30% to −0.30. Zero stops that motor. These are PWM targets, not measured motor speed or thrust.

- Move a slider or type a value, then **Apply HL** (or the corresponding motor). It runs continuously until stopped; other motors retain their last acknowledged targets.
- **Stop HL** stops just HL while leaving other commanded motors running. It ramps down; use STOP ALL for an immediate firmware output stop.
- **Apply all five values** sends the five displayed slider values together.
- **Copy to five** copies the All motors slider into the individual controls without sending a command.
- **Set all sliders to zero** edits the controls only; press Apply All or STOP ALL to stop physical outputs.
- Slider edits do not affect running outputs until Apply. Last commanded shows firmware-acknowledged targets, not measured speed.
- Direction changes ramp through zero with the existing 150 ms reverse pause. The GUI arms automatically for the first command after a stop, but only after the user clicks Apply.

## Mixer buttons

Choose Mixer effort, then a positive or negative axis button. Each button replaces ALL prior manual/mixer motor targets. Opposite sign reverses the movement. Only one axis preset is applied at a time; this GUI does not combine simultaneous axes.

| Axis | Positive motor targets |
|---|---|
| Surge | HL +, HR + |
| Sway | LAT + |
| Heave | VL +, VR + |
| Yaw | HL −, HR + |
| Roll | VL +, VR − |

Physical vehicle movement requires confirming mounting, geometry, and each motor's wiring polarity. Test every motor individually before connected multi-motor tests. Unwired motors have controls but no hardware feedback. Do not interpret an acknowledgement as proof of rotation.

## Stop, connection loss and quit

**STOP ALL** or Spacebar outside input fields requests immediate output stop and disarm. Keep the physical power disconnect accessible. Disconnect before uploads or other serial tools. Ctrl+C in the launcher terminal requests STOP and quits. Closing the browser page also requests STOP, but delivery is not guaranteed.

Two watchdogs cover live mode: the browser sends a heartbeat to the Mac app; if it is absent for 2 seconds, the app sends STOP and blocks further motion. The app sends firmware PING every 250 ms while live; the ESP32 stops and disarms if it receives no valid renewal for 1000 ms. It also waits for firmware replies and faults if confirmations are missing. Suspended tabs, Mac sleep, USB disconnection or crashed software can stop the motors. No automatic restart occurs. Reconnect and explicitly Apply to resume after a fault.

The firmware watchdog depends on the MCU running; it cannot remove power from a failed/stuck controller. Removing USB is not a guaranteed immediate physical stop.

## Current bench setup

L298N driver (not the planned DRI0041), one BM70: propeller removed, motor secured, 7.4 V supply and confirmed 0.5 A current limit. Use short observed runs initially; STOP ALL before inspecting. PWM does not limit current. Stop on current limiting, stall, reset or abnormal heating. BM70 maximum load current exceeds the L298N rating; loaded propeller/thrust/full-range testing belongs on the planned DRI0041 with verified wiring.

L298N: common ESP32/driver/supply-negative ground; 5V-EN regulator jumper installed; ENA jumper removed; driver 5 V terminal disconnected from ESP32; GPIO25 to ENA, 26 to IN1, 27 to IN2 for HL. Upload with PSU off. Never connect driver 5 V to ESP32 3.3 V or raise supply to 8.7 V to force starting.

## Logs and verification

Save log downloads up to 500 recent commands/replies. Heartbeat chatter is omitted; errors/timeouts are retained. Log measured current, voltage, physical rotation, temperature, and water conditions separately in Notion.

Verified using mocked serial/controller tests, actual firmware program tests with simulated GPIO/time, an ESP32 build, and browser control checks. Continuous physical operation and watchdog stopping still require bench testing after upload. Run `python3 tools/motor_gui/test_controller.py` and `python3 tools/run_tests.py` to repeat software tests.

## Serial protocol for troubleshooting

After ARM, `SET 0.30 0 0 0 0` runs HL continuously at +0.30. Ordering is HL HR VL VR LAT. Valid `PING` renews the 1000 ms lease; without renewal it stops/disarms. `STATUS` does not renew a lease. STOP/DISARM stop all immediately. An expired lease cannot be revived by PING. GUI capability is advertised by STATUS as `# CAP LIVE1 lease_ms=1000`. The GUI handles this protocol; users do not need to type it.

## The Submarine Shuffle

The Start Show button runs a finite choreography using only the connected/tested motors you select. HL is selected by default; check other motors only after their individual tests pass. Choose show PWM effort within the installed firmware limit (default 40%). With all five selected, 18 acts take roughly 50 seconds plus acknowledgement time:

1. Roll call: each motor forward, one at a time.
2. Moonwalk: each motor reverse, in opposite order.
3. Horizontal/vertical duets, yaw twist, roll seesaw, and diagonal waves (only if both required motors are selected).
4. Curtain call together, then final bow in reverse.

Each act runs for 2 seconds after command acknowledgement, requests Stop All, waits for stopped/disarmed status, then pauses 0.8 seconds. It runs once and finishes stopped/disarmed. Effort still ramps; commanded combinations are not measured vehicle motion. Keep propellers removed for bench tests, observe supply current, and stop if stalled or current-limited; multiple motors may exceed your current-limited bench supply's available current. Do not raise its limit to force a show to run.

Manual Apply/mixer controls are blocked during a show. Stop Show and STOP ALL cancel all remaining acts, including during pauses. Disconnect, board reset, command error, missing confirmation, browser heartbeat loss, or USB failure cancel it without automatic restart. The firmware heartbeat watchdog remains active during every act.

The show uses the existing continuous firmware; no additional upload is needed if LIVE1 is already installed. Restart the Mac launcher to load the GUI update. Preview the script without any serial connection using `python3 tools/motor_gui/show.py`; use `--motors HL HR --effort 0.30` to preview a subset. The preview never runs hardware. Software tests: `python3 tools/motor_gui/test_show.py`.

## Expanded bench PWM range

Source limit increased to ±50%. Rebuild/upload motor_test with PSU off; reconnect GUI and verify range −50% to +50%. Old firmware continues to enforce its own lower limit. Try one motor at 40%, 45%, then 50% in short observed runs; establish current and loaded supply voltage before pairs or all motors. GUI mixer/show effort defaults to 40%; individual sliders stay zero until edited and applied. Nothing runs on connect.

A shared PSU current limit applies to the whole powered setup, not each motor. Simultaneous motors may reach that limit and reduce voltage even when individual runs succeed. A slow displayed 0.1 A unloaded reading does not establish startup or underwater current. Watch the CC/current-limit indication and loaded voltage; PWM ceiling is not a current limit or certified hardware operating boundary. Keep 7.4 V for these checks; do not return to 8.7 V to force rotation. The driver current/thermal rating still governs loaded testing.
