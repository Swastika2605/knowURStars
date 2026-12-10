"""Astronomical coordinate transformation and spherical geometry helpers."""

import math
from typing import Tuple


def angular_separation_deg(ra1_deg: float, dec1_deg: float, ra2_deg: float, dec2_deg: float) -> float:
    """Compute great-circle angular separation in degrees using the Vincenty formula."""
    ra1 = math.radians(ra1_deg)
    dec1 = math.radians(dec1_deg)
    ra2 = math.radians(ra2_deg)
    dec2 = math.radians(dec2_deg)

    dra = ra2 - ra1
    sin_dec1, cos_dec1 = math.sin(dec1), math.cos(dec1)
    sin_dec2, cos_dec2 = math.sin(dec2), math.cos(dec2)

    num = math.hypot(
        cos_dec2 * math.sin(dra),
        cos_dec1 * sin_dec2 - sin_dec1 * cos_dec2 * math.cos(dra),
    )
    den = sin_dec1 * sin_dec2 + cos_dec1 * cos_dec2 * math.cos(dra)
    return math.degrees(math.atan2(num, den))


def angular_separation_arcsec(
    ra1_deg: float, dec1_deg: float, ra2_deg: float, dec2_deg: float
) -> float:
    """Compute angular separation in arcseconds."""
    return angular_separation_deg(ra1_deg, dec1_deg, ra2_deg, dec2_deg) * 3600.0


def propagate_proper_motion(
    ra_deg: float,
    dec_deg: float,
    pmra_mas_yr: float | None,
    pmdec_mas_yr: float | None,
    from_epoch: float,
    to_epoch: float = 2000.0,
) -> Tuple[float, float]:
    """Propagate ICRS coordinates linearly from from_epoch to to_epoch.

    Note: pmra in Gaia/Hipparcos is mu_alpha * cos(delta) in mas/yr.
    Returns (ra_deg, dec_deg) normalized to [0, 360) and [-90, 90].
    """
    dt = to_epoch - from_epoch
    if dt == 0.0 or (pmra_mas_yr is None and pmdec_mas_yr is None):
        return ra_deg % 360.0, max(-90.0, min(90.0, dec_deg))

    pmra = pmra_mas_yr or 0.0
    pmdec = pmdec_mas_yr or 0.0

    cos_dec = math.cos(math.radians(dec_deg))
    if abs(cos_dec) < 1e-6:
        cos_dec = 1e-6

    dra_deg = (pmra * dt) / (3600000.0 * cos_dec)
    ddec_deg = (pmdec * dt) / 3600000.0

    new_ra = (ra_deg + dra_deg) % 360.0
    new_dec = max(-90.0, min(90.0, dec_deg + ddec_deg))
    return new_ra, new_dec


def gnomonic_project(
    ra_deg: float, dec_deg: float, center_ra_deg: float, center_dec_deg: float
) -> Tuple[float, float] | None:
    """Project celestial coordinates (RA, Dec) onto tangent plane (xi, eta) in radians.

    Returns None if the point lies on the opposite hemisphere (cos_c <= 0).
    """
    ra = math.radians(ra_deg)
    dec = math.radians(dec_deg)
    ra0 = math.radians(center_ra_deg)
    dec0 = math.radians(center_dec_deg)

    dra = ra - ra0
    sin_d, cos_d = math.sin(dec), math.cos(dec)
    sin_d0, cos_d0 = math.sin(dec0), math.cos(dec0)

    cos_c = sin_d0 * sin_d + cos_d0 * cos_d * math.cos(dra)
    if cos_c <= 1e-6:
        return None

    xi = (cos_d * math.sin(dra)) / cos_c
    eta = (cos_d0 * sin_d - sin_d0 * cos_d * math.cos(dra)) / cos_c
    return xi, eta


def gnomonic_deproject(
    xi_rad: float, eta_rad: float, center_ra_deg: float, center_dec_deg: float
) -> Tuple[float, float]:
    """Inverse tangent-plane (gnomonic) projection from (xi, eta) radians to (RA, Dec) degrees."""
    ra0 = math.radians(center_ra_deg)
    dec0 = math.radians(center_dec_deg)

    rho = math.hypot(xi_rad, eta_rad)
    if rho < 1e-12:
        return center_ra_deg % 360.0, center_dec_deg

    c = math.atan(rho)
    sin_c, cos_c = math.sin(c), math.cos(c)
    sin_d0, cos_d0 = math.sin(dec0), math.cos(dec0)

    dec = math.asin(cos_c * sin_d0 + (eta_rad * sin_c * cos_d0) / rho)
    ra = ra0 + math.atan2(
        xi_rad * sin_c, rho * cos_d0 * cos_c - eta_rad * sin_d0 * sin_c
    )
    return math.degrees(ra) % 360.0, math.degrees(dec)


def format_ra_hms(ra_deg: float) -> str:
    """Convert Right Ascension in degrees to HHh MMm SS.ss format."""
    hours_total = (ra_deg % 360.0) / 15.0
    h = int(hours_total)
    m_total = (hours_total - h) * 60.0
    m = int(m_total)
    s = (m_total - m) * 60.0
    return f"{h:02d}h {m:02d}m {s:05.2f}s"


def format_dec_dms(dec_deg: float) -> str:
    """Convert Declination in degrees to ±DD° MM' SS.s\" format."""
    sign = "+" if dec_deg >= 0 else "-"
    abs_dec = abs(dec_deg)
    d = int(abs_dec)
    m_total = (abs_dec - d) * 60.0
    m = int(m_total)
    s = (m_total - m) * 60.0
    return f"{sign}{d:02d}° {m:02d}' {s:04.1f}\""
