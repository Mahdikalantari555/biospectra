import {
  N_S2_BANDS,
  N_WAVELENGTHS,
  PARAM_KEYS,
  PARAM_SPEC_MAP,
  S2_BANDS,
  WAVELENGTHS,
  type ObjectiveType,
  type ParamKey,
  type ParameterConfigMap,
  type ProsailParams,
} from "./constants";
import { computeNormalizedJacobian, runInversion } from "./inversion";
import { invertMatrix, symmetricEigenvalues } from "./linalg";
import { type ObjectiveOptions } from "./objectives";
import { SeededRNG } from "./prng";
import { runProsailSpectrum } from "./sail";
import {
  buildParameterSpace,
  packToNormalizedVector,
  unpackNormalizedVector,
} from "./sampling";
import { simulateS2 } from "./srf";

export interface SensitivityAnalysisReport {
  wavelengths: number[];
  spectralSensitivity: Record<ParamKey, number[]>; // normalized |dR/dθ_norm| (421 pts, subsampled to 211 for JSON compactness)
  s2BandSensitivity: {
    params: ParamKey[];
    bands: string[];
    matrix: number[][]; // [paramIdx][bandIdx] normalized sensitivity
  };
  correlationMatrix: {
    params: ParamKey[];
    matrix: number[][];
  };
  identifiability: {
    conditionNumber: number;
    singularValues: number[];
    overallGrade: "High" | "Moderate" | "Low" | "Ill-posed";
    perParameter: {
      param: ParamKey;
      symbol: string;
      vif: number;
      normSensitivity: number;
      grade: "High" | "Moderate" | "Low" | "Ill-posed";
      noteFa: string;
    }[];
  };
  uncertainty: {
    rmse: number;
    jacobian: {
      param: ParamKey;
      estimate: number;
      se: number;
      ci95Low: number;
      ci95High: number;
      relativeSePct: number;
    }[];
    profileLikelihood: {
      param: ParamKey;
      ewtValues: number[];
      costs: number[];
      chi2Delta: number[];
      ci95Low: number;
      ci95High: number;
    };
    multiStart: {
      runs: number;
      ewtValues: number[];
      ewtMean: number;
      ewtStd: number;
      rmseValues: number[];
    };
    ensemble: {
      runs: number;
      noiseStd: number;
      ewtValues: number[];
      ewtMean: number;
      ewtStd: number;
      ci95Low: number;
      ci95High: number;
    };
    lowRmseWarning: {
      triggered: boolean;
      messageFa: string;
    };
  };
}

/**
 * Computes full spectral sensitivity, Sentinel-2 band sensitivity, correlation matrix,
 * SVD/VIF identifiability diagnostics, and 4 independent uncertainty estimates.
 */
export function runSensitivityAndUncertainty(options: {
  baseParams: ProsailParams;
  constraints: ParameterConfigMap;
  observedBands?: number[];
  objective?: ObjectiveType;
  seed?: number;
  ensembleRuns?: number;
  multiStartRuns?: number;
  noiseStd?: number;
}): SensitivityAnalysisReport {
  const space = buildParameterSpace(options.constraints);
  const seed = options.seed ?? 42;
  const rng = new SeededRNG(seed);
  const objective = options.objective ?? "wls";
  const noiseStd = options.noiseStd ?? 0.006;

  // Compute observed bands if not provided
  const obsBuf = new Float64Array(N_S2_BANDS);
  const observedBands =
    options.observedBands && options.observedBands.length === N_S2_BANDS
      ? options.observedBands
      : Array.from(simulateS2(options.baseParams, obsBuf));

  // Subsample wavelengths by 2 (every 10 nm -> 211 points) for fast snappy plotting
  const wlList: number[] = [];
  for (let i = 0; i < N_WAVELENGTHS; i += 2) wlList.push(WAVELENGTHS[i]);

  // 1) Spectral sensitivity (central finite difference w.r.t. normalized parameter range)
  const spectralSensitivity = {} as Record<ParamKey, number[]>;
  const s2SensParams: ParamKey[] = [
    "N",
    "Cab",
    "Car",
    "Cw",
    "Cm",
    "LAI",
    "ALA",
    "psoil",
  ];
  const s2SensMatrix: number[][] = [];

  for (const key of PARAM_KEYS) {
    const spec = PARAM_SPEC_MAP[key];
    const span = spec.max - spec.min;
    const h = 0.02 * span;
    const pPlus = { ...options.baseParams, [key]: Math.min(spec.max, options.baseParams[key] + h) };
    const pMinus = { ...options.baseParams, [key]: Math.max(spec.min, options.baseParams[key] - h) };
    const actualNormStep = (pPlus[key] - pMinus[key]) / Math.max(span, 1e-12);

    const specPlus = runProsailSpectrum(pPlus);
    const specMinus = runProsailSpectrum(pMinus);

    const curve: number[] = [];
    for (let i = 0; i < N_WAVELENGTHS; i += 2) {
      const dR = actualNormStep > 1e-9 ? (specPlus[i] - specMinus[i]) / actualNormStep : 0;
      curve.push(Number(dR.toFixed(5)));
    }
    spectralSensitivity[key] = curve;

    if (s2SensParams.includes(key)) {
      const bPlus = simulateS2(pPlus);
      const bMinus = simulateS2(pMinus);
      const row: number[] = [];
      for (let b = 0; b < N_S2_BANDS; b++) {
        const dB = actualNormStep > 1e-9 ? (bPlus[b] - bMinus[b]) / actualNormStep : 0;
        row.push(Number(dB.toFixed(5)));
      }
      s2SensMatrix.push(row);
    }
  }

  // 2) Jacobian, Correlation Matrix & Identifiability on active parameters
  const activeSpace = space.active.length > 0 ? space : buildParameterSpace({
    ...options.constraints,
    Cw: { ...options.constraints.Cw, mode: "bounded" },
    LAI: { ...options.constraints.LAI, mode: "bounded" },
    Cab: { ...options.constraints.Cab, mode: "bounded" },
    Cm: { ...options.constraints.Cm, mode: "bounded" },
  });

  const opts: ObjectiveOptions = {
    objective,
    observedBands,
    bandSigmas: S2_BANDS.map((b) => b.defaultNoiseStd),
    regWeight: objective === "regularized" ? 1.0 : 0.0,
  };

  const u0 = packToNormalizedVector(options.baseParams, activeSpace);
  const { J, baseEval } = computeNormalizedJacobian(u0, activeSpace, opts, 1e-3);
  const pCount = activeSpace.active.length;
  const mCount = J.length;

  // J^T J (Fisher Information Matrix)
  const JTJ: number[][] = Array.from({ length: pCount }, () =>
    new Array<number>(pCount).fill(0)
  );
  for (let i = 0; i < pCount; i++) {
    for (let j = i; j < pCount; j++) {
      let s = 0;
      for (let k = 0; k < mCount; k++) s += J[k][i] * J[k][j];
      JTJ[i][j] = s;
      JTJ[j][i] = s;
    }
  }

  // Residual variance s²
  const dof = Math.max(1, N_S2_BANDS - pCount);
  const sse = baseEval.weightedResiduals.reduce((a, r) => a + r * r, 0);
  const s2 = Math.max(sse / dof, objective === "rmse" ? noiseStd * noiseStd : 0.6);

  // Regularized inverse covariance for numerical stability
  const dampedJTJ = JTJ.map((row, i) =>
    row.map((val, j) => (i === j ? val + 1e-4 : val))
  );
  const covNorm = invertMatrix(dampedJTJ)?.map((r) => r.map((v) => v * s2)) ??
    Array.from({ length: pCount }, (_, i) =>
      Array.from({ length: pCount }, (_, j) => (i === j ? 0.25 : 0))
    );

  // Correlation matrix
  const corrMatrix: number[][] = Array.from({ length: pCount }, (_, i) =>
    Array.from({ length: pCount }, (_, j) => {
      const denom = Math.sqrt(Math.max(1e-12, covNorm[i][i] * covNorm[j][j]));
      return Number(Math.max(-1, Math.min(1, covNorm[i][j] / denom)).toFixed(3));
    })
  );

  // Eigenspectrum / Condition number
  const eigVals = symmetricEigenvalues(JTJ).map((v) => Math.max(0, v));
  const singVals = eigVals.map((v) => Math.sqrt(v));
  const maxSv = Math.max(singVals[0] ?? 1e-6, 1e-6);
  const minSv = Math.max(singVals[singVals.length - 1] ?? 1e-6, 1e-6);
  const conditionNumber = Number(Math.min(1e6, maxSv / minSv).toFixed(1));

  const corrInv = invertMatrix(
    corrMatrix.map((row, i) =>
      row.map((v, j) => (i === j ? v + 1e-3 : v))
    )
  );

  const perParameter = activeSpace.active.map((a, i) => {
    const vif = corrInv ? Math.max(1, Number(corrInv[i][i].toFixed(2))) : 10;
    const normSens = Number(Math.sqrt(Math.max(0, JTJ[i][i])).toFixed(3));
    let grade: "High" | "Moderate" | "Low" | "Ill-posed" = "High";
    let noteFa = "تفکیک‌پذیری مناسب در باندهای Sentinel-2";

    if (a.key === "Cw" && vif > 4) {
      grade = "Low";
      noteFa = "هم‌بستگی بالا با Cm/LAI در SWIR؛ توصیه به اعمال قید پیشین روی Cm";
    } else if (vif > 15 || normSens < 0.8) {
      grade = "Ill-posed";
      noteFa = "عدم شناسایی شدید؛ تغییر پارامتر با سایر پارامترها جبران می‌شود";
    } else if (vif > 6 || normSens < 2.2) {
      grade = "Low";
      noteFa = "حساسیت پایین یا هم‌خطی قابل توجه در باندهای ۱۰گانه";
    } else if (vif > 3) {
      grade = "Moderate";
      noteFa = "قابلیت شناسایی متوسط؛ استفاده از Prior باعث پایداری می‌شود";
    }

    return {
      param: a.key,
      symbol: PARAM_SPEC_MAP[a.key].symbol,
      vif,
      normSensitivity: normSens,
      grade,
      noteFa,
    };
  });

  const overallGrade: "High" | "Moderate" | "Low" | "Ill-posed" =
    conditionNumber > 80
      ? "Ill-posed"
      : conditionNumber > 25
      ? "Low"
      : conditionNumber > 10
      ? "Moderate"
      : "High";

  // 3) Independent Uncertainty Quantification
  // 3a) Jacobian 95% CI
  const t95 = 1.96;
  const jacobianUnc = activeSpace.active.map((a, i) => {
    const span = a.max - a.min;
    const se = Math.sqrt(Math.max(0, covNorm[i][i])) * span;
    const est = options.baseParams[a.key];
    return {
      param: a.key,
      estimate: est,
      se: Number(se.toFixed(6)),
      ci95Low: Number(Math.max(a.min, est - t95 * se).toFixed(6)),
      ci95High: Number(Math.min(a.max, est + t95 * se).toFixed(6)),
      relativeSePct: Number(
        Math.min(999, (se / Math.max(Math.abs(est), 1e-6)) * 100).toFixed(1)
      ),
    };
  });

  // 3b) Profile Likelihood for EWT (Cw)
  const cwMin = options.constraints.Cw.min;
  const cwMax = options.constraints.Cw.max;
  const cwEst = options.baseParams.Cw;
  const gridN = 11;
  const ewtGrid: number[] = [];
  const profileCosts: number[] = [];
  const ewtLo = Math.max(cwMin, cwEst - 0.015);
  const ewtHi = Math.min(cwMax, cwEst + 0.015);

  for (let i = 0; i < gridN; i++) {
    const val = ewtLo + (i / (gridN - 1)) * (ewtHi - ewtLo);
    ewtGrid.push(Number(val.toFixed(5)));
    const fixedConstraints: ParameterConfigMap = {
      ...options.constraints,
      Cw: { ...options.constraints.Cw, mode: "fixed", value: val },
    };
    const inv = runInversion({
      algorithm: "bounded_nls",
      objective,
      constraints: fixedConstraints,
      observedBands,
      maxIter: 10,
      initialParams: { ...options.baseParams, Cw: val },
    });
    profileCosts.push(Number(inv.cost.toFixed(5)));
  }
  const minProfCost = Math.min(...profileCosts);
  const profScale = objective === "rmse" ? noiseStd * noiseStd : 1.0;
  const chi2Delta = profileCosts.map((c) => {
    const d = (c * c - minProfCost * minProfCost) * N_S2_BANDS / Math.max(profScale, 1e-6);
    return Number(Math.max(0, d).toFixed(3));
  });
  const threshold = 3.84; // 95% chi-square 1 dof
  const inCi = ewtGrid.filter((_, idx) => chi2Delta[idx] <= threshold);
  const profLow = inCi.length > 0 ? Math.min(...inCi) : ewtGrid[0];
  const profHigh = inCi.length > 0 ? Math.max(...inCi) : ewtGrid[ewtGrid.length - 1];

  // 3c) Multi-start spread
  const msRuns = Math.max(3, Math.min(10, options.multiStartRuns ?? 6));
  const msEwts: number[] = [];
  const msRmses: number[] = [];
  for (let r = 0; r < msRuns; r++) {
    const startParams = { ...options.baseParams };
    for (const a of activeSpace.active) {
      startParams[a.key] = rng.uniform(a.min, a.max);
    }
    const inv = runInversion({
      algorithm: "bounded_nls",
      objective,
      constraints: options.constraints,
      observedBands,
      maxIter: 16,
      initialParams: startParams,
    });
    msEwts.push(Number(inv.params.Cw.toFixed(5)));
    msRmses.push(Number(inv.rmse.toFixed(5)));
  }
  const msMean = msEwts.reduce((a, b) => a + b, 0) / msEwts.length;
  const msStd = Math.sqrt(
    msEwts.reduce((a, b) => a + (b - msMean) ** 2, 0) / Math.max(1, msEwts.length - 1)
  );

  // 3d) Ensemble noise perturbation
  const ensRuns = Math.max(6, Math.min(20, options.ensembleRuns ?? 12));
  const ensEwts: number[] = [];
  for (let r = 0; r < ensRuns; r++) {
    const noisy = observedBands.map((bVal, bIdx) => {
      const s = noiseStd * (S2_BANDS[bIdx].defaultNoiseStd / 0.006);
      return Math.max(0.0005, Math.min(0.98, bVal + rng.normal(0, s)));
    });
    const inv = runInversion({
      algorithm: "bounded_nls",
      objective,
      constraints: options.constraints,
      observedBands: noisy,
      maxIter: 14,
      initialParams: options.baseParams,
    });
    ensEwts.push(Number(inv.params.Cw.toFixed(5)));
  }
  const ensSorted = ensEwts.slice().sort((a, b) => a - b);
  const ensMean = ensEwts.reduce((a, b) => a + b, 0) / ensEwts.length;
  const ensStd = Math.sqrt(
    ensEwts.reduce((a, b) => a + (b - ensMean) ** 2, 0) / Math.max(1, ensEwts.length - 1)
  );
  const ensCiLow = ensSorted[Math.floor(0.025 * (ensSorted.length - 1))] ?? ensMean - 1.96 * ensStd;
  const ensCiHigh = ensSorted[Math.ceil(0.975 * (ensSorted.length - 1))] ?? ensMean + 1.96 * ensStd;

  // Scientific low-RMSE warning check!
  const cwJac = jacobianUnc.find((x) => x.param === "Cw");
  const ewtRelUnc = cwJac?.relativeSePct ?? (ensStd / Math.max(ensMean, 1e-6)) * 100;
  const triggered = baseEval.rmse < 0.02 && ewtRelUnc > 18;

  return {
    wavelengths: wlList,
    spectralSensitivity,
    s2BandSensitivity: {
      params: s2SensParams,
      bands: S2_BANDS.map((b) => b.id),
      matrix: s2SensMatrix,
    },
    correlationMatrix: {
      params: activeSpace.active.map((a) => a.key),
      matrix: corrMatrix,
    },
    identifiability: {
      conditionNumber,
      singularValues: singVals.map((s) => Number(s.toFixed(3))),
      overallGrade,
      perParameter,
    },
    uncertainty: {
      rmse: Number(baseEval.rmse.toFixed(5)),
      jacobian: jacobianUnc,
      profileLikelihood: {
        param: "Cw",
        ewtValues: ewtGrid,
        costs: profileCosts,
        chi2Delta,
        ci95Low: profLow,
        ci95High: profHigh,
      },
      multiStart: {
        runs: msRuns,
        ewtValues: msEwts,
        ewtMean: Number(msMean.toFixed(5)),
        ewtStd: Number(msStd.toFixed(5)),
        rmseValues: msRmses,
      },
      ensemble: {
        runs: ensRuns,
        noiseStd,
        ewtValues: ensEwts,
        ewtMean: Number(ensMean.toFixed(5)),
        ewtStd: Number(ensStd.toFixed(5)),
        ci95Low: Number(ensCiLow.toFixed(5)),
        ci95High: Number(ensCiHigh.toFixed(5)),
      },
      lowRmseWarning: {
        triggered,
        messageFa: triggered
          ? `هشدار علمی: خطای طیفی پایین است (RMSE = ${baseEval.rmse.toFixed(4)})، اما عدم‌قطعیت نسبی EWT برابر ${ewtRelUnc.toFixed(1)}% است! خطای طیفی پایین به‌تنهایی به معنی تخمین دقیق EWT نیست.`
          : `پایداری قابل قبول: عدم‌قطعیت نسبی EWT حدود ${ewtRelUnc.toFixed(1)}% با RMSE = ${baseEval.rmse.toFixed(4)} است. برای اطمینان بیشتر، Profile Likelihood و ماتریس همبستگی را بررسی کنید.`,
      },
    },
  };
}
