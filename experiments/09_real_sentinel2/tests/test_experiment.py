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

def test_synthetic_scene_pipeline_masks_clouds_and_preserves_20m_grid(tmp_path):
    import json
    from types import SimpleNamespace
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from pathlib import Path
    root=Path(__file__).resolve().parents[3]
    exp06=root/"experiments/06_water_index_discovery"
    exp08_path=root/"experiments/08_applicability_domain/src/experiment.py"
    spec8=importlib.util.spec_from_file_location("biospectra_exp08_integration",exp08_path)
    d8=importlib.util.module_from_spec(spec8); spec8.loader.exec_module(d8)
    srf=root/"experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv"
    candidate=exp06/"outputs/main_s2a_20261219/symbolic_candidate.json"
    baseline=exp06/"outputs/main_s2a_20261219/baseline_benchmark.csv"
    detector_dir=tmp_path/"detector_run"
    d8.run(SimpleNamespace(srf=srf,candidate=candidate,baseline=baseline,n=16,seed=919,
        out=detector_dir))
    bands={}; profile={"driver":"GTiff","height":32,"width":32,"count":1,
        "dtype":"uint16","crs":"EPSG:32631","transform":from_origin(500000,5700000,20,20),
        "nodata":0}
    for band in s.BANDS:
        path=tmp_path/f"{band}.tif"
        if band=="B2":
            # 10 m source with a zero-DN patch. Bilinear warping to 20 m must
            # treat zero as nodata before interpolation, not blend it into
            # apparently valid destination reflectance.
            b2_profile={**profile,"height":64,"width":64,"transform":from_origin(500000,5700000,10,10)}
            data=np.full((64,64),2000,dtype=np.uint16)
            data[8:16,8:16]=0
            with rasterio.open(path,"w",**b2_profile) as dst:
                dst.write(data,1)
        else:
            data=np.full((32,32),2000,dtype=np.uint16)
            with rasterio.open(path,"w",**profile) as dst:
                dst.write(data,1)
        bands[band]=path
    scl_path=tmp_path/"SCL.tif"; scl=np.full((32,32),4,dtype=np.uint8); scl[16,16]=9
    scl_profile={**profile,"dtype":"uint8"}
    with rasterio.open(scl_path,"w",**scl_profile) as dst: dst.write(scl,1)
    metadata={"product_id":"S2A_SYNTHETIC_TEST","sensing_time":"2026-01-01T10:00:00Z",
        "platform":"S2A","processing_baseline":"05.11","quantification_value":10000,
        "offsets":{band:0 for band in s.BANDS},"mean_sun_zenith_angle":30.0}
    metadata_path=tmp_path/"metadata.json"; metadata_path.write_text(json.dumps(metadata))
    out=tmp_path/"scene_output"
    result=s.run(SimpleNamespace(metadata=metadata_path,bands=bands,scl=scl_path,
        candidate=candidate,baseline=baseline,detector=detector_dir/"detector_bundle.npz",
        srf=srf,out=out,cloud_buffer_pixels=1,skip_input_hashes=True))
    assert result["analysis_grid"]["resolution_m"]==20
    assert result["reason_codes"]==s.REASON
    assert result["counts"]["scl_masked"]>=1
    assert result["counts"]["cloud_edge_buffered"]>=1
    assert sum(result["counts"][key] for key in ("accepted","invalid_or_nodata","scl_masked","cloud_edge_buffered","ood_abstained"))==result["counts"]["pixels"]
    with rasterio.open(out/"reason.tif") as ds:
        reason=ds.read(1)
        assert reason[16,16]==s.REASON["scl_cloud_shadow_snow"]
        assert reason[16,17]==s.REASON["cloud_edge_buffer"]
        assert reason[5,5]==s.REASON["invalid_or_nodata"]  # includes the resampled 10 m DN=0 patch
        assert ds.crs.to_string()=="EPSG:32631"
        assert ds.driver=="GTiff"
    with rasterio.open(out/"accepted.tif") as ds:
        assert ds.read(1)[16,16]==255
        assert ds.read(1)[5,5]==255

def test_time_series_summary_reports_zone_deltas_and_negative_controls(tmp_path):
    import json
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]/"src"/"summarize_time_series.py"
    spec2=importlib.util.spec_from_file_location("biospectra_time_series",root)
    ts=importlib.util.module_from_spec(spec2); spec2.loader.exec_module(ts)
    runs=[]
    for i,(date,value) in enumerate((("2026-01-01T10:00:00Z",1.0),("2026-01-11T10:00:00Z",2.0))):
        run=tmp_path/f"scene_{i}"; run.mkdir(); runs.append(run)
        meta={"metadata":{"product_id":f"S2A_{i}","sensing_time":date,"platform":"S2A","processing_baseline":"05.11"},
            "counts":{"pixels":16,"accepted":16,"invalid_or_nodata":0,"scl_masked":0,"cloud_edge_buffered":0,"ood_abstained":0},
            "accepted_fraction":1.0}
        (run/"run_metadata.json").write_text(json.dumps(meta))
        transform=from_origin(0,4,1,1)
        for name,dtype,array,nodata in (
            ("cwc.tif","float32",np.full((4,4),value,dtype=np.float32),-9999.0),
            ("accepted.tif","uint8",np.ones((4,4),dtype=np.uint8),255),
            ("ndmi.tif","float32",np.full((4,4),.3+i*.1,dtype=np.float32),-9999.0),
            ("domain_score.tif","float32",np.full((4,4),.2,dtype=np.float32),-9999.0),
            ("reason.tif","uint8",np.zeros((4,4),dtype=np.uint8),255)):
            with rasterio.open(run/name,"w",driver="GTiff",height=4,width=4,count=1,
                dtype=dtype,crs="EPSG:4326",transform=transform,nodata=nodata) as ds:
                ds.write(array,1)
    zones={"type":"FeatureCollection","features":[{"type":"Feature","properties":{"zone_id":"control-1","zone_type":"bare_soil"},
        "geometry":{"type":"Polygon","coordinates":[[[0,0],[4,0],[4,4],[0,4],[0,0]]]}}]}
    zones_path=tmp_path/"zones.geojson"; zones_path.write_text(json.dumps(zones))
    report=ts.summarize(runs,tmp_path/"summary",zones_path)
    assert report["n_scenes"]==2 and report["n_zone_scene_records"]==2
    import pandas as pd
    temporal=pd.read_csv(tmp_path/"summary"/"temporal_diagnostics.csv")
    assert temporal.iloc[1]["gap_days"]==10
    assert temporal.iloc[1]["delta_cwc_median_kg_m2"]==1
    assert temporal["negative_control"].all()
    assert (tmp_path/"summary"/"temporal_diagnostics.png").is_file()

def test_time_series_reservoir_is_memory_bounded():
    from pathlib import Path
    script=Path(__file__).resolve().parents[1]/"src"/"summarize_time_series.py"
    spec3=importlib.util.spec_from_file_location("biospectra_reservoir",script)
    ts=importlib.util.module_from_spec(spec3); spec3.loader.exec_module(ts)
    state={"priority":__import__("numpy").empty(0),"cwc":__import__("numpy").empty(0),
        "ndmi":__import__("numpy").empty(0),"score":__import__("numpy").empty(0)}
    import numpy as np
    ts._reservoir_update(state,np.arange(1000.),np.arange(1000.)/1000,
        np.arange(1000.)/10,np.random.default_rng(42),limit=100)
    assert len(state["cwc"])==100
    assert len(state["priority"])==100

def test_safe_input_preparation_extracts_band_offsets_and_scl(tmp_path):
    import json
    from pathlib import Path
    script=Path(__file__).resolve().parents[1]/"src"/"prepare_safe_inputs.py"
    spec4=importlib.util.spec_from_file_location("biospectra_safe_prepare",script)
    prep=importlib.util.module_from_spec(spec4); spec4.loader.exec_module(prep)
    safe=tmp_path/"S2A_TEST.SAFE"; safe.mkdir()
    offsets="".join(f'<BOA_ADD_OFFSET band_id="{i}">-1000</BOA_ADD_OFFSET>' for i in (1,2,3,4,5,6,7,8,11,12))
    xml=f"""<Level2A>
      <PRODUCT_URI>S2A_TEST.SAFE</PRODUCT_URI><PRODUCT_START_TIME>2026-01-01T10:00:00Z</PRODUCT_START_TIME>
      <PROCESSING_BASELINE>05.11</PROCESSING_BASELINE><SPACECRAFT_NAME>Sentinel-2A</SPACECRAFT_NAME>
      <QUANTIFICATION_VALUES_LIST><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE></QUANTIFICATION_VALUES_LIST>
      <BOA_ADD_OFFSET_VALUES_LIST>{offsets}</BOA_ADD_OFFSET_VALUES_LIST>
      <Mean_Sun_Angle><ZENITH_ANGLE>31.5</ZENITH_ANGLE><AZIMUTH_ANGLE>150.0</AZIMUTH_ANGLE></Mean_Sun_Angle>\n      <Mean_Viewing_Incidence_Angle_List><Mean_Viewing_Incidence_Angle bandId="11"><ZENITH_ANGLE>7.5</ZENITH_ANGLE><AZIMUTH_ANGLE>190.0</AZIMUTH_ANGLE></Mean_Viewing_Incidence_Angle></Mean_Viewing_Incidence_Angle_List>
    </Level2A>"""
    (safe/"MTD_MSIL2A.xml").write_text(xml)
    granule=safe/"GRANULE"/"L2A_T31UFS"; granule.mkdir(parents=True)
    for band,res in prep.BAND_RESOLUTION.items():
        (granule/f"T31UFS_{prep.FILE_BAND_CODE[band]}_{res}.jp2").write_bytes(b"fixture")
    (granule/"T31UFS_SCL_20m.jp2").write_bytes(b"scl")
    out=tmp_path/"prepared"
    manifest=prep.prepare(safe,out)
    metadata=json.loads((out/"product_metadata.json").read_text())
    bands=json.loads((out/"bands.json").read_text())
    assert metadata["platform"]=="S2A"
    assert metadata["offsets"]["B2"]==-1000
    assert metadata["offsets"]["B12"]==-1000
    assert metadata["mean_sun_zenith_angle"]==31.5
    assert metadata["mean_viewing_incidence_angles"]["B11"]["zenith_angle"]==7.5
    assert bands["B2"].endswith("_B02_10m.jp2")
    assert bands["B11"].endswith("_B11_20m.jp2")
    assert manifest["scl"].endswith("_SCL_20m.jp2")

def test_safe_metadata_refuses_missing_offsets_for_baseline_4_or_newer(tmp_path):
    from pathlib import Path
    script=Path(__file__).resolve().parents[1]/"src"/"prepare_safe_inputs.py"
    spec5=importlib.util.spec_from_file_location("biospectra_safe_prepare_missing_offsets",script)
    prep=importlib.util.module_from_spec(spec5); spec5.loader.exec_module(prep)
    xml=tmp_path/"metadata.xml"
    xml.write_text("""<Level2A><PRODUCT_URI>S2A_TEST</PRODUCT_URI><PRODUCT_START_TIME>2026-01-01T00:00:00Z</PRODUCT_START_TIME>
      <PROCESSING_BASELINE>05.00</PROCESSING_BASELINE><SPACECRAFT_NAME>Sentinel-2A</SPACECRAFT_NAME>
      <BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE></Level2A>""")
    try:
        prep.parse_metadata(xml)
    except ValueError as exc:
        assert "BOA_ADD_OFFSET" in str(exc)
    else:
        raise AssertionError("baseline >=04.00 must not silently assume zero BOA offsets")
