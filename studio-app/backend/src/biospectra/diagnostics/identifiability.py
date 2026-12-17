"""Quick identifiability screening used to warn about weak retrievals."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:  # pragma: no cover
    from biospectra.inversion.problem import RetrievalProblem


def quick_sensitivity_screen(problem: "RetrievalProblem", vector: np.ndarray) -> list[str]:
    """Return Persian warning strings for weakly identifiable free parameters.

    Uses the scaled finite-difference Jacobian at ``vector``. A warning is a
    diagnostic signal with evidence — it never claims unique recovery, and its
    absence never proves identifiability.
    """
    from biospectra.diagnostics.jacobian import (
        CONDITION_WARNING_THRESHOLD,
        WEAK_SENSITIVITY_RELATIVE,
        finite_difference_jacobian,
    )

    free = problem.free
    if free.size == 0:
        return []
    jacobian, warnings = finite_difference_jacobian(problem, vector)
    scaled = jacobian * free.spans[None, :]
    norms = np.linalg.norm(scaled, axis=0)
    max_norm = float(norms.max()) if norms.size else 0.0
    if max_norm <= 0:
        return [
            "هیچ حساسیتی برای پارامترهای آزاد محاسبه نشد؛ شناسایی‌پذیری قابل ارزیابی نیست."
        ]
    relative = norms / max_norm
    messages = list(warnings)
    for param_id, value in zip(free.ids, relative):
        if value < WEAK_SENSITIVITY_RELATIVE:
            messages.append(
                f"هشدار شناسایی‌پذیری: '{param_id}' حساسیت نسبی {value:.2e} دارد و از این "
                "مشاهده بازیابی یکتایی ندارد."
            )
    if free.size >= 2 and jacobian.shape[0] >= free.size:
        singular = np.linalg.svd(scaled, compute_uv=False)
        if singular.size and singular[0] > 0:
            condition = singular[0] / singular[-1] if singular[-1] > 0 else float("inf")
            if not np.isfinite(condition) or condition > CONDITION_WARNING_THRESHOLD:
                messages.append(
                    "هشدار شناسایی‌پذیری: شرط ماتریس حساسیت بالاست و پارامترها ممکن است "
                    "به‌صورت ترکیبی قابل تشخیص باشند نه تک‌تک."
                )
    return messages
