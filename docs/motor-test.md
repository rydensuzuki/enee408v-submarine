# Motor test procedure

## Preparation

Record date, code revision, motor name, board model, pin-map revision, supply voltage and
fixture. Inspect wiring against wiring.md with battery disconnected. Secure the thruster
and keep people clear of the propeller. Use the manufacturer's appropriate water testing
conditions. Confirm physical power disconnect and fuse. Upload first, then power drivers.

## Individual channels

1. Confirm startup reports disarmed and motors remain stopped through reset.
2. Send STATUS, then ARM and MOTOR HL 0.15 1000.
3. Verify the requested channel alone responds and stops/disarms at the deadline.
4. Re-arm and repeat in reverse; verify STOP interrupts a longer pulse.
5. Repeat for HR, VL, VR, LAT. Disconnect motor power before changing wires.
6. If a motor will not start, increase in small steps within the 0.30 ceiling; record the
   threshold. Do not automatically raise limits without reviewing measured current.
7. Set inverted=true for a mounted motor whose positive direction opposes your convention.

Record requested effort, duration, observed direction, loaded voltage, current, starting
threshold, and unexpected movement. The pulse includes ramp-up; short pulses may never
reach the requested effort. STATUS during a pulse reports applied normalized effort.

## Stop and parser checks

- MOTOR without ARM must be rejected.
- MOTOR HL nan 1000, MOTOR HL 0.9 1000, and durations above 3000 must reject and disarm.
- A command with extra arguments must reject and disarm.
- Removing USB during a pulse must still stop at its original deadline.
- Reboot must never restore a previous command.
- Inspect reset output behavior with motor power disconnected before powered tests.

## Pairs, then mixing

Once physical signs are verified, AXIS SURGE should actuate the horizontal pair together;
YAW differentially. HEAVE actuates both vertical motors together; ROLL differentially.
SWAY actuates LAT only. Use low efforts with a stable fixture; axis signs are provisional
until verified on the mounted vehicle. MIX is for controlled combined tests after these
pass. There is no depth or orientation feedback in this firmware.

Pass means correct channel/direction, repeatable ramp/stop behavior, no unexpected boot
motion, acceptable measured current/heat, and recorded results. Software output is not
measured thrust, displacement, or speed. Define numerical acceptance criteria with the team.
