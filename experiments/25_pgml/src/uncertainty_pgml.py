#!/usr/bin/env python3
"""PGML uncertainty layer (Exp25, stream 3).

Physics-guided machine learning architecture: MLP ensemble gives the point
estimate; the PROSAIL LUT neighbour distribution gives the uncertainty.
For every query spectrum we compute, against a reference synthetic LUT
(shape distance, 40 neighbours, inverse-distance weights, as Exp20):

  sd_lut   weighted sd of neighbour CWC (ill-posedness: spectrally similar
           scenarios disagreeing on CWC)
  dist     spectral distance to nearest neighbour (out-of-domain signal)
  q05/q95  weighted neighbour quantiles
  disagree |MLP - LUT| point-estimate disagreement
  ens_sd   MLP ensemble spread

Expected-RMSE model (non-negative least squares, clean+stress equal weight):
  E[err^2] = a*sd_lut^2 + b*max(dist-0.05,0)^2 + c*ens_sd^2
             + d*disagree^2 + e
90% interval centred on the MLP estimate, half-width
  h = alpha*rmse_hat + beta*(q95-q05)/2 + gamma*max(dist-0.05,0)
with (alpha, beta, gamma) grid-calibrated for ~90% coverage in BOTH the
clean and stress blocks (distance term widens only out-of-domain spectra).
Three-level flag on expected RMSE: good <=0.12, caution <=0.18,
uncertain >0.18 kg/m2 (Exp20 tiers, kept). No masking: every valid
spectrum keeps its value, interval and flag.

Calibration protocol (honest splits): train MLP ensemble on train split,
calibrate uncertainty coefficients on a disjoint calibration split
(clean + spectral stress), evaluate once on a locked test split
(clean + stress). Comparators: LUT-only uncertainty (Exp20 coefficients,
LUT point estimate, widened neighbour interval) and ensemble-only sigma.

CLI
  calibrate --dataset lut.npz [--seed N] [--members 6]
      Trains the Exp22 spectra+indices MLP ensemble, calibrates, evaluates,
      writes outputs/uncertainty_calibration.json/.csv, real-protocol CSV
      and the Persian figure. Dataset npz needs x (n,10), y (n,5) with
      y cols [Cw, Cab, CWC, CCC, LAI] (v2 final_mix / v3 / v3.1 format).
  apply --dataset lut.npz --calibration outputs/uncertainty_calibration.json
        --spectra queries.npz --mlp-pred preds.npy [--ens-sd sd.npy]
        --out out.npz
      queries.npz needs x (n,10); preds (n,) CWC or (n,3) CWC/CCC/LAI.
      Writes value, rmse_hat, flag, lo90, hi90, sd_lut, dist for all rows.

Synthetic calibration only; no field-coverage claim. SL2P is not truth.
"""
import argparse, importlib.util, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import nnls

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/25_pgml"
EXP20 = REPO / "experiments/20_domain_gap_repair"
EXP22 = REPO / "experiments/22_mlp_hybrid"
sys.path.insert(0, str(EXP20 / "src"))
from common20 import BANDS, load_real, lut_predict  # noqa: E402

_spec = importlib.util.spec_from_file_location("mh", EXP22 / "src/mlp_hybrid.py")
mh = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(mh)

SEED = 20261228
TIERS = (0.12, 0.18)
DIST0 = 0.05
# Exp20 LUT-only comparator coefficients
LUT_ONLY = dict(a=0.8692561870991526, b=0.33783057913366094,
                c=0.0005620671966496232, k=0.4)
TARGET_COL = {"cwc": 2, "ccc": 3}


# ---------------- neighbour features ----------------
def neighbour_features(x_ref, y_ref, xq, target="cwc"):
    """LUT neighbour distribution features for query spectra."""
    col = TARGET_COL[target]
    pred, sd, dist, idx, d = lut_predict(x_ref, y_ref, xq, "shape")
    w = 1.0 / (d + 1e-6); w /= w.sum(1, keepdims=True)
    yn = y_ref[idx][:, :, col]
    return dict(lut_pred=pred[:, col], sd_lut=sd[:, col], dist=dist,
                q05=mh.weighted_quantile(yn, w, .05),
                q25=mh.weighted_quantile(yn, w, .25),
                q75=mh.weighted_quantile(yn, w, .75),
                q95=mh.weighted_quantile(yn, w, .95))


def design(feat, mlp_pred, ens_sd):
    """Variance-model design matrix (all terms are squares / constant)."""
    return np.column_stack([
        feat["sd_lut"] ** 2,
        np.maximum(feat["dist"] - DIST0, 0) ** 2,
        np.asarray(ens_sd, float) ** 2,
        (np.asarray(mlp_pred, float) - feat["lut_pred"]) ** 2,
        np.ones(len(feat["dist"])),
    ])


COEF_NAMES = ["a_sd_lut2", "b_dist2", "c_ens_sd2", "d_disagree2", "e_const"]


def fit_expected_rmse(blocks):
    """blocks: list of (design, err). Equal total weight per block, NNLS."""
    Xs, ys = [], []
    n0 = len(blocks[0][1])
    for X, err in blocks:
        w = np.sqrt(n0 / len(err))
        Xs.append(X * w); ys.append(err ** 2 * w)
    coef, _ = nnls(np.vstack(Xs), np.concatenate(ys))
    return coef


def rmse_hat(coef, X):
    return np.sqrt(np.maximum(X @ coef, 0.0))


def flag_of(rmse):
    return np.where(rmse <= TIERS[0], 0, np.where(rmse <= TIERS[1], 1, 2))


def interval(mlp_pred, feat, rhat, alpha, beta, gamma=0.0):
    half = (alpha * rhat + beta * (feat["q95"] - feat["q05"]) / 2.0
            + gamma * np.maximum(feat["dist"] - DIST0, 0))
    return np.maximum(mlp_pred - half, 0.0), mlp_pred + half


def calibrate_interval(blocks):
    """blocks: list of (mlp_pred, feat, rhat, truth). Grid (alpha,beta)
    minimising |coverage-0.90| pooled over blocks, then median width."""
    best = None
    for alpha in np.arange(0.0, 2.01, 0.1):
        for beta in np.arange(0.0, 1.51, 0.1):
            for gamma in np.arange(0.0, 2.01, 0.2):
                covs, widths = [], []
                for pred, feat, rhat, truth in blocks:
                    lo, hi = interval(pred, feat, rhat, alpha, beta, gamma)
                    covs.append(np.mean((truth >= lo) & (truth <= hi)))
                    widths.append(np.median(hi - lo))
                cov = float(np.mean(covs)); width = float(np.mean(widths))
                # coverage must hold per block, not only pooled
                score = (float(np.sum(np.abs(np.array(covs) - 0.90))), width)
                if best is None or score < best[0]:
                    best = (score, float(alpha), float(beta), float(gamma), cov, width)
    _, alpha, beta, gamma, cov, width = best
    return alpha, beta, gamma, cov, width


def class_stats(err, flag):
    out = []
    for k in range(3):
        m = flag == k
        out.append(dict(flag=k, share=float(m.mean()) if len(m) else 0.0,
                        rmse=float(np.sqrt(np.mean(err[m] ** 2))) if m.any() else float("nan"),
                        mae=float(np.abs(err[m]).mean()) if m.any() else float("nan"),
                        bias=float(err[m].mean()) if m.any() else float("nan")))
    return out


def evaluate(pred, truth, lo, hi, flag):
    err = pred - truth
    return dict(rmse=float(np.sqrt(np.mean(err ** 2))),
                mae=float(np.abs(err).mean()), bias=float(err.mean()),
                coverage90=float(np.mean((truth >= lo) & (truth <= hi))),
                width_med=float(np.median(hi - lo)),
                classes=class_stats(err, flag))


# ---------------- ensemble ----------------
def train_ensemble(x_tr, y_tr, queries, members=6, seed=SEED):
    """Exp22 best config: spectra+indices MLP (192,96), ensemble of seeds.
    queries: dict name -> spectra. Returns {name: (mean (n,3), sd (n,3))}."""
    cfg = dict(hidden=(192, 96), alpha=0.03, lr=0.001)
    Xtr = mh.build_features(x_tr, None, "spectra_idx")
    Xq = [mh.build_features(queries[k], None, "spectra_idx") for k in queries]
    acc = {k: [] for k in queries}; infos = []
    for s in range(members):
        preds, info = mh.fit_predict_mlp(cfg, seed + s, Xtr, y_tr[:, 2:5], Xq)
        infos.append(info)
        for k, p in zip(queries, preds):
            acc[k].append(p)
        print("member", s, info, flush=True)
    return {k: (np.stack(v).mean(0), np.stack(v).std(0)) for k, v in acc.items()}, infos


# ---------------- calibration run ----------------
def run_calibrate(dataset, seed=SEED, members=6, out_dir=None):
    t0 = time.time()
    out_dir = Path(out_dir) if out_dir else EXP / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    z = np.load(dataset); x, y = z["x"], z["y"]
    rng = np.random.default_rng(seed); idx = rng.permutation(len(x))
    n_tr = int(0.70 * len(x)); n_ca = int(0.15 * len(x))
    tr, ca, te = idx[:n_tr], idx[n_tr:n_tr + n_ca], idx[n_tr + n_ca:]
    print("dataset", dataset, x.shape, "split", len(tr), len(ca), len(te), flush=True)

    stress_ca = mh.stress_spectra(x[ca], np.random.default_rng(seed + 1))
    stress_te = mh.stress_spectra(x[te], np.random.default_rng(seed + 2))
    m_real = load_real(); X_real = m_real[BANDS].to_numpy(float)
    queries = {"calib": x[ca], "test": x[te], "real": X_real}
    for k, v in stress_ca.items():
        queries[f"calib_stress_{k}"] = v
    for k, v in stress_te.items():
        queries[f"test_stress_{k}"] = v
    cache = out_dir / f"uncertainty_ensemble_cache_{Path(dataset).stem}_s{seed}_m{members}.npz"
    if cache.exists():
        cz = np.load(cache)
        ens = {k: (cz[k + "__mean"], cz[k + "__sd"]) for k in queries}
        infos = []
        print("loaded ensemble cache", cache, flush=True)
    else:
        ens, infos = train_ensemble(x[tr], y[tr], queries, members, seed)
        np.savez(cache, **{f"{k}__mean": v[0] for k, v in ens.items()},
                 **{f"{k}__sd": v[1] for k, v in ens.items()})

    results, rows = {}, []
    calib_out = dict(seed=seed, tiers=list(TIERS), dist0=DIST0,
                     dataset=str(dataset), members=members, targets={})
    for target in ["cwc", "ccc"]:
        col = TARGET_COL[target]; j = col - 2
        def block(name, truth_idx):
            pred, esd = ens[name][0][:, j], ens[name][1][:, j]
            feat = neighbour_features(x[tr], y[tr], queries[name], target)
            return dict(pred=pred, ens_sd=esd, feat=feat,
                        truth=y[truth_idx, col],
                        X=design(feat, pred, esd))
        ca_clean = block("calib", ca)
        ca_stress = [block(f"calib_stress_{k}", ca) for k in stress_ca]
        te_clean = block("test", te)
        te_stress = [block(f"test_stress_{k}", te) for k in stress_te]

        def pool(blks):
            return dict(pred=np.concatenate([b["pred"] for b in blks]),
                        ens_sd=np.concatenate([b["ens_sd"] for b in blks]),
                        truth=np.concatenate([b["truth"] for b in blks]),
                        X=np.vstack([b["X"] for b in blks]),
                        feat={k: np.concatenate([b["feat"][k] for b in blks])
                              for k in blks[0]["feat"]})
        ca_pool, te_pool = pool(ca_stress), pool(te_stress)

        # PGML expected-RMSE + interval, calibrated on calib clean+stress
        coef = fit_expected_rmse([
            (ca_clean["X"], ca_clean["pred"] - ca_clean["truth"]),
            (ca_pool["X"], ca_pool["pred"] - ca_pool["truth"])])
        for b in [ca_clean, ca_pool, te_clean, te_pool]:
            b["rhat"] = rmse_hat(coef, b["X"]); b["flag"] = flag_of(b["rhat"])
        alpha, beta, gamma, cov_ca, wid_ca = calibrate_interval([
            (ca_clean["pred"], ca_clean["feat"], ca_clean["rhat"], ca_clean["truth"]),
            (ca_pool["pred"], ca_pool["feat"], ca_pool["rhat"], ca_pool["truth"])])
        # ensemble-only comparator: E[err^2]=c*ens_sd^2+e
        Xens = lambda b: np.column_stack([b["ens_sd"] ** 2, np.ones(len(b["ens_sd"]))])
        coef_ens = fit_expected_rmse([
            (Xens(ca_clean), ca_clean["pred"] - ca_clean["truth"]),
            (Xens(ca_pool), ca_pool["pred"] - ca_pool["truth"])])

        res = {}
        for cond, b in [("clean", te_clean), ("stress", te_pool)]:
            lo, hi = interval(b["pred"], b["feat"], b["rhat"], alpha, beta, gamma)
            res[f"pgml_{cond}"] = evaluate(b["pred"], b["truth"], lo, hi, b["flag"])
            # LUT-only: Exp20 coefficients + widened neighbour interval
            r_lut = np.sqrt(LUT_ONLY["a"] * b["feat"]["sd_lut"] ** 2
                            + LUT_ONLY["b"] * np.maximum(b["feat"]["dist"] - DIST0, 0) ** 2
                            + LUT_ONLY["c"])
            delta = LUT_ONLY["k"] * np.maximum(b["feat"]["dist"] - DIST0, 0)
            res[f"lut_only_{cond}"] = evaluate(
                b["feat"]["lut_pred"], b["truth"],
                np.maximum(b["feat"]["q05"] - delta, 0), b["feat"]["q95"] + delta,
                flag_of(r_lut))
            # ensemble-only sigma
            r_ens = rmse_hat(coef_ens, Xens(b))
            res[f"ens_only_{cond}"] = evaluate(
                b["pred"], b["truth"], np.maximum(b["pred"] - 1.645 * r_ens, 0),
                b["pred"] + 1.645 * r_ens, flag_of(r_ens))
            for method in ["pgml", "lut_only", "ens_only"]:
                r = res[f"{method}_{cond}"]
                row = dict(target=target, method=method, condition=cond,
                           rmse=r["rmse"], mae=r["mae"], bias=r["bias"],
                           coverage90=r["coverage90"], width_med=r["width_med"])
                for c in r["classes"]:
                    row[f"flag{c['flag']}_share"] = c["share"]
                    row[f"flag{c['flag']}_rmse"] = c["rmse"]
                rows.append(row)
        results[target] = res
        calib_out["targets"][target] = dict(
            coef=dict(zip(COEF_NAMES, [float(c) for c in coef])),
            interval_alpha=alpha, interval_beta=beta, interval_gamma=gamma,
            calib_coverage=cov_ca, calib_width_med=wid_ca,
            ens_only_coef=[float(c) for c in coef_ens],
            test=res)
        print(target, "coef", np.round(coef, 4), "alpha/beta/gamma", alpha, beta, gamma, flush=True)
        for k, r in res.items():
            print(" ", k, "rmse", round(r["rmse"], 4), "cov", round(r["coverage90"], 3),
                  "width", round(r["width_med"], 3),
                  "class_rmse", [round(c["rmse"], 3) for c in r["classes"]],
                  "shares", [round(c["share"], 3) for c in r["classes"]], flush=True)

    # ---- real protocol (farm spectra, all dates; sample dates highlighted)
    pred_r, esd_r = ens["real"][0][:, 0], ens["real"][1][:, 0]
    feat_r = neighbour_features(x[tr], y[tr], X_real, "cwc")
    coef = np.array([calib_out["targets"]["cwc"]["coef"][k] for k in COEF_NAMES])
    rhat_r = rmse_hat(coef, design(feat_r, pred_r, esd_r))
    flag_r = flag_of(rhat_r)
    lo_r, hi_r = interval(pred_r, feat_r, rhat_r,
                          calib_out["targets"]["cwc"]["interval_alpha"],
                          calib_out["targets"]["cwc"]["interval_beta"],
                          calib_out["targets"]["cwc"]["interval_gamma"])
    d = m_real[["date", "farm", "ndvi"]].copy()
    d["cwc_mlp"], d["rmse_hat"], d["flag"] = pred_r, rhat_r, flag_r
    d["width90"], d["sd_lut"], d["dist"] = hi_r - lo_r, feat_r["sd_lut"], feat_r["dist"]
    real_rows = []
    def share_row(label, sub):
        return dict(scope=label, n=len(sub), cwc_mean=float(sub.cwc_mlp.mean()),
                    good=float((sub.flag == 0).mean()),
                    caution=float((sub.flag == 1).mean()),
                    uncertain=float((sub.flag == 2).mean()),
                    width_med=float(sub.width90.median()),
                    rmse_hat_med=float(sub.rmse_hat.median()))
    real_rows.append(share_row("all_dates_farms", d))
    for date, label in [("2020-03-01", "season_start"), ("2020-08-28", "peak"),
                        ("2020-09-02", "dust"), ("2020-10-17", "autumn")]:
        real_rows.append(share_row(f"{label}_{date}", d[d.date == date]))
    real_df = pd.DataFrame(real_rows)
    print(real_df.round(3).to_string(index=False), flush=True)

    calib_out.update(runtime_s=round(time.time() - t0, 1),
                     train_infos=infos,
                     env=dict(python=sys.version.split()[0],
                              numpy=np.__version__, pandas=pd.__version__),
                     real_protocol=real_rows,
                     note="Synthetic calibration only; no field coverage claim. "
                          "SL2P comparison only. No masking.")
    json.dump(calib_out, open(out_dir / "uncertainty_calibration.json", "w"), indent=1)
    pd.DataFrame(rows).to_csv(out_dir / "uncertainty_calibration.csv", index=False)
    real_df.to_csv(out_dir / "uncertainty_real_protocol.csv", index=False)
    make_figure(results, real_df, EXP / "figures" / "fig_unc_pgml_calibration.png")
    print("done", calib_out["runtime_s"], "s ->", out_dir, flush=True)
    return calib_out


def make_figure(results, real_df, path):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.font_manager as fm
    import matplotlib.pyplot as plt
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts / f).exists():
            fm.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"
    plt.rcParams["axes.unicode_minus"] = False
    res = results["cwc"]
    fig, axes = plt.subplots(2, 2, figsize=(15, 11))
    fig.suptitle("عدم‌قطعیت PGML: برآورد با MLP، اعتماد با همسایه‌های فیزیکی PROSAIL",
                 fontsize=17, fontweight="bold", x=0.98, ha="right")
    # 1) flag class actual RMSE, clean vs stress (PGML)
    ax = axes[0, 1]
    labels = ["خوب", "قابل‌استفاده\nبا احتیاط", "نامطمئن"]; xx = np.arange(3)
    for cond, col, lab, off in [("clean", "#146c43", "سنتتیک پاک", -0.19),
                                ("stress", "#b02a37", "طیف خراب‌شده (تنش)", 0.19)]:
        vals = [c["rmse"] for c in res[f"pgml_{cond}"]["classes"]]
        bars = ax.bar(xx + off, vals, 0.38, color=col, label=lab)
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.006, f"{v:.3f}",
                    ha="center", fontsize=11, fontweight="bold")
    for tier in TIERS:
        ax.axhline(tier, color="gray", ls="--", lw=1)
        ax.text(2.45, tier + 0.004, f"مرز {tier}", fontsize=10, color="gray")
    ax.set_xticks(xx); ax.set_xticklabels(labels, fontsize=12)
    ax.set_ylabel("خطای واقعی در شبیه‌سازی RMSE (kg/m²)", fontsize=12)
    ax.set_title("۱) فلگ سه‌سطحی خطای کم را از خطای زیاد جدا می‌کند",
                 loc="right", fontsize=14, fontweight="bold")
    ax.grid(axis="y", alpha=.25); ax.legend(fontsize=11); ax.set_ylim(0, 0.30)
    # 2) coverage + width by method
    ax = axes[0, 0]
    methods = [("pgml", "PGML\n(MLP+همسایه)"), ("lut_only", "فقط LUT"),
               ("ens_only", "فقط پراکندگی\nآنسامبل")]
    xx = np.arange(3)
    for cond, col, lab, off in [("clean", "#146c43", "پاک", -0.19),
                                ("stress", "#b02a37", "تنش", 0.19)]:
        vals = [res[f"{m}_{cond}"]["coverage90"] * 100 for m, _ in methods]
        bars = ax.bar(xx + off, vals, 0.38, color=col, label=lab)
        for bar, v, (m, _) in zip(bars, vals, methods):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 1.5,
                    f"{v:.0f}٪\nپهنا {res[f'{m}_{cond}']['width_med']:.2f}",
                    ha="center", fontsize=10, fontweight="bold")
    ax.axhline(90, color="gray", ls="--", lw=1)
    ax.set_xticks(xx); ax.set_xticklabels([l for _, l in methods], fontsize=12)
    ax.set_ylabel("پوشش بازه ۹۰٪ در شبیه‌سازی (٪)", fontsize=12)
    ax.set_title("۲) پوشش بازه و پهنای آن (عدد زیر درصد)",
                 loc="right", fontsize=14, fontweight="bold")
    ax.grid(axis="y", alpha=.25); ax.legend(fontsize=11, loc="lower left"); ax.set_ylim(0, 118)
    # 3) point RMSE by method
    ax = axes[1, 1]
    for cond, col, lab, off in [("clean", "#146c43", "پاک", -0.19),
                                ("stress", "#b02a37", "تنش", 0.19)]:
        vals = [res[f"{m}_{cond}"]["rmse"] for m, _ in methods]
        bars = ax.bar(xx + off, vals, 0.38, color=col, label=lab)
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.004, f"{v:.3f}",
                    ha="center", fontsize=11, fontweight="bold")
    ax.set_xticks(xx); ax.set_xticklabels([l for _, l in methods], fontsize=12)
    ax.set_ylabel("خطای برآورد آب کانوپی RMSE (kg/m²)", fontsize=12)
    ax.set_title("۳) خطای خود برآورد: MLP جلوتر از LUT",
                 loc="right", fontsize=14, fontweight="bold")
    ax.grid(axis="y", alpha=.25); ax.legend(fontsize=11); ax.set_ylim(0, 0.20)
    # 4) real flag shares
    ax = axes[1, 0]
    names = {"all_dates_farms": "همه تاریخ‌ها", "season_start_2020-03-01": "آغاز فصل",
             "peak_2020-08-28": "اوج فصل", "dust_2020-09-02": "روز غبار",
             "autumn_2020-10-17": "پاییز"}
    sub = real_df.set_index("scope").loc[list(names)]
    yy = np.arange(len(sub))[::-1]; left = np.zeros(len(sub))
    for col_name, color, lab in [("good", "#2e7d32", "خوب"),
                                 ("caution", "#f9a825", "با احتیاط"),
                                 ("uncertain", "#c62828", "نامطمئن")]:
        vals = sub[col_name].to_numpy() * 100
        ax.barh(yy, vals, left=left, color=color, label=lab)
        for yv, v, l in zip(yy, vals, left):
            if v > 6:
                ax.text(l + v / 2, yv, f"{v:.0f}٪", ha="center", va="center",
                        fontsize=11, fontweight="bold", color="white")
        left += vals
    for yv, (_, r) in zip(yy, sub.iterrows()):
        ax.text(102, yv, f"پهنای بازه: {r.width_med:.2f}", va="center", fontsize=11)
    ax.set_yticks(yy); ax.set_yticklabels(list(names.values()), fontsize=12)
    ax.set_xlabel("سهم مزرعه‌ها (٪)؛ هیچ مقداری حذف نشده", fontsize=12)
    ax.set_title("۴) داده واقعی: فقط فلگ، بدون حذف",
                 loc="right", fontsize=14, fontweight="bold")
    ax.set_xlim(0, 128); ax.legend(fontsize=11, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3)
    fig.text(0.98, 0.01,
             "«همسایه» یعنی ۴۰ سناریوی شبیه‌سازی PROSAIL با طیف نزدیک به طیف مزرعه، نه مزرعه‌های اطراف. "
             "تنش یعنی طیف سنتتیک را عمداً با نویز، خطای کالیبراسیون، مه/غبار و کجی خراب کردیم. "
             "همه خطاها و پوشش‌ها در شبیه‌سازی‌اند؛ ادعای دقت یا پوشش مزرعه‌ای نیست.",
             ha="right", fontsize=11, wrap=True)
    fig.tight_layout(rect=[0, 0.04, 1, 0.96])
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150); plt.close(fig)
    print("figure", path, flush=True)


# ---------------- apply ----------------
def run_apply(dataset, calibration, spectra, mlp_pred, ens_sd, out):
    z = np.load(dataset); x_ref, y_ref = z["x"], z["y"]
    cal = json.load(open(calibration))["targets"]["cwc"]
    coef = np.array([cal["coef"][k] for k in COEF_NAMES])
    xq = np.load(spectra)["x"]
    pred = np.load(mlp_pred)
    pred = pred[:, 0] if pred.ndim == 2 else pred
    esd = np.load(ens_sd) if ens_sd else np.zeros(len(xq))
    esd = esd[:, 0] if np.ndim(esd) == 2 else esd
    feat = neighbour_features(x_ref, y_ref, xq, "cwc")
    rhat = rmse_hat(coef, design(feat, pred, esd))
    lo, hi = interval(pred, feat, rhat, cal["interval_alpha"], cal["interval_beta"],
                      cal.get("interval_gamma", 0.0))
    np.savez(out, cwc=pred, rmse_hat=rhat, flag=flag_of(rhat),
             cwc_lo90=lo, cwc_hi90=hi, sd_lut=feat["sd_lut"],
             dist=feat["dist"], lut_cwc=feat["lut_pred"],
             q05=feat["q05"], q95=feat["q95"])
    print("wrote", out, len(xq), "rows; flag shares",
          [round(float((flag_of(rhat) == k).mean()), 3) for k in range(3)])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--dataset", default=str(EXP20 / "outputs/lut_final_mix.npz"))
    c.add_argument("--seed", type=int, default=SEED)
    c.add_argument("--members", type=int, default=6)
    c.add_argument("--out-dir", default=None)
    a = sub.add_parser("apply")
    a.add_argument("--dataset", required=True)
    a.add_argument("--calibration", required=True)
    a.add_argument("--spectra", required=True)
    a.add_argument("--mlp-pred", required=True)
    a.add_argument("--ens-sd", default=None)
    a.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cmd == "calibrate":
        run_calibrate(args.dataset, args.seed, args.members, args.out_dir)
    else:
        run_apply(args.dataset, args.calibration, args.spectra,
                  args.mlp_pred, args.ens_sd, args.out)


if __name__ == "__main__":
    main()
