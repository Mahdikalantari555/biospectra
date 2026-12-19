"""
PROSAIL Radiation Transfer Model
================================
PROSPECT-5 + 4SAIL. Vectorized NumPy implementation.
"""

import numpy as np
from typing import Dict, Tuple, Optional

WAVELENGTHS = np.arange(400, 2501, dtype=np.float64)
N_WL = len(WAVELENGTHS)

# =============================================================================
# Sentinel-2 bands
# =============================================================================
S2_BANDS = {
    "B2":  {"wl": 490,  "fwhm": 65},
    "B3":  {"wl": 560,  "fwhm": 35},
    "B4":  {"wl": 665,  "fwhm": 30},
    "B5":  {"wl": 705,  "fwhm": 15},
    "B6":  {"wl": 740,  "fwhm": 15},
    "B7":  {"wl": 783,  "fwhm": 20},
    "B8":  {"wl": 842,  "fwhm": 115},
    "B8a": {"wl": 865,  "fwhm": 20},
    "B11": {"wl": 1610, "fwhm": 90},
    "B12": {"wl": 2190, "fwhm": 180},
}
S2_BAND_ORDER = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8a", "B11", "B12"]


def gauss_srf(wc, fwhm, wl):
    s = fwhm / (2*np.sqrt(2*np.log(2)))
    g = np.exp(-0.5*((wl - wc)/s)**2)
    g[np.abs(wl-wc) > 3.5*fwhm] = 0.0
    tot = g.sum()
    return g / tot if tot > 0 else g


S2_SRF = np.stack([gauss_srf(S2_BANDS[b]["wl"], S2_BANDS[b]["fwhm"], WAVELENGTHS)
                   for b in S2_BAND_ORDER])


# =============================================================================
# Optical properties
# =============================================================================
def _build_spectra():
    wl = WAVELENGTHS
    n = np.where(wl < 1300, 1.43 - 0.000035*(wl-400),
                            1.39 + 0.000030*(wl-1300))
    n = np.clip(n, 1.36, 1.44)

    cab = np.array([
        [400,0.078],[430,0.130],[445,0.105],[470,0.060],[500,0.040],
        [550,0.019],[580,0.016],[600,0.020],[625,0.030],[645,0.049],
        [662,0.060],[675,0.048],[690,0.013],[700,0.005],[720,0.0008],
        [750,0.0001],[800,0.0],
    ])
    k_cab = np.interp(wl, cab[:,0], cab[:,1])
    k_cab[wl > 800] = 0.0

    car = np.array([
        [400,0.030],[420,0.055],[450,0.105],[470,0.110],
        [480,0.085],[500,0.045],[520,0.015],[550,0.003],[580,0.0],
    ])
    k_car = np.interp(wl, car[:,0], car[:,1])
    k_car[wl > 580] = 0.0

    k_brown = np.where(wl < 800, np.exp(-0.005*(wl-400))*0.12, 0.0)

    w_pts = np.array([
        [400,0.00008],[500,0.00025],[600,0.00070],[700,0.0062],[750,0.026],
        [800,0.020],[900,0.0068],[970,0.045],[1000,0.034],[1060,0.016],
        [1100,0.019],[1200,0.112],[1270,0.36],[1450,2.85],[1550,1.18],
        [1600,0.67],[1650,0.45],[1700,1.30],[1750,3.10],[1900,7.80],
        [1950,3.90],[2000,3.05],[2100,2.00],[2200,1.55],[2300,2.20],
        [2400,4.00],[2500,5.60],
    ])
    k_cw = np.interp(wl, w_pts[:,0], w_pts[:,1])

    m_pts = np.array([
        [400,14.0],[500,7.0],[600,3.4],[680,1.6],[700,1.8],[800,1.5],
        [900,1.4],[1000,1.2],[1100,1.0],[1200,0.8],[1300,0.7],[1450,3.0],
        [1530,1.4],[1650,2.6],[1700,5.0],[1900,13.0],[2000,8.0],[2100,13.0],
        [2200,9.0],[2300,5.0],[2400,4.0],[2500,3.0],
    ])
    k_cm = np.interp(wl, m_pts[:,0], m_pts[:,1]) * 0.001
    return n, k_cab, k_car, k_brown, k_cw, k_cm


N_REFR, K_CAB, K_CAR, K_BROWN, K_CW, K_CM = _build_spectra()


# =============================================================================
# Pre-compute hemispherical interface t/r via numerical Fresnel integration
# =============================================================================
def _fresnel_hemispherical(n_from_arr, n_to=1.0, n_theta=4000):
    theta = np.linspace(0.0, np.pi/2, n_theta)
    ct = np.cos(theta)
    st = np.sin(theta)
    weight = ct * st
    W = np.trapezoid(weight, theta)
    T_out = np.zeros_like(n_from_arr, dtype=np.float64)
    for idx, nf in enumerate(n_from_arr):
        nr = n_to / nf
        sin_t_sq = (st / nr) ** 2
        tir = sin_t_sq > 1.0
        ct_t = np.sqrt(np.where(tir, 0.0, 1.0 - sin_t_sq))
        rs = (ct - nr*ct_t) / (ct + nr*ct_t + 1e-30)
        rp = (nr*ct - ct_t) / (nr*ct + ct_t + 1e-30)
        rs[tir] = 1.0
        rp[tir] = 1.0
        Ts = 1.0 - rs**2
        Tp = 1.0 - rp**2
        Ts[tir] = 0.0
        Tp[tir] = 0.0
        Tav = 0.5*(Ts + Tp)
        T_out[idx] = np.trapezoid(Tav * weight, theta) / W
    return T_out


# t21 = leaf(n) -> air(1)
t21 = _fresnel_hemispherical(N_REFR, n_to=1.0)
# t12 = air(1) -> leaf(n): use reciprocity t12 = t21 * n^2 (Stern relation)
t12 = t21 * N_REFR ** 2
# Alternative: compute directly and check. Reciprocity holds for hemispherical
# transmittance of diffuse radiation.
r12 = 1.0 - t12
r21 = 1.0 - t21


# =============================================================================
# Pre-compute G-function / K lookup table for speed
# Grid: ALA from 20..80 (deg), theta from 0..75 (deg)
# =============================================================================
_ALA_GRID = np.linspace(10.0, 85.0, 151)
_THETA_GRID = np.linspace(0.0, 80.0, 161)
_G_CACHE = None


def _build_G_cache():
    """Pre-compute G(theta, ALA) via Campbell ellipsoidal numerical integration."""
    th_L = np.linspace(0.0, np.pi/2, 120)
    dL = th_L[1] - th_L[0]
    ct_L = np.cos(th_L)
    st_L = np.sin(th_L)
    psi = np.linspace(0, 2*np.pi, 90)
    cps = np.cos(psi)
    dpsi = psi[1] - psi[0]

    # Pre-compute A(theta_i, theta_L) for all theta_i and theta_L pairs
    # (averaged over psi)
    # A = (1/2pi) ∫ |ct_i ct_L + st_i st_L cos psi| d psi
    A_map = np.zeros((len(_THETA_GRID), len(th_L)))
    for i, th_i in enumerate(_THETA_GRID):
        th_i_r = np.deg2rad(th_i)
        ct_i = np.cos(th_i_r)
        st_i = np.sin(th_i_r) if th_i > 0 else 0.0
        for j in range(len(th_L)):
            integrand = np.abs(ct_i*ct_L[j] + st_i*st_L[j]*cps)
            A_map[i, j] = np.mean(integrand)

    # Chi table for ALA grid
    table = np.array([
        [10, 0.10], [20, 0.24], [30, 0.45], [40, 0.72],
        [50, 0.94], [57.3, 1.0], [60, 1.07], [70, 1.70], [80, 3.20], [90, 5.0],
    ])
    chi_grid = np.interp(_ALA_GRID, table[:,0], table[:,1])

    G_map = np.zeros((len(_THETA_GRID), len(_ALA_GRID)))
    for k, chi in enumerate(chi_grid):
        # g(th_L) * sin(th_L), normalized
        if abs(chi - 1.0) < 0.002:
            g = np.ones_like(th_L)
        elif chi < 1:
            g = chi**2 / np.maximum(chi**2 * st_L**2 + ct_L**2, 1e-12)**1.5
        else:
            g = chi**2 / np.maximum(chi**2 * ct_L**2 + st_L**2, 1e-12)**1.5
        g = g * st_L
        norm = np.trapezoid(g, th_L)
        g = g / (norm + 1e-30)
        for i in range(len(_THETA_GRID)):
            G_map[i, k] = np.sum(A_map[i] * g) * dL
    return G_map, chi_grid


_G_MAP, _CHI_GRID = _build_G_cache()


def _G_lookup(theta_deg, ALA):
    """Fast G(theta) from lookup table."""
    theta_deg = float(np.clip(theta_deg, 0.0, 80.0))
    ALA = float(np.clip(ALA, 10.0, 85.0))
    i_t = np.clip(np.searchsorted(_THETA_GRID, theta_deg) - 1, 0, len(_THETA_GRID)-2)
    i_a = np.clip(np.searchsorted(_ALA_GRID, ALA) - 1, 0, len(_ALA_GRID)-2)
    ft = (theta_deg - _THETA_GRID[i_t]) / (_THETA_GRID[i_t+1] - _THETA_GRID[i_t])
    fa = (ALA - _ALA_GRID[i_a]) / (_ALA_GRID[i_a+1] - _ALA_GRID[i_a])
    g00 = _G_MAP[i_t, i_a]
    g10 = _G_MAP[i_t+1, i_a]
    g01 = _G_MAP[i_t, i_a+1]
    g11 = _G_MAP[i_t+1, i_a+1]
    G = (1-ft)*(1-fa)*g00 + ft*(1-fa)*g10 + (1-ft)*fa*g01 + ft*fa*g11
    return float(np.clip(G, 0.05, 0.95))


def _K_lookup(theta_deg, ALA):
    if theta_deg < 0.01:
        return _G_lookup(0.0, ALA) / 1.0
    return _G_lookup(theta_deg, ALA) / max(np.cos(np.deg2rad(theta_deg)), 0.02)


# Pre-compute kd (diffuse extinction) per ALA
_DIFFUSE_K = None
def _build_kd_cache():
    # Pre-integrate over upwelling hemisphere
    kd_vals = np.zeros(len(_ALA_GRID))
    for k, ALA in enumerate(_ALA_GRID):
        ths = np.linspace(0, 80, 25)
        w = np.sin(np.deg2rad(ths)) * np.cos(np.deg2rad(ths))
        Ks = np.array([_G_lookup(th, ALA)/max(np.cos(np.deg2rad(th)), 0.02) for th in ths])
        kd_vals[k] = float(np.average(Ks, weights=w))
    return kd_vals


_kd_cache = _build_kd_cache()


def _kd_lookup(ALA):
    ALA = float(np.clip(ALA, 10, 85))
    i = np.clip(np.searchsorted(_ALA_GRID, ALA)-1, 0, len(_ALA_GRID)-2)
    f = (ALA - _ALA_GRID[i]) / (_ALA_GRID[i+1] - _ALA_GRID[i])
    return float((1-f)*_kd_cache[i] + f*_kd_cache[i+1])


# =============================================================================
# PROSPECT-5
# =============================================================================
def prospect5(N, Cab, Car, Cbrown, Cw, Cm):
    k = (Cab*K_CAB + Car*K_CAR + Cbrown*K_BROWN
         + Cw*K_CW*100.0 + Cm*K_CM*100.0)
    k = np.maximum(k, 1e-12)
    tau = np.exp(-k)
    denom = 1.0 - r21**2 * tau**2
    r_one = r12 + t12*t21*r21*tau**2 / denom
    t_one = t12*t21*tau / denom
    return _stokes(N, r_one, t_one)


def prospect5_vec(N, Cab, Car, Cbrown, Cw, Cm):
    def _a(x):
        return np.atleast_1d(np.asarray(x, dtype=np.float64))
    N = _a(N); Cab = _a(Cab); Car = _a(Car); Cbrown = _a(Cbrown)
    Cw = _a(Cw); Cm = _a(Cm)
    nsim = max(len(x) for x in [N, Cab, Car, Cbrown, Cw, Cm])
    N = np.broadcast_to(N, (nsim,))
    Cab = np.broadcast_to(Cab, (nsim,))
    Car = np.broadcast_to(Car, (nsim,))
    Cbrown = np.broadcast_to(Cbrown, (nsim,))
    Cw = np.broadcast_to(Cw, (nsim,))
    Cm = np.broadcast_to(Cm, (nsim,))
    k = (Cab[:, None] * K_CAB[None, :]
         + Car[:, None] * K_CAR[None, :]
         + Cbrown[:, None] * K_BROWN[None, :]
         + Cw[:, None] * K_CW[None, :] * 100.0
         + Cm[:, None] * K_CM[None, :] * 100.0)
    k = np.maximum(k, 1e-12)
    tau = np.exp(-k)
    denom = 1.0 - r21[None, :]**2 * tau**2
    r_one = r12[None, :] + t12[None, :]*t21[None, :]*r21[None, :]*tau**2 / denom
    t_one = t12[None, :]*t21[None, :]*tau / denom
    R = np.zeros_like(tau)
    T = np.zeros_like(tau)
    for i in range(nsim):
        R[i], T[i] = _stokes(N[i], r_one[i], t_one[i])
    return R, T


def _stokes(N, r, t):
    r_safe = np.where(r < 1e-12, 1e-12, r)
    b = (1.0 + r*r - t*t) / (2.0*r_safe)
    disc = np.maximum(b*b - 1.0, 0.0)
    sigma = b + np.sqrt(disc)
    sigma = np.where(sigma < 1.0 + 1e-12, 1.0 + 1e-12, sigma)
    isig = 1.0 / sigma
    sN = sigma ** (N - 1.0)
    iN = isig ** (N - 1.0)
    denom = sN*sigma - iN*isig + 1e-30
    Rn = (sN - iN) / denom
    Tn = (sigma - isig) / denom
    return np.clip(Rn, 0.0, 0.99), np.clip(Tn, 0.0, 0.99)


# =============================================================================
# 4SAIL
# =============================================================================
def _default_soil(psoil):
    s_dry = np.interp(WAVELENGTHS,
                      [400,550,680,850,1300,1650,2100,2400],
                      [0.05,0.15,0.22,0.30,0.38,0.45,0.30,0.19])
    s_wet = s_dry * 0.5
    return (1.0 - psoil)*s_dry + psoil*s_wet


def sail(rho_leaf, tau_leaf, LAI, ALA=55., hot=0.01,
         sza=30., oza=0., rAA=0., soil_reflectance=None,
         psoil=0.5, skyl=0.1,
         _ks=None, _ko=None, _kd=None):
    """4SAIL/SAILH canopy BRF. Returns BRF (n_wl,)."""
    if soil_reflectance is None:
        rs = _default_soil(psoil)
    else:
        rs = np.asarray(soil_reflectance, dtype=np.float64)

    ks = _ks if _ks is not None else _K_lookup(sza, ALA)
    ko = _ko if _ko is not None else _K_lookup(oza, ALA)
    kd = _kd if _kd is not None else _kd_lookup(ALA)

    cts = np.cos(np.deg2rad(sza))
    cto = np.cos(np.deg2rad(max(oza, 0.0)))
    tts = np.tan(np.deg2rad(sza)) if sza < 89.9 else 60.0
    tto = np.tan(np.deg2rad(max(oza, 0.0))) if oza < 89.9 else 60.0
    psi = np.deg2rad(rAA)
    cospsi = np.cos(psi)
    cosxi = cts*cto + np.sqrt(max(1-cts**2,0))*np.sqrt(max(1-cto**2,0))*cospsi
    cosxi = np.clip(cosxi, -1, 1)
    xi = np.arccos(cosxi)

    w = np.clip(rho_leaf + tau_leaf, 0.001, 0.999)
    rb = np.where(w > 1e-6, rho_leaf/w, 0.5)
    rb = np.clip(rb, 0.1, 0.9)

    tau_s  = np.exp(-np.minimum(ks*LAI, 500.))
    tau_o  = np.exp(-np.minimum(ko*LAI, 500.))
    tau_so = np.exp(-np.minimum((ks+ko)*LAI, 500.))
    tau_d  = np.exp(-np.minimum(kd*LAI, 500.))

    # Two-stream diffuse
    alpha = 1.0 - w*(1.0 - rb)
    beta = w*rb
    kappa = np.sqrt(np.maximum(alpha**2 - beta**2, 0.0))
    rinf = np.where(beta > 1e-12, (alpha - kappa)/(beta + 1e-20), 0.0)
    rinf = np.clip(rinf, 0.0, 0.99)
    denom_r = 1.0 - rinf**2 * tau_d**2
    Rc = rinf*(1.0 - tau_d**2)/(denom_r + 1e-20)
    Tc = tau_d*(1.0 - rinf**2)/(denom_r + 1e-20)
    Rc = np.clip(Rc, 0.0, 0.95)
    Tc = np.clip(Tc, 0.0, 1.0)
    Rcd = Rc + Tc*Tc*rs/(1.0 - rs*Rc + 1e-20)

    if abs(sza) < 0.1 and abs(oza) < 0.1:
        K_vol = -0.5
    else:
        K_vol = (((np.pi/2 - xi)*cosxi + np.sin(xi)) / (cts + cto + 1e-9) - np.pi/4)
    gamma_so = w * 0.5 / (ks + ko + 1e-9)
    ross_factor = max(0.5 + K_vol, 0.05)
    gamma_so = gamma_so * ross_factor

    if hot > 0 and sza + oza > 0.1:
        dso = np.sqrt(max(tts**2 + tto**2 - 2*tts*tto*cospsi, 0.0))
        chi_hs = dso / (hot*(ks+ko) + 1e-9)
        F_hot = 1.0/(1.0 + chi_hs)
    else:
        F_hot = 1.0

    R_ss = gamma_so * (1.0 - tau_so) * F_hot
    R_sunsoil = tau_s * tau_o * rs
    R_ms = 0.5*Rc*(1 - tau_s) + 0.3*Rc

    R_direct = R_ss + R_sunsoil + R_ms
    BRF = (1.0 - skyl) * R_direct + skyl * Rcd
    return np.clip(BRF, 0.0, 0.9)


def sail_vec(R_leaf, T_leaf, LAI_arr, ALA_arr, hot_arr, psoil_arr,
             sza=30.0, oza=0.0, rAA=0.0, skyl=0.1):
    """
    Vectorized SAIL over simulations.
    R_leaf, T_leaf: (nsim, n_wl)
    Other params: (nsim,) or scalar.
    Returns BRF array (nsim, n_wl).
    """
    nsim = R_leaf.shape[0]
    LAI_arr = np.broadcast_to(np.asarray(LAI_arr, dtype=np.float64), (nsim,))
    ALA_arr = np.broadcast_to(np.asarray(ALA_arr, dtype=np.float64), (nsim,))
    hot_arr = np.broadcast_to(np.asarray(hot_arr, dtype=np.float64), (nsim,))
    psoil_arr = np.broadcast_to(np.asarray(psoil_arr, dtype=np.float64), (nsim,))

    # Pre-compute ks, ko, kd per simulation using lookup
    ks_arr = np.array([_K_lookup(sza, ALA) for ALA in ALA_arr])
    ko_arr = np.array([_K_lookup(oza, ALA) for ALA in ALA_arr])
    kd_arr = np.array([_kd_lookup(ALA) for ALA in ALA_arr])

    cts = np.cos(np.deg2rad(sza))
    cto = np.cos(np.deg2rad(max(oza, 0.0)))
    tts = np.tan(np.deg2rad(sza)) if sza < 89.9 else 60.0
    tto = np.tan(np.deg2rad(max(oza, 0.0))) if oza < 89.9 else 60.0
    psi = np.deg2rad(rAA)
    cospsi = np.cos(psi)
    cosxi = cts*cto + np.sqrt(max(1-cts**2,0))*np.sqrt(max(1-cto**2,0))*cospsi
    cosxi = np.clip(cosxi, -1, 1)
    xi = np.arccos(cosxi)

    if abs(sza) < 0.1 and abs(oza) < 0.1:
        K_vol = -0.5
    else:
        K_vol = (((np.pi/2 - xi)*cosxi + np.sin(xi)) / (cts + cto + 1e-9) - np.pi/4)
    ross_factor = max(0.5 + K_vol, 0.05)

    # Soil per simulation (psoil varying)
    s_dry = np.interp(WAVELENGTHS,
                      [400,550,680,850,1300,1650,2100,2400],
                      [0.05,0.15,0.22,0.30,0.38,0.45,0.30,0.19])
    s_wet = s_dry * 0.5
    rs_all = (1.0 - psoil_arr[:, None]) * s_dry[None, :] + psoil_arr[:, None] * s_wet[None, :]

    w = np.clip(R_leaf + T_leaf, 0.001, 0.999)
    rb = np.where(w > 1e-6, R_leaf/w, 0.5)
    rb = np.clip(rb, 0.1, 0.9)

    tau_s  = np.exp(-np.minimum(ks_arr[:, None]*LAI_arr[:, None], 500.))
    tau_o  = np.exp(-np.minimum(ko_arr[:, None]*LAI_arr[:, None], 500.))
    tau_so = np.exp(-np.minimum((ks_arr[:, None] + ko_arr[:, None])*LAI_arr[:, None], 500.))
    tau_d  = np.exp(-np.minimum(kd_arr[:, None]*LAI_arr[:, None], 500.))

    alpha = 1.0 - w*(1.0 - rb)
    beta = w*rb
    kappa = np.sqrt(np.maximum(alpha**2 - beta**2, 0.0))
    rinf = np.where(beta > 1e-12, (alpha - kappa)/(beta + 1e-20), 0.0)
    rinf = np.clip(rinf, 0.0, 0.99)
    denom_r = 1.0 - rinf**2 * tau_d**2
    Rc = rinf*(1.0 - tau_d**2)/(denom_r + 1e-20)
    Tc = tau_d*(1.0 - rinf**2)/(denom_r + 1e-20)
    Rc = np.clip(Rc, 0.0, 0.95)
    Tc = np.clip(Tc, 0.0, 1.0)
    Rcd = Rc + Tc*Tc*rs_all/(1.0 - rs_all*Rc + 1e-20)

    # gamma_so
    gamma_so = w * 0.5 / (ks_arr[:, None] + ko_arr[:, None] + 1e-9)
    gamma_so = gamma_so * ross_factor

    # Hot spot per simulation
    F_hot = np.ones(nsim)
    for i in range(nsim):
        if hot_arr[i] > 0 and sza + oza > 0.1:
            dso = np.sqrt(max(tts**2 + tto**2 - 2*tts*tto*cospsi, 0.0))
            chi_hs = dso / (hot_arr[i]*(ks_arr[i] + ko_arr[i]) + 1e-9)
            F_hot[i] = 1.0/(1.0 + chi_hs)

    R_ss = gamma_so * (1.0 - tau_so) * F_hot[:, None]
    R_sunsoil = tau_s * tau_o * rs_all
    R_ms = 0.5*Rc*(1 - tau_s) + 0.3*Rc

    R_direct = R_ss + R_sunsoil + R_ms
    BRF = (1.0 - skyl) * R_direct + skyl * Rcd
    return np.clip(BRF, 0.0, 0.9)


# =============================================================================
# Driver
# =============================================================================
DEFAULT_PARAMS = {
    "N": 1.5, "Cab": 40.0, "Car": 8.0, "Cbrown": 0.0,
    "Cw": 0.015, "Cm": 0.009, "LAI": 3.0, "ALA": 55.0,
    "hot": 0.01, "psoil": 0.3, "sza": 30.0, "oza": 0.0,
    "rAA": 0.0, "skyl": 0.1,
}

PARAM_RANGES = {
    "N":      (1.0,  3.5,   1.5,  "Leaf structure N (-)"),
    "Cab":    (0.0,  100.0, 40.0, "Chlorophyll (µg/cm²)"),
    "Car":    (0.0,  25.0,  8.0,  "Carotenoids (µg/cm²)"),
    "Cbrown": (0.0,  2.0,   0.0,  "Brown pigment (-)"),
    "Cw":     (0.001, 0.05,  0.015,"EWT / Cw (g/cm²)"),
    "Cm":     (0.001, 0.025, 0.009,"Dry matter (g/cm²)"),
    "LAI":    (0.0,  8.0,   3.0,  "Leaf Area Index"),
    "ALA":    (20.0, 80.0,  55.0, "Avg. leaf angle (°)"),
    "hot":    (0.0005, 0.2, 0.01, "Hot-spot param (-)"),
    "psoil":  (0.0,  1.0,   0.3,  "Soil moisture"),
    "sza":    (0.0,  70.0,  30.0, "Solar zenith (°)"),
    "oza":    (0.0,  45.0,  0.0,  "View zenith (°)"),
    "rAA":    (0.0,  180.0, 0.0,  "Rel. azimuth (°)"),
    "skyl":   (0.0,  0.5,   0.1,  "Diffuse skylight"),
}

FREE_PARAMS = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm", "LAI", "ALA", "hot", "psoil"]


def run_prosail(params=None, use_fast=True):
    p = dict(DEFAULT_PARAMS)
    if params:
        p.update({k: float(v) for k, v in params.items()})
    Rl, Tl = prospect5(p["N"], p["Cab"], p["Car"], p["Cbrown"],
                       p["Cw"], p["Cm"])
    brf = sail(Rl, Tl, LAI=p["LAI"], ALA=p["ALA"], hot=p["hot"],
               sza=p["sza"], oza=p["oza"], rAA=p["rAA"],
               psoil=p["psoil"], skyl=p["skyl"])
    s2 = S2_SRF @ brf
    return {
        "wavelengths": WAVELENGTHS,
        "reflectance": brf,
        "rho_leaf": Rl,
        "tau_leaf": Tl,
        "s2_reflectance": s2,
        "s2_bands": S2_BAND_ORDER,
        "params": p,
    }


if __name__ == "__main__":
    import time
    for lai in [0.05, 0.5, 2.0, 3.0, 5.0]:
        res = run_prosail({"LAI": lai, "Cab": 45, "Cw": 0.02})
        r_red = res["s2_reflectance"][2]
        r_nir = res["s2_reflectance"][6]
        r_swir = res["s2_reflectance"][8]
        ndvi = (r_nir - r_red)/(r_nir + r_red + 1e-9)
        print(f"LAI={lai:>4}: Red={r_red:.3f} NIR={r_nir:.3f} SWIR={r_swir:.3f} NDVI={ndvi:.3f}")
