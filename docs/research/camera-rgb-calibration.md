# Research: camera-assisted RGB colour matching

_Status: investigation only, not implemented. Last updated 3 December 2026._

## Goal

Match all RGB parts automatically by looking at them through a webcam or phone camera, instead of the guided eye test.

## Idea

The goal is *relative* matching: every part should look the same as the others, not "true" white. That avoids most camera colour problems, because every part goes through the same camera processing.

1. Light one part at a time in white (everything else off), so each glow in the image belongs to a known part.
2. Capture each frame with the camera's exposure and white balance locked.
3. Measure each part's average colour in a linear colour space, ignoring clipped pixels.
4. Compute corrections that move every part towards the reference part's colour ratio.
5. Apply them, capture again, and repeat 2-3 times.
6. Ask the user to confirm by eye; offer the eye test for fine adjustment.

## Known problems

| Problem | Effect | Possible mitigation |
|---|---|---|
| Automatic white balance and exposure | Colour shifts between frames | Lock exposure and white balance (supported by some webcams via DirectShow/Media Foundation); capture all parts in a single frame where possible |
| Sensor saturation | Bright LEDs read as pure white | Use the lowest brightness that still gives a reading; reject clipped pixels |
| Non-linear processing (gamma, tone mapping, "beauty" filters) | Wrong ratios | Convert to linear RGB; prefer webcams over phones; warn about phone processing |
| Ambient light and reflections | Contaminated readings | Dark room; subtract a frame with all LEDs off |
| Diffusers and viewing angle | The camera sees something different from the user | Keep the camera near the user's eye position |
| Camera colour response vs human perception | Matched for the camera, slightly off for eyes | Finish with a quick eye-test check |

## Privacy

Any implementation must process frames locally, never store or upload images, and use the camera only during calibration with a visible indicator.

## Next steps

1. Prototype with OpenCV on a webcam: measure the repeatability of readings with exposure locked.
2. Compare camera-derived corrections against eye-test corrections on several PCs.
3. Decide whether accuracy justifies the added complexity and dependency size (OpenCV adds about 50-80 MB).
