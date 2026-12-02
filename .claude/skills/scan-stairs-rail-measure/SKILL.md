---
name: scan-stairs-rail-measure
description: Measure stair flights and handrails from the LiDAR scan with the voxwand viewer's read-only stairs and rail tools. Use for "measure the stairs", "handrail length", "rise and run", "post spacing", "railing from the scan".
---

# Measure stairs and handrails from the scan

## Rules
- Read-only. Do not restart voxwand-viewer-* user services. Do not touch ~/.cache/proextract-viewer, ~/LidarScans or ~/.cache/bazel*.
- Use project id 934ccf9e6946640c (scan-20260515121642, drift-corrected). Do not use -preclosepass, -predrift (doubled stairs), -filtered-a/-b, -rowmap-poses, -photo-mesh, house-photo-model, house-photo-corrected or scan-20260515121233.
- Put no address, parcel or photos in any git repo or shared export. The photo model is local-only.
- Label every result "from LiDAR scan 2026-05-15, uncalibrated". Keep it apart from taped values.

## Calls (GET, JSON; server http://localhost:47653)
- Stairs: /p/934ccf9e6946640c/api/stairs?path=x,y,z;x,y,z&half_width=0.3
- Rail: /p/934ccf9e6946640c/api/rail?path=x,y,z;x,y,z
- Coordinates are frame G, metres, z up. Unknown parameters return 400.
- Stairs reply (verified 2026-12-02): verdict (ok/warning/refused), reasons[{code,message}], riser_count, rises[{m,pm}], runs[{m,pm}], total_rise, total_run, slope{deg,percent}, beyond_above/below, nosings, profile, notes. A refused reply has no numbers (code double_surface = scan shows the flight twice).
- Rail reply: verdict, reasons, length, horizontal, rise, slope, pieces, filled_share, points. Refusal codes seen: ragged, off_taps, stray_tap.
- The path must be tapped on the rail itself. Blind taps from point-cloud guesses were refused three times, so tap in the viewer UI.

## Method
0. Tap points from the cloud: read resolve_result_colored.ply (binary, float x y z + uchar rgb) read-only, rotate by manifest frame.w_to_g quat [x,y,z,w] to get frame G (verified: stairs land at z 1.5 to 5.2). Cache the array in the scratchpad.
1. Find tap points along each flight and rail (viewer UI stairs and rail tools, or the bundle's cloud files).
2. Call the tool per flight and per rail run.
3. Report the verdict and the not-seen fraction with every length.

## Output
Table: flight, rise, run, step count, rail length along path, horizontal length, slope, not-seen %, verdict.
Then: "from LiDAR scan 2026-05-15, uncalibrated". Post spacing and post material need a tape or a photo; LiDAR cannot give material.

## Pitfalls
- Tools are unverified against a tape. Scale uncertainty is unquantified.
- Trees, wires and thin posts are sparse or occluded, so expect high not-seen fractions on rails.
- Drift (doubled stairs) can recur on new scans: check the step count against the photo.
