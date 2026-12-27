#!/usr/bin/env python3
"""Validate the 96-date pixel run vs farm-mean method and SL2P; Persian maps.

Inputs: ~/workspace/RS/Thesis/data/pixel-run-96/ (pixel_run_96.py output),
Exp20 final_farm_date.csv (farm-mean-spectrum method), SL2P farm means.
Outputs: validation_summary.json + validation_by_date.csv in pixel-run-96/,
Persian pixel maps in experiments/20_domain_gap_repair/figures/.
No field accuracy claimed; SL2P is not ground truth.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

HOME = Path.home()
EXP = HOME / "workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair"
RUN = HOME / "workspace/RS/Thesis/data/pixel-run-96"
PKG = HOME / "workspace/RS/Thesis/docs/advisor-package"
FONTS = PKG / "figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False

def num(x, d=2):
    return f"{x:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))

# ---------- validation ----------
px = pd.read_csv(RUN / "farm_date_pixel.csv")
fm_ = pd.read_csv(EXP / "outputs/final_farm_date.csv")
sl = pd.read_csv(PKG / "figures-sl2p/farm_date_ndvi_sl2p.csv")
m = px.merge(fm_[["date", "farm", "cwc", "ccc", "lai"]].rename(
        columns=dict(cwc="cwc_farmmean", ccc="ccc_farmmean", lai="lai_farmmean")),
        on=["date", "farm"], how="inner")
m = m.merge(sl[["date", "farm", "ndvi", "cwc_sl2p", "ccc_sl2p"]],
            on=["date", "farm"], how="inner")

def block(d, label):
    fs = lambda c, s: d.groupby("farm")[c].mean().corr(d.groupby("farm")[s].mean(), method="spearman")
    reg = d.groupby("date")[["cwc_mean", "cwc_farmmean", "cwc_sl2p"]].mean()
    sp_date = [g.cwc_mean.corr(g.cwc_sl2p, method="spearman")
               for _, g in d.groupby("date") if len(g) > 50]
    bare, dense = d[d.ndvi < 0.15], d[d.ndvi > 0.7]
    return dict(
        label=label, n_farm_date=len(d), n_dates=int(d.date.nunique()),
        cwc_pixel=float(d.cwc_mean.mean()), cwc_farmmean=float(d.cwc_farmmean.mean()),
        cwc_sl2p=float(d.cwc_sl2p.mean()),
        ccc_pixel=float(d.ccc_mean.mean()), ccc_farmmean=float(d.ccc_farmmean.mean()),
        ccc_sl2p=float(d.ccc_sl2p.mean()),
        bias_sl2p_minus_pixel_cwc=float(d.cwc_sl2p.mean() - d.cwc_mean.mean()),
        bias_sl2p_minus_farmmean_cwc=float(d.cwc_sl2p.mean() - d.cwc_farmmean.mean()),
        mean_abs_pixel_vs_farmmean_cwc=float((d.cwc_mean - d.cwc_farmmean).abs().mean()),
        spearman_farm_pixel_vs_sl2p_cwc=float(fs("cwc_mean", "cwc_sl2p")),
        spearman_farm_farmmean_vs_sl2p_cwc=float(fs("cwc_farmmean", "cwc_sl2p")),
        spearman_farm_pixel_vs_sl2p_ccc=float(fs("ccc_mean", "ccc_sl2p")),
        spearman_farm_pixel_vs_farmmean_cwc=float(fs("cwc_mean", "cwc_farmmean")),
        spearman_date_median_pixel_vs_sl2p=float(np.median(sp_date)),
        regional_pearson_pixel_vs_sl2p=float(reg.cwc_mean.corr(reg.cwc_sl2p)),
        regional_pearson_farmmean_vs_sl2p=float(reg.cwc_farmmean.corr(reg.cwc_sl2p)),
        abstain_frac_farmdate_mean=float(d.abstain_frac.mean()),
        bare_n=len(bare), bare_cwc_pixel=float(bare.cwc_mean.mean()),
        bare_cwc_sl2p=float(bare.cwc_sl2p.mean()),
        dense_n=len(dense), dense_cwc_pixel=float(dense.cwc_mean.mean()),
        dense_cwc_sl2p=float(dense.cwc_sl2p.mean()))

summary = {"all": block(m, "all"),
           "2020": block(m[m.date.str.startswith("2020")], "2020"),
           "2021": block(m[m.date.str.startswith("2021")], "2021")}
dust = m[m.date == "2020-09-02"]
summary["dust_2020-09-02"] = dict(
    n_farm=len(dust), abstain_frac=float(dust.abstain_frac.mean()),
    cwc_pixel=float(dust.cwc_mean.mean()), cwc_kept=float(dust.cwc_kept.mean()),
    cwc_farmmean=float(dust.cwc_farmmean.mean()), cwc_sl2p=float(dust.cwc_sl2p.mean()),
    dist_median=float(dust.dist_median.median()))
log = json.load(open(RUN / "run_log.json"))
summary["run"] = dict(
    dates_total=len(log),
    dates_done=sum(1 for e in log if e["status"] in ("done", "skipped_existing")),
    failures=[e for e in log if e["status"] == "failed"],
    total_pixels=int(sum(e.get("n_px", 0) for e in log)),
    pixel_abstain_frac=float(np.average([e["abstain_frac"] for e in log if "abstain_frac" in e],
                                        weights=[e["n_px"] for e in log if "n_px" in e])))
json.dump(summary, open(RUN / "validation_summary.json", "w"), indent=1, ensure_ascii=False)
by_date = m.groupby("date").agg(
    cwc_pixel=("cwc_mean", "mean"), cwc_farmmean=("cwc_farmmean", "mean"),
    cwc_sl2p=("cwc_sl2p", "mean"), ccc_pixel=("ccc_mean", "mean"),
    abstain_frac=("abstain_frac", "mean"), ndvi=("ndvi", "mean")).reset_index()
by_date.to_csv(RUN / "validation_by_date.csv", index=False)
print(json.dumps(summary, indent=1, ensure_ascii=False))

# ---------- Persian pixel maps ----------
FIG = EXP / "figures"; FIG.mkdir(exist_ok=True)
MAP_DATES = [("2020-03-01", "آغاز فصل"), ("2020-08-28", "اوج فصل"),
             ("2020-09-02", "روز غبار"), ("2021-08-28", "اوج فصل سال دوم")]

def load_map(date):
    d = np.load(RUN / "pixels" / f"{date}.npz")
    shape = tuple(d["shape"])
    grids = {}
    for k in ["cwc", "ccc", "dist"]:
        g = np.full(shape, np.nan, dtype=np.float32)
        g[d["row"], d["col"]] = d[k]
        grids[k] = g
    ab = np.zeros(shape, dtype=bool); ab[d["row"], d["col"]] = d["abstain"]
    inside = np.zeros(shape, dtype=bool); inside[d["row"], d["col"]] = True
    return grids, ab, inside, float(d["abstain"].mean())

# crop to farm extent (union over map dates, same grid expected)
grids0, _, inside0, _ = load_map(MAP_DATES[1][0])
r = np.nonzero(inside0.any(axis=1))[0]; c = np.nonzero(inside0.any(axis=0))[0]
sl_r, sl_c = slice(r.min(), r.max() + 1), slice(c.min(), c.max() + 1)

fig, axes = plt.subplots(2, 2, figsize=(13, 11))
for ax, (date, label) in zip(axes.ravel(), MAP_DATES):
    grids, ab, inside, ab_frac = load_map(date)
    g = grids["cwc"][sl_r, sl_c].copy()
    g[ab[sl_r, sl_c]] = np.nan
    bg = np.where(ab[sl_r, sl_c], 0.75, 1.0)
    ax.imshow(bg, cmap=ListedColormap(["#bdbdbd", "white"]), vmin=0.7, vmax=1)
    im = ax.imshow(g, cmap="YlGnBu", vmin=0, vmax=1.2)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(f"{label} ({num(float(date[:4]),0)}-{num(float(date[5:7]),0)}-{num(float(date[8:]),0)}) — ردشده {num(ab_frac*100,0)} درصد",
                 loc="right", fontsize=12)
fig.colorbar(im, ax=axes, shrink=0.85, label="آب کانوپی CWC (kg/m²)")
fig.suptitle("نقشه پیکسلی آب کانوپی نیشکر، پیکسل‌های نامطمئن خاکستری",
             x=0.99, ha="right", fontsize=16, fontweight="bold")
fig.savefig(FIG / "fig4-fa-pixel-maps-cwc.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# peak-season CWC + CCC side by side
grids, ab, inside, ab_frac = load_map("2020-08-28")
fig, axes = plt.subplots(1, 2, figsize=(14, 6.5))
for ax, key, title, vmax, cmap in [
        (axes[1], "cwc", "آب کانوپی CWC (kg/m²)", 1.2, "YlGnBu"),
        (axes[0], "ccc", "کلروفیل کانوپی CCC (g/m²)", 2.0, "YlGn")]:
    g = grids[key][sl_r, sl_c].copy(); g[ab[sl_r, sl_c]] = np.nan
    ax.imshow(np.where(ab[sl_r, sl_c], 0.75, 1.0),
              cmap=ListedColormap(["#bdbdbd", "white"]), vmin=0.7, vmax=1)
    im = ax.imshow(g, cmap=cmap, vmin=0, vmax=vmax)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_title(title, loc="right", fontsize=13)
    fig.colorbar(im, ax=ax, shrink=0.9)
fig.suptitle(f"نقشه پیکسلی اوج فصل (۲۰۲۰-۰۸-۲۸)، پیکسل ردشده خاکستری، {num(ab_frac*100,0)} درصد",
             x=0.99, ha="right", fontsize=15, fontweight="bold")
fig.savefig(FIG / "fig5-fa-pixel-peak-cwc-ccc.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# seasonal + abstention over 96 dates
bd = by_date.copy(); bd["date"] = pd.to_datetime(bd["date"])
fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True)
axes[0].plot(bd.date, bd.cwc_farmmean, color="#8a8d93", ls="--", lw=1.8,
             label="میانگین طیف مزرعه")
axes[0].plot(bd.date, bd.cwc_pixel, color="#146c43", lw=2.4, label="پیکسلی")
axes[0].plot(bd.date, bd.cwc_sl2p, color="#b02a37", ls=":", lw=2,
             label="SL2P (نه حقیقت زمینی)")
axes[0].set_ylabel("آب کانوپی CWC (kg/m²)"); axes[0].grid(alpha=.25)
axes[0].legend(fontsize=10, loc="upper left")
axes[1].bar(bd.date, bd.abstain_frac * 100, width=4, color="#5b8db8")
axes[1].annotate("روز غبار", xy=(pd.Timestamp("2020-09-02"),
                 bd.loc[bd.date == "2020-09-02", "abstain_frac"].iloc[0] * 100),
                 xytext=(8, 6), textcoords="offset points", fontsize=11)
axes[1].set_ylabel("پیکسل ردشده (٪)"); axes[1].grid(alpha=.25)
fig.suptitle("اجرای پیکسلی هر ۹۶ تاریخ: مسیر فصلی و نرخ رد پیکسل نامطمئن",
             x=0.99, ha="right", fontsize=15, fontweight="bold")
fig.tight_layout()
fig.savefig(FIG / "fig6-fa-pixel-seasonal-abstention.png", dpi=200)
plt.close(fig)
print("maps done")
