# knowUR.STARS — QA Evaluation & Bug Fix Log

This document records real-world computer vision, UX, and engineering failure modes uncovered during manual and live-camera testing of **knowUR.STARS**, alongside their root causes, fixes, and automated regression tests.

Curated image fixtures live in [`tests/fixtures/regression_cases/`](fixtures/regression_cases/) and are executed directly by [`tests/test_regression_fixtures.py`](test_regression_fixtures.py).

---

## 1. Textured Beige Wall with Hand-Drawn Dots Falsely Identified as Orion (`Ori`)
* **Fixture:** [`01_wall_drawing_orion_false_positive.jpg`](fixtures/regression_cases/01_wall_drawing_orion_false_positive.jpg)
* **What happened during manual test:** Uploading a close-up photo of a beige plaster wall containing ~6 dark ink dots produced a quality score of `68.7 / 100`, `91%` star detection confidence, `84%` constellation confidence, and falsely labeled the wall as **Orion (Ori)**.
* **Root cause:**
  1. Neither `assess_image_quality()` nor `identify_observation_constellation()` validated whether the frame actually had night-sky radiometry (mean background luminance and dark-sky fraction).
  2. High-frequency plaster texture created bright/dark contrast bumps above local median smoothing, which formed 2D triangles matching Orion's belt/shoulders.
* **Fix:**
  * Implemented `is_night_sky_image()` in `backend/services/quality_assessment.py` and mirrored the `is_not_night_sky` gate in `assess_image_quality()`.
  * Enforced the night-sky check in `/api/constellations/identify/{observation_id}` and `/api/stars/detect/{observation_id}`, setting status `rejected_non_sky` and blocking plate solving in `frontend/js/upload.js`.
* **Automated tests:** `test_quality_assessment_rejects_bright_textured_non_sky_wall`, `test_non_sky_wall_photo_rejected_from_identification`, and `test_wall_drawing_fixture_never_identifies_stars_or_constellations`.

---

## 2. Empty Twilight Sky & Dark Building Rooftop Detected `191` Stars & `Andromeda (And)`
* **Coverage:** `test_empty_twilight_building_horizon_rejects_false_stars_and_insufficient_quality` and `test_collinear_horizon_knots_do_not_match_constellation`.
* **What happened during live-camera capture:** Pointing the camera at an empty twilight sky above a dark rooftop silhouette reported `191 stars detected · 0 unique catalogue matches` while drawing **Andromeda (And)** stick lines along the building parapet.
* **Root causes:**
  1. **Silhouette blur dip:** A 45 px smoothed background dipped across the sharp sky/building boundary, making empty twilight sky just above the rooftop artificially positive (`gray - bg > 0`).
  2. **Global MAD underestimation:** Smooth twilight sky suppressed global noise $\sigma$, letting rough concrete/JPEG noise along the building pass SNR checks.
  3. **Collinear chain match:** `pattern_matching.py` checked only `max(span_x, span_y)`, allowing dots along a horizontal parapet to match Andromeda's shallow chain (`s2/s1 ≈ 0.171`).
  4. **Early return in plate annotation:** `annotate_detected_stars_with_plate()` returned before locking `confirmed_name` when `catalogue_stars` was empty, creating `0 unique catalogue matches` alongside an identified constellation.
* **Fix:**
  * Added shared `compute_gradient_fields()`, `compute_structural_edge_mask()`, and `is_isolated_point_source()` in `backend/services/image_processing.py` (used by both `star_detection.py` and `quality_assessment.py`) enforcing raw local-annulus prominence (`core_peak - ring_p75`), local annulus MAD SNR, 4-quadrant step-edge symmetry, 8-sector compass falloff, and Sobel structure-tensor isotropy.
  * Added SVD minor-to-major singular value aspect ratio filtering (`sv_m[1] / sv_m[0] >= 0.08`) in `backend/services/pattern_matching.py`.
  * Reordered `annotate_detected_stars_with_plate()` in `backend/services/plate_solver.py` so locked constellation pattern stars always retain their identifiers.
  * Updated `live_processing.py`, `camera-monitor.js`, and `star-overlay.js` to explicitly show **No Stars Detected** when `< 3` isolated peaks exist and suppress unverified constellation overlays.
* **Automated tests:** `test_empty_twilight_building_horizon_rejects_false_stars_and_insufficient_quality` and `test_collinear_horizon_knots_do_not_match_constellation`.

---

## 3. Non-Sky Dark Text UI, Indoor Shelves/LEDs, and Foliage Silhouettes
* **Coverage:** `test_non_sky_text_foliage_and_indoor_scenes_never_match_stars_or_constellations`.
* **What happened during adversarial stress testing:** Dark scenes containing white UI text, indoor LEDs on a shelf, or bright sky gaps poking through tree leaves previously passed basic darkness checks and triggered false `Cen`, `Cru`, and `Aur` matches.
* **Fix:**
  * Added connected-component structural contour analysis (`compute_structural_edge_mask()` rejecting `long_edge_fraction > 0.050` after noise smoothing) and tightened `bg_median <= 0.38` in `is_night_sky_image()`.
  * Raised the constellation confirmation threshold to `constellation_match_confidence >= 0.50` in `constellation_identification.py` and omitted `primary_match` / `plate_solution` when `identified=False`.
* **Automated tests:** `test_non_sky_text_foliage_and_indoor_scenes_never_match_stars_or_constellations`.

---

## 4. Reference Positive Control (`Ori`, `UMa`, `Cas`, `Cyg`)
* **Purpose:** Ensures all hardened non-sky filters leave authentic starry night fields (including real wide-field Ursa Major photographs with horizon foregrounds) intact with accurate sub-pixel centroiding and `FOV` / `RA, Dec` plate solving.
* **Automated tests:** `test_constellation_identification_under_arbitrary_fov_and_rotation`.

---

## 5. Additional Full-Stack Verification Highlights
* **Mobile Portrait & Landscape 3D Globe:** Dedicated `.sky-globe-stage` spacer for portrait (`<= 860px`) and compact 2-column landscape cockpit (`max-height: 540px`) paired with live DOM measurement + `ResizeObserver` in `frontend/js/home-canvas.js`.
* **Auth & Security:** Per-observer JWT validation (`HS256`), bcrypt password hashing without 72-byte truncation, password strength rules (`UserRegisterRequest`, `UserProfileUpdateRequest`, `ResetPasswordRequest`), email-only password reset token delivery, IDOR protections on observations/guest cookies, and privacy-redacted share links verified in `tests/test_security_and_flows.py` and `tests/test_share_privacy.py`.
