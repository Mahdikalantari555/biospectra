"""Focused unit tests for Experiment 18 credibility pass."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

EXP18_SRC = Path(__file__).resolve().parents[1] / "src"
if str(EXP18_SRC) not in sys.path:
    sys.path.insert(0, str(EXP18_SRC))

from credibility_pass import (  # noqa: E402
    apply_per_product_offset_10m_to_20m,
    apply_per_product_offset_20m,
    audit_per_product_xml_metadata,
    inspect_all_srf_sheets,
)
from verify_data import verify_s2_and_farms  # noqa: E402


def test_srf_check_confirms_all_three_units():
    info = inspect_all_srf_sheets()
    assert info["all_three_units_confirmed"] is True
    assert info["units_present_in_srf_file"] == ["S2A", "S2B", "S2C"]
    assert "Spectral Responses (S2A)" in info["xlsx_v5_sheets"]
    assert "Spectral Responses (S2B)" in info["xlsx_v5_sheets"]
    assert "Spectral Responses (S2C)" in info["xlsx_v5_sheets"]


def test_per_product_offset_masks_zero_before_shift():
    a20 = np.array([[0, 2500]], dtype=np.uint16)
    r0, n0 = apply_per_product_offset_20m(a20, boa_add_offset=0, quant=10000.0)
    rm, nm = apply_per_product_offset_20m(a20, boa_add_offset=-1000, quant=10000.0)
    assert n0 == 1 and nm == 1
    assert np.isnan(r0[0, 0]) and np.isnan(rm[0, 0])
    assert r0[0, 1] == pytest.approx(0.25)
    assert rm[0, 1] == pytest.approx(0.15)

    a10 = np.array([[0, 3000], [3000, 3000]], dtype=np.uint16)
    r10, n10 = apply_per_product_offset_10m_to_20m(a10, boa_add_offset=-1000, quant=10000.0)
    assert n10 == 1
    assert r10[0, 0] == pytest.approx(0.20)


def test_xml_audit_catches_misplaced_20211226_pb04_xml():
    ver = verify_s2_and_farms()
    mdf, msum = audit_per_product_xml_metadata(ver["scene_df"])
    assert msum["n_exact_local_msil"] == 95
    assert msum["n_cross_matched_msil_by_uri"] == 1
    assert msum["n_missing_msil"] == 1
    r_pb03 = mdf[mdf["scene_dir"] == "sentinel_20211226_39RTQ_6T182320"].iloc[0]
    r_pb04 = mdf[mdf["scene_dir"] == "sentinel_20211226_39RTQ_8T121313"].iloc[0]
    assert int(r_pb03["boa_add_offset_uniform"]) == 0
    assert int(r_pb04["boa_add_offset_uniform"]) == -1000
    assert r_pb04["msil_source"] == "cross_matched_by_product_uri"
    assert msum["max_sza_diff_tl_vs_mtl_deg"] < 1e-3
    assert "status" not in ver["farm_meta_df"].columns
