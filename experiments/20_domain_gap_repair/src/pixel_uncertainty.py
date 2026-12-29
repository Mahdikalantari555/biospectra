#!/usr/bin/env python3
"""Calibrated pixel uncertainty for the Exp20 final LUT model.

Decision (2026-12-27): no pixel is masked/greyed by default. Every valid
pixel keeps its CWC/CCC value and additionally carries
  * neighbour spread sd (40 spectral neighbours, inverse-distance weights),
  * spectral distance to the nearest LUT spectrum (shape-normalised),
  * a 90% interval from the weighted neighbour distribution, widened by a
    distance term calibrated on synthetic stress tests,
  * a three-level flag (0 good / 1 use with caution / 2 uncertain) derived
    from a calibrated expected-RMSE model, not from arbitrary percentiles.

Calibration is synthetic only (no field accuracy is claimed; SL2P is not
ground truth):
  1. Clean 5-fold cross-fitting of the 40k final LUT (query spectra are
     never in their own neighbour set).
  2. Stress tests on one held-out fold: reflectance noise, per-band gain,
     blue-decaying haze and spectral tilt, targets unchanged.
  3. Expected squared CWC error is modelled as
         E[err^2] = a*sd_cwc^2 + b*max(dist-0.05,0)^2 + c
     fitted on clean + stress with equal total weight for the two blocks.
     Flag tiers are an explicit decision tolerance on expected RMSE:
     good <= 0.12, caution <= 0.18, uncertain > 0.18 kg/m^2.
  4. Interval widening delta = k*max(dist-0.05,0) with k chosen on the
     stress block for ~90% coverage of the neighbour q05-q95 interval.

Outputs:
  outputs/uncertainty_calibration.json / .csv   calibration evidence
  ~/workspace/RS/Thesis/data/pixel-uncertainty-sample/<date>.npz
      sample dates only (season start, peak, dust day, autumn); the full
      96-date product is generated only when actually needed / for upload.
  figures/fig7-fa-uncertainty-calibration.png
  figures/fig8-fa-uncertainty-maps.png
"""
import json, sys, time, platform
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import importlib.util

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
OUT = EXP / "outputs"; FIG = EXP / "figures"
SAMPLE = HOME / "workspace/RS/Thesis/data/pixel-uncertainty-sample"
RUN96 = HOME / "workspace/RS/Thesis/data/pixel-run-96"
sys.path.insert(0, str(EXP / "src"))
from common20 import lut_predict

spec = importlib.util.spec_from_file_location(
    "run_real", HOME / "workspace/RS/Thesis/biospectra/experiments/"
    "19_prior_constrained_inversion/src/run_real.py")
rr = importlib.util.module_from_spec(spec); spec.loader.exec_module(rr)

SEED = 20261227
TIERS = (0.12, 0.18)          # expected-RMSE tolerance, kg/m^2 CWC
DIST0 = 0.05                  # distance below which no extra error term
SAMPLE_DATES = [("2020-03-01", "آغاز فصل"), ("2020-08-28", "اوج فصل"),
                ("2020-09-02", "روز غبار"), ("2020-10-17", "پاییز")]

FONTS = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False

def num(x, d=2):
    return f"{x:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))

def weighted_quantile(vals, w, q):
    """vals, w: (n, k). Returns (n,) weighted quantile per row."""
    o = np.argsort(vals, axis=1)
    v = np.take_along_axis(vals, o, 1)
    ww = np.take_along_axis(w, o, 1)
    cw = np.cumsum(ww, axis=1); cw /= cw[:, -1:]
    return v[np.arange(len(v)), (cw < q).sum(1)]

def predict_full(xtr, ytr, xq):
    """LUT prediction + neighbour-distribution quantiles for CWC/CCC."""
    pred, sd, dist, idx, d = lut_predict(xtr, ytr, xq, "shape")
    w = 1.0 / (d + 1e-6); w /= w.sum(1, keepdims=True)
    yn = ytr[idx]
    q = {}
    for name, col in [("cwc", 2), ("ccc", 3)]:
        q[name + "_lo"] = weighted_quantile(yn[:, :, col], w, 0.05)
        q[name + "_hi"] = weighted_quantile(yn[:, :, col], w, 0.95)
        q[name + "_q25"] = weighted_quantile(yn[:, :, col], w, 0.25)
        q[name + "_q75"] = weighted_quantile(yn[:, :, col], w, 0.75)
    return pred, sd, dist, q

def design(sd, dist):
    return np.column_stack([sd ** 2, np.maximum(dist - DIST0, 0) ** 2,
                            np.ones_like(sd)])

def expected_rmse(coef, sd, dist):
    return np.sqrt(np.maximum(design(sd, dist) @ coef, 0))

def flag_of(rmse):
    # 0 good (<=TIERS[0]) / 1 caution (<=TIERS[1]) / 2 uncertain
    return np.select([rmse <= TIERS[0], rmse <= TIERS[1]], [0, 1], 2).astype(np.int8)

def main():
    t0 = time.time()
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True); SAMPLE.mkdir(parents=True, exist_ok=True)
    z = np.load(OUT / "lut_final_mix.npz"); x, y = z["x"], z["y"]
    rng = np.random.default_rng(SEED)
    idx = rng.permutation(len(x)); folds = np.array_split(idx, 5)

    # ---- 1. clean 5-fold cross-fitting ----
    P = np.zeros((len(x), 5)); SD = np.zeros((len(x), 5)); DIST = np.zeros(len(x))
    LO = np.zeros(len(x)); HI = np.zeros(len(x))
    for f in folds:
        tr = np.setdiff1d(idx, f)
        p, sd, dist, q = predict_full(x[tr], y[tr], x[f])
        P[f], SD[f], DIST[f] = p, sd, dist
        LO[f], HI[f] = q["cwc_lo"], q["cwc_hi"]
    err_c = P[:, 2] - y[:, 2]
    clean = dict(sd=SD[:, 2], dist=DIST, err=err_c, lo=LO, hi=HI, truth=y[:, 2])
    print("clean crossfit RMSE", float(np.sqrt(np.mean(err_c ** 2))),
          "coverage90", float(np.mean((y[:, 2] >= LO) & (y[:, 2] <= HI))), flush=True)

    # ---- 2. stress tests on held-out fold 0 ----
    test, train = folds[0], np.setdiff1d(idx, folds[0])
    base = x[test]
    decay = np.array([1, .85, .7, .55, .45, .38, .3, .28, .15, .1])
    tilt = np.linspace(-1, 1, 10)
    scenarios = []
    for s in [0.005, 0.01]:
        scenarios.append((f"noise{s}", np.clip(base + rng.normal(0, s, base.shape), 1e-4, None)))
    for s in [0.03, 0.06]:
        scenarios.append((f"gain{s}", base * np.exp(rng.normal(0, s, base.shape))))
    for a in [0.05, 0.10]:
        scenarios.append((f"haze{a}", base + rng.uniform(0, a, (len(base), 1)) * decay))
    for s in [0.05, 0.10]:
        scenarios.append((f"tilt{s}", base * np.exp(rng.normal(0, s, (len(base), 1)) * tilt)))
    S_sd, S_dist, S_err, S_lo, S_hi, S_truth, S_lab = [], [], [], [], [], [], []
    scen_rows = []
    for name, xq in scenarios:
        p, sd, dist, q = predict_full(x[train], y[train], xq)
        e = p[:, 2] - y[test, 2]
        scen_rows.append(dict(scenario=name, dist_median=float(np.median(dist)),
                              rmse=float(np.sqrt(np.mean(e ** 2))),
                              bias=float(e.mean()),
                              coverage90=float(np.mean((y[test, 2] >= q["cwc_lo"]) &
                                                       (y[test, 2] <= q["cwc_hi"])))))
        S_sd.append(sd[:, 2]); S_dist.append(dist); S_err.append(e)
        S_lo.append(q["cwc_lo"]); S_hi.append(q["cwc_hi"])
        S_truth.append(y[test, 2]); S_lab += [name] * len(e)
        print(name, scen_rows[-1], flush=True)
    stress = dict(sd=np.concatenate(S_sd), dist=np.concatenate(S_dist),
                  err=np.concatenate(S_err), lo=np.concatenate(S_lo),
                  hi=np.concatenate(S_hi), truth=np.concatenate(S_truth))

    # ---- 3. expected-RMSE model, clean+stress equal total weight ----
    D = np.r_[clean["dist"], stress["dist"]]
    S = np.r_[clean["sd"], stress["sd"]]
    E = np.r_[clean["err"], stress["err"]]
    w = np.r_[np.ones(len(clean["err"])),
              np.full(len(stress["err"]), len(clean["err"]) / len(stress["err"]))]
    Xd = design(S, D)
    coef = np.linalg.lstsq(Xd * np.sqrt(w)[:, None], E ** 2 * np.sqrt(w),
                           rcond=None)[0]
    print("coef a,b,c =", coef, flush=True)

    def class_stats(block):
        pr = expected_rmse(coef, block["sd"], block["dist"])
        fl = flag_of(pr); out = []
        for k in range(3):
            m = fl == k
            out.append(dict(flag=k, share=float(m.mean()),
                            rmse=float(np.sqrt(np.mean(block["err"][m] ** 2))),
                            mae=float(np.abs(block["err"][m]).mean()),
                            bias=float(block["err"][m].mean())))
        return out
    clean_cls, stress_cls = class_stats(clean), class_stats(stress)

    # ---- 4. interval widening k for ~90% stress coverage ----
    ks = np.arange(0, 2.01, 0.05)
    covs = []
    for k in ks:
        delta = k * np.maximum(stress["dist"] - DIST0, 0)
        covs.append(np.mean((stress["truth"] >= stress["lo"] - delta) &
                            (stress["truth"] <= stress["hi"] + delta)))
    k_star = float(ks[int(np.argmin(np.abs(np.array(covs) - 0.90)))])
    delta_c = k_star * np.maximum(clean["dist"] - DIST0, 0)
    cov_clean = float(np.mean((clean["truth"] >= clean["lo"] - delta_c) &
                              (clean["truth"] <= clean["hi"] + delta_c)))
    print("k_star", k_star, "stress cov", covs[int(np.argmin(np.abs(np.array(covs)-0.90)))],
          "clean cov", cov_clean, flush=True)

    # calibration bins for the figure / CSV
    bin_rows = []
    for var, edges in [("sd_cwc", [0, .05, .08, .11, .14, .17, .20, 9]),
                       ("dist", [0, .04, .055, .07, .09, .12, .16, 9])]:
        for block_name, block in [("clean", clean), ("stress", stress)]:
            v = block["sd"] if var == "sd_cwc" else block["dist"]
            for lo_e, hi_e in zip(edges[:-1], edges[1:]):
                m = (v >= lo_e) & (v < hi_e)
                if m.sum() > 30:
                    bin_rows.append(dict(variable=var, block=block_name,
                                         lo=lo_e, hi=hi_e, n=int(m.sum()),
                                         rmse=float(np.sqrt(np.mean(block["err"][m] ** 2))),
                                         mae=float(np.abs(block["err"][m]).mean())))
    pd.DataFrame(bin_rows).to_csv(OUT / "uncertainty_calibration.csv", index=False)

    calib = dict(seed=SEED, tiers=list(TIERS), dist0=DIST0,
                 coef=dict(a_sd2=float(coef[0]), b_dist2=float(coef[1]), c=float(coef[2])),
                 interval_k=k_star,
                 clean=dict(rmse=float(np.sqrt(np.mean(clean["err"] ** 2))),
                            mae=float(np.abs(clean["err"]).mean()),
                            coverage90_raw=float(np.mean((clean["truth"] >= clean["lo"]) &
                                                         (clean["truth"] <= clean["hi"]))),
                            coverage90_widened=cov_clean, classes=clean_cls),
                 stress=dict(rmse=float(np.sqrt(np.mean(stress["err"] ** 2))),
                             scenarios=scen_rows, classes=stress_cls),
                 env=dict(python=platform.python_version(), numpy=np.__version__,
                          scipy=__import__("scipy").__version__, pandas=pd.__version__),
                 note="Synthetic calibration only; no field accuracy claimed. SL2P is not ground truth.")
    json.dump(calib, open(OUT / "uncertainty_calibration.json", "w"), indent=1, ensure_ascii=False)

    # ---- 5. sample dates: full per-pixel uncertainty product ----
    scenes = {}
    for p in sorted(rr.S2.iterdir()):
        if p.name.startswith("sentinel_"):
            d = json.load(open(p / "MTL.json"))["datetime"][:10]
            scenes.setdefault(d, p)
    summary = []
    grids_by_date = {}
    for date, label in SAMPLE_DATES:
        cube, scl, transform, crs = rr.load_scene(scenes[date])
        ids, names = rr.farm_ids(cube.shape[:2], transform, crs)
        valid = np.isin(scl, [4, 5]) & np.isfinite(cube).all(axis=-1) & (ids > 0)
        rows_i, cols_i = np.nonzero(valid)
        spec_px = cube[valid]
        pred, sd, dist, q = predict_full(x, y, spec_px)
        rmse_hat = expected_rmse(coef, sd[:, 2], dist)
        flag = flag_of(rmse_hat)
        delta = k_star * np.maximum(dist - DIST0, 0)
        # CCC interval widened proportionally to its own spread
        ratio = np.where(sd[:, 2] > 1e-6, sd[:, 3] / np.maximum(sd[:, 2], 1e-6), 0)
        arrs = dict(
            farm_id=ids[valid].astype(np.int32), row=rows_i.astype(np.int32),
            col=cols_i.astype(np.int32),
            cwc=pred[:, 2].astype(np.float32), ccc=pred[:, 3].astype(np.float32),
            lai=pred[:, 4].astype(np.float32),
            sd_cwc=sd[:, 2].astype(np.float32), sd_ccc=sd[:, 3].astype(np.float32),
            dist=dist.astype(np.float32),
            cwc_lo90=np.maximum(q["cwc_lo"] - delta, 0).astype(np.float32),
            cwc_hi90=(q["cwc_hi"] + delta).astype(np.float32),
            cwc_q25=q["cwc_q25"].astype(np.float32), cwc_q75=q["cwc_q75"].astype(np.float32),
            ccc_lo90=np.maximum(q["ccc_lo"] - delta * ratio, 0).astype(np.float32),
            ccc_hi90=(q["ccc_hi"] + delta * ratio).astype(np.float32),
            rmse_hat_cwc=rmse_hat.astype(np.float32), flag=flag,
            b2=spec_px[:, 0].astype(np.float32), scl=scl[valid].astype(np.int16),
            shape=np.array(cube.shape[:2]), transform=np.array(transform)[:6],
            crs=np.array(str(crs)))
        np.savez_compressed(SAMPLE / f"{date}.npz", **arrs)
        # verify against the existing 96-date run (same model, same pixels)
        old = np.load(RUN96 / "pixels" / f"{date}.npz")
        same = (len(old["cwc"]) == len(arrs["cwc"]) and
                np.array_equal(old["row"], arrs["row"]) and
                np.array_equal(old["col"], arrs["col"]))
        maxdiff = float(np.max(np.abs(old["cwc"] - arrs["cwc"]))) if same else float("nan")
        shares = [float((flag == k).mean()) for k in range(3)]
        row = dict(date=date, label=label, n_px=int(len(flag)),
                   cwc_mean=float(pred[:, 2].mean()), ccc_mean=float(pred[:, 3].mean()),
                   good=shares[0], caution=shares[1], uncertain=shares[2],
                   old_abstain=float(old["abstain"].mean()),
                   sd_cwc_median=float(np.median(sd[:, 2])),
                   dist_median=float(np.median(dist)),
                   interval_width_median=float(np.median(arrs["cwc_hi90"] - arrs["cwc_lo90"])),
                   rmse_hat_median=float(np.median(rmse_hat)),
                   verify_same_pixels=bool(same), verify_max_cwc_diff=maxdiff)
        summary.append(row); print(row, flush=True)
        grids = {}
        for k in ["cwc", "sd_cwc", "dist", "flag"]:
            g = np.full(cube.shape[:2], np.nan, dtype=np.float32)
            g[rows_i, cols_i] = arrs[k]; grids[k] = g
        gw = np.full(cube.shape[:2], np.nan, dtype=np.float32)
        gw[rows_i, cols_i] = arrs["cwc_hi90"] - arrs["cwc_lo90"]
        grids["width"] = gw
        grids_by_date[date] = (label, grids, shares)

    pd.DataFrame(summary).to_csv(SAMPLE / "summary.csv", index=False)
    json.dump(dict(calibration=calib, sample=summary),
              open(SAMPLE / "summary.json", "w"), indent=1, ensure_ascii=False)
    (SAMPLE / "README.md").write_text(
        "# خروجی نمونه عدم‌قطعیت پیکسلی (چهار تاریخ)\n\n"
        "هیچ پیکسلی حذف یا خاکستری نمی‌شود؛ مقدار CWC/CCC برای همه پیکسل‌های معتبر "
        "تولید شده و کنارش پراکندگی همسایه‌ها (sd)، فاصله طیفی (dist)، بازه ۹۰٪ "
        "از توزیع ۴۰ همسایه (cwc_lo90/cwc_hi90 و CCC)، خطای موردانتظار "
        "(rmse_hat_cwc) و فلگ سه‌سطحی (flag: ‏۰ خوب، ۱ قابل‌استفاده با احتیاط، "
        "۲ نامطمئن) آمده است. ماسک‌کردن تصمیم خروجی است.\n\n"
        f"کالیبراسیون سنتتیک است (اعتبارسنجی متقاطع LUT + آزمون تنش طیفی)؛ "
        f"آستانه فلگ روی خطای موردانتظار {TIERS[0]} و {TIERS[1]} kg/m² است. "
        "ادعای دقت زمینی نمی‌شود و SL2P حقیقت نیست. تولید هر ۹۶ تاریخ فقط وقتی "
        "واقعاً لازم باشد یا برای آپلود آماده شود انجام می‌شود.\n", encoding="utf-8")

    # ---- 6. figures ----
    bins = pd.DataFrame(bin_rows)
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
    for ax, var, title in [(axes[2], "sd_cwc", "پراکندگی همسایه‌ها sd (kg/m²)"),
                           (axes[1], "dist", "فاصله طیفی تا نزدیک‌ترین سناریو")]:
        for block, col, lab in [("clean", "#146c43", "سنتتیک پاک"),
                                ("stress", "#b02a37", "آزمون تنش طیفی")]:
            b = bins[(bins.variable == var) & (bins.block == block)]
            xc = np.where(b.hi > 1, b.lo + 0.03, (b.lo + b.hi) / 2)
            ax.plot(xc, b.rmse, "o-", color=col, lw=2, label=lab)
            dy = 7 if block == "stress" else -13
            for xx, yy in zip(xc, b.rmse):
                ax.annotate(num(yy, 3), (xx, yy), textcoords="offset points",
                            xytext=(0, dy), ha="center", fontsize=9)
        ax.axhline(TIERS[0], color="#888", ls="--", lw=1)
        ax.axhline(TIERS[1], color="#888", ls=":", lw=1)
        ax.set_xlabel(title); ax.set_ylabel("خطای واقعی سنتتیک RMSE (kg/m²)")
        ax.grid(alpha=.25); ax.legend(fontsize=10)
    ax = axes[0]
    labels = ["خوب", "قابل‌استفاده\nبا احتیاط", "نامطمئن"]
    xc = np.arange(3)
    for cls, col, lab, off in [(clean_cls, "#146c43", "سنتتیک پاک", -0.18),
                               (stress_cls, "#b02a37", "آزمون تنش", 0.18)]:
        vals = [c["rmse"] for c in cls]
        bars = ax.bar(xc + off, vals, 0.36, color=col, label=lab)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.005, num(v, 3),
                    ha="center", fontsize=10, fontweight="bold")
    ax.axhline(TIERS[0], color="#888", ls="--", lw=1)
    ax.axhline(TIERS[1], color="#888", ls=":", lw=1)
    ax.set_xticks(xc); ax.set_xticklabels(labels, fontsize=11)
    ax.set_ylabel("خطای واقعی سنتتیک RMSE (kg/m²)"); ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=10); ax.set_title("خطای واقعی هر طبقه فلگ", loc="right", fontsize=12)
    fig.suptitle("کالیبراسیون سنتتیک عدم‌قطعیت: پراکندگی و فاصله، خطا را پیش‌بینی می‌کنند",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig7-fa-uncertainty-calibration.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)

    # maps: 4 dates x [CWC | flag | sd | dist | interval width], nothing greyed
    inside = np.isfinite(grids_by_date["2020-08-28"][1]["cwc"])
    r = np.nonzero(inside.any(axis=1))[0]; c = np.nonzero(inside.any(axis=0))[0]
    sl = (slice(r.min(), r.max() + 1), slice(c.min(), c.max() + 1))
    panels = [("cwc", "آب کانوپی CWC (kg/m²)", "YlGnBu", 0, 1.2),
              ("flag", "فلگ سه‌سطحی", ListedColormap(["#2e7d32", "#f9a825", "#c62828"]), -0.5, 2.5),
              ("sd_cwc", "پراکندگی همسایه‌ها (kg/m²)", "magma", 0, 0.25),
              ("dist", "فاصله طیفی", "viridis", 0, 0.25),
              ("width", "پهنای بازه ۹۰٪ CWC (kg/m²)", "plasma", 0, 0.8)]
    fig = plt.figure(figsize=(19, 16))
    gs = fig.add_gridspec(5, 5, height_ratios=[1, 1, 1, 1, 0.045],
                          hspace=0.18, wspace=0.14)
    axes = np.array([[fig.add_subplot(gs[i, j]) for j in range(5)] for i in range(4)])
    ims = {}
    for i, (date, label) in enumerate(SAMPLE_DATES):
        _, grids, shares = grids_by_date[date]
        for j, (key, title, cmap, vmin, vmax) in enumerate(panels):
            ax = axes[i, 4 - j]
            ims[key] = ax.imshow(grids[key][sl], cmap=cmap, vmin=vmin, vmax=vmax)
            ax.set_xticks([]); ax.set_yticks([])
            if i == 0:
                ax.set_title(title, fontsize=12, pad=8)
        axes[i, 4].text(
            0.98, 0.98,
            f"{label} {num(float(date[:4]),0)}-{num(float(date[5:7]),0)}-{num(float(date[8:]),0)}\n"
            f"خوب {num(shares[0]*100,0)}٪، احتیاط {num(shares[1]*100,0)}٪، "
            f"نامطمئن {num(shares[2]*100,0)}٪",
            transform=axes[i, 4].transAxes, ha="right", va="top", fontsize=10,
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=3))
    for j, (key, title, *_rest) in enumerate(panels):
        cax = fig.add_subplot(gs[4, 4 - j])
        cb = fig.colorbar(ims[key], cax=cax, orientation="horizontal")
        if key == "flag":
            cb.set_ticks([0, 1, 2]); cb.set_ticklabels(["خوب", "احتیاط", "نامطمئن"])
        cb.ax.tick_params(labelsize=10)
    fig.suptitle("نقشه عدم‌قطعیت پیکسلی: مقدار برای همه پیکسل‌ها، بدون حذف یا خاکستری‌کردن",
                 x=0.99, ha="right", fontsize=16, fontweight="bold")
    fig.savefig(FIG / "fig8-fa-uncertainty-maps.png", dpi=140, bbox_inches="tight")
    plt.close(fig)
    print("done in", round(time.time() - t0, 1), "s")

if __name__ == "__main__":
    main()
