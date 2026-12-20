from pathlib import Path
import importlib.util
import json
p=Path(__file__).resolve().parents[1]/"src"/"experiment.py"
spec=importlib.util.spec_from_file_location("biospectra_experiment09",p)
s=importlib.util.module_from_spec(spec); spec.loader.exec_module(s)

def test_band_order_is_locked():
    assert s.BANDS==("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")

def test_inventory_is_non_destructive_and_includes_jp2(tmp_path):
    safe=tmp_path/"scene.SAFE"; safe.mkdir()
    (safe/"B02.jp2").write_bytes(b"fixture")
    (safe/"metadata.xml").write_text("<xml/>")
    found=s.inventory(tmp_path)
    assert len(found)==1 and found[0].endswith("B02.jp2")

def test_metadata_requires_offsets_for_every_band():
    metadata={"product_id":"S2A_TEST","sensing_time":"2026-01-01T00:00:00Z",
        "platform":"S2A","processing_baseline":"05.11","quantification_value":10000,
        "offsets":{band:0 for band in s.BANDS}}
    assert s._validate_metadata(metadata)==10000
    metadata["offsets"].pop("B12")
    try:
        s._validate_metadata(metadata)
    except ValueError as exc:
        assert "offsets" in str(exc)
    else:
        raise AssertionError("incomplete offsets must fail")

def test_reason_codes_are_stable():
    assert s.REASON=={"accepted":0,"invalid_or_nodata":1,"scl_cloud_shadow_snow":2,
        "cloud_edge_buffer":3,"ood_abstention":4}
