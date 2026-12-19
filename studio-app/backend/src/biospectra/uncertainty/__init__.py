"""Uncertainty analysis: multi-start dispersion and profile likelihood.

Honest-labelling rule: outputs of this package are method-specific local or
dispersion diagnostics. They are never a calibrated Bayesian posterior.
"""

from biospectra.uncertainty.labels import LOCAL_APPROXIMATION_LABEL, PROFILE_INTERVAL_LABEL
from biospectra.uncertainty.multistart import multistart
from biospectra.uncertainty.profile import profile_likelihood

__all__ = [
    "LOCAL_APPROXIMATION_LABEL",
    "PROFILE_INTERVAL_LABEL",
    "multistart",
    "profile_likelihood",
]
