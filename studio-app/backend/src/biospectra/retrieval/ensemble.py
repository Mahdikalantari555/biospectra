"""CPU-sized PROSAIL-trained multi-output MLP retrieval ensemble.

Training requires the optional scikit-learn extra. Between-model spread is a
diagnostic, not a calibrated prediction interval.
"""
from __future__ import annotations
from dataclasses import dataclass,field
from typing import Any
import numpy as np
from numpy.typing import ArrayLike

BAND_NAMES=("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
ANGLE_NAMES=("cos_solar_zenith","cos_view_zenith","cos_relative_azimuth")
FEATURE_NAMES=BAND_NAMES+ANGLE_NAMES
TARGET_NAMES=("lai_m2_m2","cw_cm")
MODEL_SCHEMA="biospectra-temporal-cwc-mlp-v1"

def build_features(reflectance:ArrayLike,geometry_degrees:ArrayLike)->np.ndarray:
    """Build 13 features from ten S2 reflectances and three acquisition angles."""
    x=np.asarray(reflectance,dtype=np.float64)
    angles=np.asarray(geometry_degrees,dtype=np.float64)
    if x.ndim!=2 or x.shape[1]!=len(BAND_NAMES):
        raise ValueError(f"reflectance must have shape (n, {len(BAND_NAMES)})")
    if angles.shape!=(x.shape[0],3):
        raise ValueError("geometry_degrees must have shape (n, 3)")
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(angles)):
        raise ValueError("reflectance and geometry must be finite")
    if np.any((x<-.1)|(x>1.2)):
        raise ValueError("reflectance must lie in the supported range [-0.1, 1.2]")
    if np.any((angles[:,:2]<0)|(angles[:,:2]>90)) or np.any((angles[:,2]<0)|(angles[:,2]>180)):
        raise ValueError("zenith angles must be in [0, 90] and relative azimuth in [0, 180]")
    return np.column_stack((x,np.cos(np.deg2rad(angles)))).astype(np.float32,copy=False)

@dataclass(slots=True)
class MLPEnsemble:
    """Serializable ensemble of small multi-output regressors."""
    estimators:list[Any]=field(default_factory=list)
    feature_names:tuple[str,...]=FEATURE_NAMES
    target_names:tuple[str,...]=TARGET_NAMES
    schema:str=MODEL_SCHEMA
    metadata:dict[str,Any]=field(default_factory=dict)

    @classmethod
    def fit(cls,features:ArrayLike,targets:ArrayLike,*,n_models:int=12,
            hidden_neurons:int=5,seed:int=42,max_iter:int=500)->"MLPEnsemble":
        try:
            from sklearn.compose import TransformedTargetRegressor
            from sklearn.neural_network import MLPRegressor
            from sklearn.pipeline import make_pipeline
            from sklearn.preprocessing import StandardScaler
        except ImportError as exc:
            raise RuntimeError("Install biospectra-studio-backend[retrieval] to train MLP ensembles") from exc
        x,y=np.asarray(features,dtype=np.float64),np.asarray(targets,dtype=np.float64)
        if x.ndim!=2 or x.shape[1]!=len(FEATURE_NAMES) or not np.all(np.isfinite(x)):
            raise ValueError(f"features must be finite with shape (n, {len(FEATURE_NAMES)})")
        if y.shape!=(x.shape[0],len(TARGET_NAMES)) or not np.all(np.isfinite(y)):
            raise ValueError(f"targets must be finite with shape (n, {len(TARGET_NAMES)})")
        if x.shape[0]<30:
            raise ValueError("at least 30 synthetic samples are required")
        if np.any(y<=0):
            raise ValueError("LAI and Cw targets must be strictly positive")
        if n_models<2 or hidden_neurons<1 or max_iter<1:
            raise ValueError("n_models>=2, hidden_neurons>=1 and max_iter>=1 are required")
        estimators=[]
        for index in range(n_models):
            regressor=make_pipeline(
                StandardScaler(),
                MLPRegressor(hidden_layer_sizes=(hidden_neurons,),activation="tanh",
                    solver="adam",alpha=1e-4,batch_size=min(256,max(16,x.shape[0]//10)),
                    learning_rate_init=.003,max_iter=max_iter,early_stopping=True,
                    validation_fraction=.1,n_iter_no_change=25,random_state=seed+index),
            )
            estimator=TransformedTargetRegressor(regressor=regressor,transformer=StandardScaler())
            estimator.fit(x,y); estimators.append(estimator)
        return cls(estimators=estimators,metadata={
            "seed":int(seed),"n_models":int(n_models),"hidden_neurons":int(hidden_neurons),
            "max_iter":int(max_iter),"training_samples":int(x.shape[0]),
            "target_units":{"lai_m2_m2":"m2 m-2","cw_cm":"cm"},
            "uncertainty_semantics":"between-estimator sample standard deviation; uncalibrated",
        })

    def predict(self,features:ArrayLike)->dict[str,np.ndarray]:
        x=np.asarray(features,dtype=np.float64)
        if self.schema!=MODEL_SCHEMA or tuple(self.feature_names)!=FEATURE_NAMES:
            raise ValueError("incompatible retrieval model schema")
        if tuple(self.target_names)!=TARGET_NAMES:
            raise ValueError("incompatible retrieval target schema")
        if x.ndim!=2 or x.shape[1]!=len(FEATURE_NAMES) or not np.all(np.isfinite(x)):
            raise ValueError(f"features must be finite with shape (n, {len(FEATURE_NAMES)})")
        if len(self.estimators)<2:
            raise ValueError("at least two trained estimators are required")
        predictions=np.stack([np.asarray(model.predict(x),dtype=np.float64) for model in self.estimators])
        if predictions.shape!=(len(self.estimators),x.shape[0],len(TARGET_NAMES)) or not np.all(np.isfinite(predictions)):
            raise ValueError("ensemble returned invalid predictions")
        mean=predictions.mean(axis=0)
        cwc_members=10.0*predictions[:,:,0]*predictions[:,:,1]
        return {
            "mean":mean,"ensemble_sd":predictions.std(axis=0,ddof=1),
            "cwc_green_mean_kg_m2":cwc_members.mean(axis=0),
            "cwc_green_ensemble_sd_kg_m2":cwc_members.std(axis=0,ddof=1),
            "members":predictions,"physical_valid":np.all(mean>0,axis=1),
        }

    def to_artifact(self)->dict[str,Any]:
        return {"schema":self.schema,"feature_names":self.feature_names,
                "target_names":self.target_names,"estimators":self.estimators,
                "metadata":self.metadata}

    @classmethod
    def from_artifact(cls,artifact:dict[str,Any])->"MLPEnsemble":
        if not isinstance(artifact,dict) or artifact.get("schema")!=MODEL_SCHEMA:
            raise ValueError("unsupported retrieval artifact schema")
        if tuple(artifact.get("feature_names",()))!=FEATURE_NAMES:
            raise ValueError("retrieval feature contract mismatch")
        if tuple(artifact.get("target_names",()))!=TARGET_NAMES:
            raise ValueError("retrieval target contract mismatch")
        estimators=artifact.get("estimators",[])
        if not isinstance(estimators,list) or len(estimators)<2:
            raise ValueError("retrieval artifact must contain at least two estimators")
        return cls(estimators=estimators,feature_names=FEATURE_NAMES,target_names=TARGET_NAMES,
                   schema=MODEL_SCHEMA,metadata=dict(artifact.get("metadata",{})))
