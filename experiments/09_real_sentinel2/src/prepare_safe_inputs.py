"""Discover a single Sentinel-2 L2A SAFE granule and extract BOA metadata."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
import xml.etree.ElementTree as ET

BAND_RESOLUTION={"B2":"10m","B3":"10m","B4":"10m","B5":"20m","B6":"20m",
    "B7":"20m","B8":"10m","B8A":"20m","B11":"20m","B12":"20m"}
BAND_ID={"B2":1,"B3":2,"B4":3,"B5":4,"B6":5,"B7":6,"B8":7,"B8A":8,"B11":11,"B12":12}\nFILE_BAND_CODE={"B2":"B02","B3":"B03","B4":"B04","B5":"B05","B6":"B06","B7":"B07","B8":"B08","B8A":"B8A","B11":"B11","B12":"B12"}

def _local(tag):
    return tag.rsplit("}",1)[-1].split(":")[-1]
def _text(root,names,required=True):
    names=set(names)
    for node in root.iter():
        if _local(node.tag) in names and node.text and node.text.strip():
            return node.text.strip()
    if required: raise ValueError(f"SAFE metadata missing one of {sorted(names)}")
    return None
def _number(root,names,required=True):
    value=_text(root,names,required)
    return float(value) if value is not None else None
def parse_metadata(xml_path):
    root=ET.parse(xml_path).getroot()
    product_id=_text(root,("PRODUCT_URI","PRODUCT_ID"))
    sensing_time=_text(root,("PRODUCT_START_TIME","DATATAKE_SENSING_START"))
    baseline=_text(root,("PROCESSING_BASELINE",))
    spacecraft=_text(root,("SPACECRAFT_NAME",))
    match=re.search(r"SENTINEL-2([ABC])|S2([ABC])",spacecraft.upper())
    if not match: raise ValueError(f"Cannot identify Sentinel-2 platform from {spacecraft!r}")
    platform="S2"+(match.group(1) or match.group(2))
    quant=_number(root,("BOA_QUANTIFICATION_VALUE",))
    offsets={}
    for node in root.iter():
        if _local(node.tag)=="BOA_ADD_OFFSET":
            band_id=node.attrib.get("band_id")
            if band_id is not None and node.text:
                try: offsets[int(band_id)]=float(node.text.strip())
                except ValueError as exc: raise ValueError(f"Invalid BOA_ADD_OFFSET for band_id={band_id}") from exc
    if offsets:
        missing=[band for band,band_id in BAND_ID.items() if band_id not in offsets]
        if missing: raise ValueError(f"SAFE metadata has incomplete BOA_ADD_OFFSET values; missing {missing}")
        offsets_by_band={band:offsets[band_id] for band,band_id in BAND_ID.items()}
    else:
        try: baseline_number=float(baseline)
        except ValueError as exc: raise ValueError(f"Unrecognized processing baseline {baseline!r}") from exc
        if baseline_number>=4.0:
            raise ValueError("Processing baseline >=04.00 requires BOA_ADD_OFFSET metadata; refusing to assume zero offsets")
        offsets_by_band={band:0.0 for band in BAND_ID}
    metadata={"product_id":product_id,"sensing_time":sensing_time,"platform":platform,
        "processing_baseline":baseline,"quantification_value":quant,"offsets":offsets_by_band}
    sun={}
    for parent in root.iter():
        if _local(parent.tag)=="Mean_Sun_Angle":
            for child in parent:
                name=_local(child.tag)
                if name in ("ZENITH_ANGLE","AZIMUTH_ANGLE") and child.text:
                    sun[name.lower()]=float(child.text.strip())
            break
    if "zenith_angle" in sun: metadata["mean_sun_zenith_angle"]=sun["zenith_angle"]
    if "azimuth_angle" in sun: metadata["mean_sun_azimuth_angle"]=sun["azimuth_angle"]
    viewing={}
    id_to_band={v:k for k,v in BAND_ID.items()}
    for parent in root.iter():
        if _local(parent.tag)!="Mean_Viewing_Incidence_Angle": continue
        band_id=parent.attrib.get("bandId",parent.attrib.get("band_id"))
        if band_id is None or int(band_id) not in id_to_band: continue
        angles={}
        for child in parent:
            name=_local(child.tag)
            if name in ("ZENITH_ANGLE","AZIMUTH_ANGLE") and child.text:
                angles[name.lower()]=float(child.text.strip())
        if angles: viewing[id_to_band[int(band_id)]]=angles
    if viewing: metadata["mean_viewing_incidence_angles"]=viewing
    tile=_text(root,("TILE_ID",),required=False)
    if tile: metadata["tile_id"]=tile
    return metadata

def _one_file(safe,band,resolution,granule):
    suffix=f"_{FILE_BAND_CODE[band]}_{resolution}.jp2"
    candidates=sorted(p for p in safe.rglob("*.jp2") if p.name.upper().endswith(suffix.upper()))
    if granule:
        candidates=[p for p in candidates if granule in str(p.relative_to(safe))]
    if not candidates: raise FileNotFoundError(f"No {band} {resolution} JP2 found under {safe} (granule={granule!r})")
    if len(candidates)>1:
        raise ValueError(f"Multiple {band} {resolution} files found; specify --granule to select one: {[str(p) for p in candidates]}")
    return candidates[0].resolve()

def prepare(safe_dir,out_dir,granule=None):
    safe=Path(safe_dir).resolve()
    if not safe.is_dir() or safe.suffix.upper()!=".SAFE": raise ValueError("--safe must be a .SAFE directory")
    xml=safe/"MTD_MSIL2A.xml"
    if not xml.is_file(): raise FileNotFoundError(f"Missing product metadata: {xml}")
    out=Path(out_dir).resolve()
    metadata=parse_metadata(xml)
    bands={band:str(_one_file(safe,band,resolution,granule)) for band,resolution in BAND_RESOLUTION.items()}
    scl_candidates=sorted(p for p in safe.rglob("*_SCL_20m.jp2"))
    if granule: scl_candidates=[p for p in scl_candidates if granule in str(p.relative_to(safe))]
    if len(scl_candidates)>1: raise ValueError(f"Multiple SCL rasters found; specify --granule: {[str(p) for p in scl_candidates]}")
    scl=str(scl_candidates[0].resolve()) if scl_candidates else None
    out.mkdir(parents=True,exist_ok=False)
    (out/"bands.json").write_text(json.dumps(bands,indent=2),encoding="utf-8")
    (out/"product_metadata.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    manifest={"safe_directory":str(safe),"metadata_xml":str(xml),"selected_granule":granule,
        "bands_json":"bands.json","metadata_json":"product_metadata.json","scl":scl,
        "band_resolution_map":BAND_RESOLUTION,
        "notes":["Paths refer to original SAFE data; no imagery was copied or modified.",
            "BOA offsets are extracted per band. Zero offsets are assumed only for processing baselines older than 04.00 when the offset list is absent.",
            "The 20 m B11 grid is selected later by Experiment 09; 10 m bands are resampled once during application."]}
    (out/"input_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--safe",type=Path,required=True)
    p.add_argument("--out-dir",type=Path,required=True)
    p.add_argument("--granule",help="Unique substring of the GRANULE directory name when SAFE contains multiple granules")
    a=p.parse_args()
    print(json.dumps(prepare(a.safe,a.out_dir,a.granule),indent=2))
if __name__=="__main__": main()
