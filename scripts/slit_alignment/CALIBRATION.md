# HSAT Calibration Procedure

The slit-alignment workflow's accuracy is bounded by the constants in
`etc/slit_alignment_calibration.toml`. This document walks an operator through
deriving each block from sky data on a calibration night. Two kinds of
fields are useful: a moderately rich open cluster (for plate scale) and a
single bright star anywhere on the sky (for the CoR + sign-convention
checks).

Re-run this whole procedure whenever the optics, detector mount, or rotator
mechanics change.

## 1. Plate scale — `[detector] plate_scale_arcsec_per_pix`

A frame of an open cluster gives ≥ 6 well-isolated unsaturated stars in a
single exposure. Cross-match against Gaia DR3 within a few arcminutes of
the field centre and take the median of pairwise (sky separation) /
(pixel separation).

Single-shot astropy snippet (no script needed):

```python
import numpy as np
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.stats import sigma_clipped_stats
from astropy.table import Table
from astroquery.gaia import Gaia
from photutils.detection import DAOStarFinder

data = fits.getdata("openclu.fits").astype(float)
hdr = fits.getheader("openclu.fits")
_, median, std = sigma_clipped_stats(data, sigma=3.0)
finder = DAOStarFinder(fwhm=3.0, threshold=10.0 * std)
sources = finder(data - median)
sources.sort("flux", reverse=True)
sources = sources[:12]  # top 12 detections

# Field centre from the FITS pointing (or RA/Dec headers); refine to taste.
centre = SkyCoord(ra=float(hdr["RA"]), dec=float(hdr["DEC"]), unit="deg")
gaia = Gaia.cone_search_async(centre, radius="3 arcmin", verbose=False).get_results()
# Cross-match nearest Gaia neighbour to each detection by sky-coord — left as
# an exercise; once matched, compute pairwise sky-sep / pixel-sep.
```

Compute the median ratio and update:

```toml
[detector]
plate_scale_arcsec_per_pix = 0.4351   # measured value
saturate_default = 60000.0            # leave unless the detector changes
```

Sanity check: the resulting plate scale should agree with the
optical-design number (Henrietta nominal ≈ 0.435 ″/px) to within ~1 %.

## 2. Center of rotation — `[center_of_rotation]`

Run the dedicated script (`calibrate_cor.py`):

```sh
python scripts/slit_alignment/calibrate_cor.py F0.fits F90.fits F180.fits F270.fits
```

The script detects the brightest star in each frame (DAOStarFinder),
fits the circle through the four positions, and prints a TOML snippet:

```toml
[center_of_rotation]
x_c = 1024.7
y_c = 1018.3
```

The script also emits the per-point radius residuals; if the max exceeds
0.5 px it prints a warning. Common causes:

- The four exposures aren't all of the same field (telescope drifted or
  the rotator moved off-axis between shots).
- A different star was the brightest in one of the four frames; pin
  the matching star explicitly via DS9 if needed.
- The rotator angles were not exactly 0/90/180/270 (off by a few degrees
  is fine; the fit is robust to that).

## 3. Per-slit traces — `[slits."<name>"]`

For each slit, take a high-S/N continuum lamp through it. The slit is
visible as an extended dark band (or bright band, depending on lamp
geometry); fit the band centerline per row to a small set of edge points,
then fit a line `y = y0_pix + m_slope · (x − x_ref_pix)` to the
centerline.

A practical workflow:

1. Open the lamp frame in DS9.
2. Use the `imexam` line tool to step the cursor along the slit and
   record (x, y) along the centerline.
3. Pick `x_ref_pix = 1024` (roughly mid-detector) and fit `y(x)` via
   `numpy.polyfit(x, y, 1)`. The intercept at `x_ref_pix` is `y0_pix` and
   the slope is `m_slope`.
4. Measure `half_width_pix` from a row near `x_ref_pix` (typically a few
   pixels for narrow slits; up to ~17 for the 15″ wing slit).
5. `theta_slit_deg = math.degrees(math.atan(m_slope))` — the slit's
   small tilt relative to detector +x.

Update the TOML:

```toml
[slits."10\""]
theta_slit_deg = 0.091
y0_pix         = 1019.8
m_slope        = 0.00010
x_ref_pix      = 1024.0
half_width_pix = 11.50
```

Repeat for every slit the operating program needs (`2"`, `10"`, `20"`,
`10"+wings`, `20"+wings`, `15"+wings`, `1" Pinholes`).

## 4. Sign-convention bring-up — `[sign_conventions]`

Start with all four ±1 constants set to +1 and `ra_to_ha_sign = -1`
(mathematically motivated since HA = LST − RA).

Run a single alignment on a known visual binary (≥ 5 ″ separation,
unsaturated). After step 6 commits its (Δx, Δy, Δθ) correction, the
residuals reported in step 7 should be ≤ 1 px on every constrained
quantity. If a residual blows up in one axis:

| Symptom | Constant to flip |
|--------|------------------|
| Step 1 Δα·cosδ pushes A *away* from CoR east-west | `dx_east_sign` |
| Step 1 ΔDec pushes A *away* from CoR north-south | `dy_north_sign` |
| Step 1 telescope moves opposite the commanded direction | `ra_to_ha_sign` |
| Step 2 rotator overshoots / undershoots in opposite sense | `rotator_sign` |

Flip one constant at a time and re-run. Three iterations maximum (16
combinations exist, but in practice only one or two flips are needed).
Once the residuals shrink monotonically, lock the constants.

The synthetic-truth fixture in `tests/chimera_swope/data/slit_alignment/`
records the basis the math leaves were tested against; the on-sky
constants need not match those — they only need to be self-consistent
with the live optics + TCS + rotator.

## 5. End-to-end acceptance

After all four blocks are filled, the HSAT plan's §8 acceptance criterion
is the gate: place A within 1 px of the requested column X_T and both
A and B within 1 px of the chosen slit's centerline, repeatable across
N consecutive trials covering varied airmass and PA. The orchestrator
writes a timestamped log of every measurement, command, fit, and
operator decision; archive that log alongside the FITS frames so a
session is reconstructable offline.
