"""Machine-readable scientific exports with units and provenance.

Every export is written into the run's artifact directory so it can be served
later through the validated artifact endpoints.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from biospectra.core.provenance import base_provenance
from biospectra.inversion.hybrid import InversionResult
from biospectra.parameters.registry import REGISTRY


def _csv_text(header: list[str], rows: list[list[Any]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def write_json_artifact(store: Any, run_id: str, name: str, payload: dict[str, Any]) -> str:
    store.write_artifact_text(
        run_id, name, json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    )
    return name


def export_inversion(store: Any, result: InversionResult) -> list[str]:
    """Export parameter table, spectrum table, manifest JSON and a report."""
    artifacts: list[str] = []

    # 1) Parameters: values with units, modes and constraints.
    rows = []
    for param_id in list(result.estimates) + list(result.fixed):
        definition = REGISTRY.get(param_id)
        is_free = param_id in result.estimates
        rows.append(
            [
                param_id,
                definition.symbol,
                definition.label_fa,
                result.estimates.get(param_id, result.fixed.get(param_id, "")),
                definition.unit,
                "free" if is_free else "fixed",
                definition.minimum,
                definition.maximum,
                "",
                "",
            ]
        )
    # Attach prior/bound details for free parameters from provenance.
    free_vector = result.provenance.get("free_vector", {})
    bounds = free_vector.get("bounds", {})
    priors = {item["id"]: item for item in free_vector.get("priors", [])}
    for row in rows:
        param_id = row[0]
        if param_id in bounds:
            row[8] = f"{bounds[param_id][0]}..{bounds[param_id][1]}"
        if param_id in priors:
            row[9] = f"normal({priors[param_id]['mean']}, {priors[param_id]['std']})"
    artifacts.append(
        store.write_artifact_text(
            result.run_id,
            "parameters.csv",
            _csv_text(
                [
                    "parameter_id",
                    "symbol",
                    "label_fa",
                    "value",
                    "unit",
                    "mode",
                    "registry_min",
                    "registry_max",
                    "optimizer_bounds",
                    "prior",
                ],
                rows,
            ),
        )
    )

    # 2) Spectrum/observation-space series with residuals.
    series_rows = []
    bands = result.provenance.get("observation", {}).get("bands") or []
    for index, (observed, predicted, residual) in enumerate(
        zip(result.observed, result.predicted, result.residual)
    ):
        label = bands[index] if index < len(bands) else str(index)
        series_rows.append([label, f"{observed:.10g}", f"{predicted:.10g}", f"{residual:.10g}"])
    artifacts.append(
        store.write_artifact_text(
            result.run_id,
            "spectrum.csv",
            _csv_text(["point", "observed", "predicted", "residual"], series_rows),
        )
    )

    # 3) Manifest: fit metrics, provenance, optimizer settings, warnings.
    manifest = result.to_dict(include_series=False)
    manifest["export"] = base_provenance()
    artifacts.append(write_json_artifact(store, result.run_id, "manifest.json", manifest))

    # 4) Human-readable report (Persian) with settings and provenance.
    lines = [
        "# گزارش وارون‌سازی BioSpectra Studio",
        "",
        f"- شناسه اجرا: `{result.run_id}`",
        f"- الگوریتم: `{result.algorithm}` (seed={result.seed})",
        f"- مدل: `{result.provenance.get('model_id')}` / `{result.provenance.get('model_version')}`",
        f"- ثبت پارامترها: `{result.provenance.get('registry_version')}`",
        f"- SRF: {json.dumps(result.provenance.get('srf'), ensure_ascii=False)}",
        f"- مشاهده: `{result.provenance.get('observation', {}).get('fingerprint')}` "
        f"({result.provenance.get('observation', {}).get('kind')})",
        "",
        "## معیارهای برازش",
        "",
        f"- RMSE: {result.metrics['rmse']:.6f}",
        f"- MAE: {result.metrics['mae']:.6f}",
        f"- SSR وزن‌دار: {result.metrics['weighted_ssr']:.6f}",
        f"- جمع هدف: سطح طیفی {result.objective_components['spectral']:.6f} + "
        f"پیشین {result.objective_components['prior']:.6f}",
        f"- همگرایی: {result.convergence['success']} ({result.convergence['message']})",
        f"- تعداد ارزیابی: {result.convergence['nfev']}",
        "",
        "## پارامترها",
        "",
        "| پارامتر | مقدار | واحد | وضعیت |",
        "|---|---:|---|---|",
    ]
    for param_id, value in result.estimates.items():
        definition = REGISTRY.get(param_id)
        lines.append(f"| {definition.symbol} | {value:.6g} | {definition.unit} | free |")
    for param_id, value in result.fixed.items():
        definition = REGISTRY.get(param_id)
        lines.append(f"| {definition.symbol} | {value:.6g} | {definition.unit} | fixed |")
    lines.extend(["", "## هشدارها", ""])
    lines.extend([f"- {warning}" for warning in result.warnings] or ["- بدون هشدار"])
    lines.extend(
        [
            "",
            "## تنظیمات بهینه‌ساز",
            "",
            "```json",
            json.dumps(result.optimizer_settings, ensure_ascii=False, indent=2),
            "```",
            "",
            "## ملاحظات اعتبار",
            "",
            "- همگرایی بهینه‌ساز اثبات صحت فیزیکی نیست.",
            "- نتایج مصنوعی فقط پیاده‌سازی نرم‌افزار را می‌سنجند.",
            "- برچسب عدم‌قطعیت: " + "؛ ".join(
                dict.fromkeys(
                    [
                        result.provenance.get("labels", {}).get("uncertainty", ""),
                        "تقریب موضعی است؛ توزیع پسین محسوب نشده است.",
                    ]
                )
            ),
            "",
            "## منشأ",
            "",
            "```json",
            json.dumps(
                {k: v for k, v in result.provenance.items() if k != "free_vector"},
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            "```",
        ]
    )
    artifacts.append(store.write_artifact_text(result.run_id, "report.md", "\n".join(lines)))
    return artifacts


def export_experiment(store: Any, payload: dict[str, Any]) -> list[str]:
    """Export raw case table, summary table, manifest and report."""
    run_id = payload["run_id"]
    artifacts: list[str] = []
    free_ids = payload["manifest"]["design"]["free"]

    case_rows = []
    for case in payload["cases"]:
        base = [
            case["index"],
            case["algorithm"],
            case["noise_sigma"],
            case["seed"],
            int(case["success"]),
            case["nfev"],
            f"{case['seconds']:.4f}",
        ]
        for param_id in free_ids:
            base.extend(
                [
                    case["truth"].get(param_id, ""),
                    case["estimates"].get(param_id, ""),
                    case["errors"].get(param_id, ""),
                ]
            )
        case_rows.append(base)
    header = ["index", "algorithm", "noise_sigma", "seed", "success", "nfev", "seconds"]
    for param_id in free_ids:
        header.extend([f"{param_id}_truth", f"{param_id}_estimate", f"{param_id}_error"])
    artifacts.append(
        store.write_artifact_text(run_id, "cases.csv", _csv_text(header, case_rows))
    )

    summary_rows = []
    for group in payload["summary"]["groups"]:
        for param_id, stats in group["params"].items():
            summary_rows.append(
                [
                    group["algorithm"],
                    group["noise_sigma"],
                    group["n_cases"],
                    f"{group['success_rate']:.4f}",
                    param_id,
                    f"{stats['bias']:.8g}",
                    f"{stats['rmse']:.8g}",
                    f"{stats['mae']:.8g}",
                    f"{stats['max_abs_error']:.8g}",
                    f"{group['median_nfev']:.1f}",
                    f"{group['median_seconds']:.4f}",
                ]
            )
    artifacts.append(
        store.write_artifact_text(
            run_id,
            "summary.csv",
            _csv_text(
                [
                    "algorithm",
                    "noise_sigma",
                    "n_cases",
                    "success_rate",
                    "parameter_id",
                    "bias",
                    "rmse",
                    "mae",
                    "max_abs_error",
                    "median_nfev",
                    "median_seconds",
                ],
                summary_rows,
            ),
        )
    )

    artifacts.append(write_json_artifact(store, run_id, "manifest.json", payload["manifest"]))

    lines = [
        "# گزارش آزمایش خودکار BioSpectra Studio",
        "",
        f"- شناسه اجرا: `{run_id}`",
        f"- نوع طراحی: `{payload['design_kind']}`",
        f"- تعداد حالت‌ها: {len(payload['cases'])}",
        f"- مدل: `{payload['manifest']['model']['id']}` / `{payload['manifest']['model']['version']}`",
        f"- سطح ادعا: `{payload['manifest']['claim_level']}`",
        "",
        "## خلاصه",
        "",
        "| الگوریتم | نویز | تعداد | نرخ موفقیت | میانه RMSE |",
        "|---|---:|---:|---:|---:|",
    ]
    for group in payload["summary"]["groups"]:
        lines.append(
            f"| {group['algorithm']} | {group['noise_sigma']} | {group['n_cases']} | "
            f"{group['success_rate']:.2f} | {group['median_rmse']:.6f} |"
        )
    lines.extend(
        [
            "",
            "## ملاحظات اعتبار",
            "",
            "- تمام خروجی‌ها مصنوعی‌اند و دقت میدانی محسوب نمی‌شوند.",
            "- بازتولیدپذیری از طریق manifest.json (seed، طراحی، نسخه‌ها) تضمین می‌شود.",
            "",
            "```json",
            json.dumps(payload["manifest"], ensure_ascii=False, indent=2, default=str),
            "```",
        ]
    )
    artifacts.append(store.write_artifact_text(run_id, "report.md", "\n".join(lines)))
    return artifacts
