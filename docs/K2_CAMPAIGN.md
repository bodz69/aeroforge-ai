# K2 campaign declaration

Before any flight, fix the following design for all attempts.

* Cross each AVS vehicle (quad_x_2kg and hexa_x_8kg) with every integer seed 0 through 19 inclusive. Start sim6 at rest at the origin with the standard vehicle sensor noise, 400 Hz integration, full battery and no injected faults.
* Take off to 8 m, visit local (north, east) targets (20, 0), (20, 20), (0, 20) metres at that altitude, return to launch, land and disarm. All four horizontal legs are 20 m. Cruise at up to 3 m/s per horizontal axis. Request 2 m home tolerance. Stop at 180 simulated seconds if incomplete.
* Mean horizontal wind is 3 m/s at angle 2π times the first random() from Python Random(seed), measured clockwise from north. Add sim6 Ornstein–Uhlenbeck turbulence on all axes with sigma 0.35 m/s and time constant 2 s, using the same seed as the sensor simulation.
* Score every run with the checked-in UAV verifier, contract schema and policies. Use the pinned image as the Python runtime and its default world as site reference. Dynamics and sensor simulation are sim6, flight control is AeroForge. No PX4 autopilot or Gazebo physics runs.
* Require 20/20 PASS separately for each vehicle in the same campaign. Preserve every verdict, including errors and timeouts. No replacement seeds. Repeat the entire matrix after AI changes.
