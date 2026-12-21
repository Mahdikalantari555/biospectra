from __future__ import annotations
import csv,json,sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gis_outputs import apply_farm_boundary,export_f5_gis_outputs,load_farm_geometry,rasterize_farm_mask

def grid(): return {"shape":[4,4],"transform":[20.,0.,500000.,0.,-20.,4500080.],"crs":"EPSG:32639"}
def polygon(): return {"type":"Polygon","coordinates":[[[500000.,4500000.],[500040.,4500000.],[500040.,4500080.],[500000.,4500080.],[500000.,4500000.]]]}

def test_polygon_mask_and_reprojection():
 from rasterio.warp import transform
 g=grid(); p=polygon(); m=rasterize_farm_mask(p,g["crs"],g["crs"],g["transform"],g["shape"])
 assert m[:,:2].all() and not m[:,2:].any()
 ring=p["coordinates"][0]; x,y=transform(g["crs"],"EPSG:4326",[v[0] for v in ring],[v[1] for v in ring])
 geo={"type":"Polygon","coordinates":[[list(v) for v in zip(x,y)]]}
 np.testing.assert_array_equal(m,rasterize_farm_mask(geo,"EPSG:4326",g["crs"],g["transform"],g["shape"]))

def test_geojson_feature_selection_is_unambiguous(tmp_path):
 p=tmp_path/"f.geojson"; p.write_text(json.dumps({"type":"FeatureCollection","features":[
 {"type":"Feature","properties":{"id":"a"},"geometry":polygon()},
 {"type":"Feature","properties":{"id":"b"},"geometry":polygon()}]}))
 with pytest.raises(ValueError): load_farm_geometry(p)
 geom,props=load_farm_geometry(p,id_field="id",farm_id="b"); assert props["id"]=="b" and geom["type"]=="Polygon"

def test_apply_boundary_masks_all_spatial_inputs_without_mutating_source():
 m=np.array([[True,False],[True,False]]); s={"qa_valid":np.ones((2,2,2),bool),
 "reflectance":np.ones((2,2,2,3),np.float32),"scl":np.full((2,2,2),4,np.uint8),
 "geometry":{"view_zenith":np.ones((2,2,2),np.float32),"valid":np.ones((2,2,2),bool)}}
 o=apply_farm_boundary(s,m); assert o["qa_valid"][:,:,0].all() and not o["qa_valid"][:,:,1].any()
 assert np.isnan(o["reflectance"][:,:,1]).all() and (o["scl"][:,:,1]==0).all()
 assert np.isnan(o["geometry"]["view_zenith"][:,:,1]).all() and not o["geometry"]["valid"][:,:,1].any()
 assert s["qa_valid"].all()

def test_geotiff_and_csv_exports_preserve_grid_and_time_metadata(tmp_path):
 import rasterio
 g=grid(); m=np.zeros((4,4),bool); m[:,:2]=True
 a=np.arange(32,dtype=np.float32).reshape(2,4,4); out=tmp_path/"gis"
 meta=export_f5_gis_outputs(out,{"lai":a,"cwc_green":a*.1},["2020-06-01","2020-06-08"],g,m,
  farm_id="KSC_01",units={"lai":"m2 m-2","cwc_green":"kg m-2"})
 with rasterio.open(out/"cwc_green.tif") as ds:
  assert ds.count==2 and ds.crs.to_epsg()==32639 and ds.nodata==-9999.
  assert ds.descriptions==("cwc_green_2020-06-01","cwc_green_2020-06-08")
  assert ds.tags(1)["units"]=="kg m-2" and (ds.read(1)[:,2:]==-9999.).all()
 assert meta["farm_mask_pixels"]==8 and meta["pixel_timeseries_rows"]==16
 with (out/"pixel_timeseries.csv").open(newline="") as f: rows=list(csv.DictReader(f))
 assert len(rows)==16 and {r["farm_id"] for r in rows}=={"KSC_01"}
 assert {r["date"] for r in rows}=={"2020-06-01","2020-06-08"}
 assert all(float(r["longitude"])>0 for r in rows)
 assert json.loads((out/"gis_metadata.json").read_text())["schema_version"]=="biospectra-f5-gis-1"

def test_export_rejects_bad_dates_and_overwrite(tmp_path):
 g=grid(); m=np.ones((4,4),bool); values={"lai":np.ones((2,4,4),np.float32)}; out=tmp_path/"gis"
 with pytest.raises(ValueError,match="strictly increasing"):
  export_f5_gis_outputs(out,values,["2020-06-08","2020-06-01"],g,m,farm_id="A")
 export_f5_gis_outputs(out,values,["2020-06-01","2020-06-08"],g,m,farm_id="A")
 with pytest.raises(FileExistsError): export_f5_gis_outputs(out,values,["2020-06-01","2020-06-08"],g,m,farm_id="A")
