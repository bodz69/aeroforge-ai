# WO28d — Gains for following a leg
Only edit src/aeroforge/core/fc/track.py. Add one more parameter at the end of track: gains: tuple[float, float] = (0.55, 0.95)
1. along_gain, side_gain = gains
2. Every 0.55 in the function becomes along_gain (three places, also in the case start == end).
3. Every 0.95 becomes side_gain (two places). Calls without the new parameter give the same numbers as before.
## Acceptance
- tests/selfbuild/test_wo28d.py and lint pass.
