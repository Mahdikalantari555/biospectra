import sys; sys.path.insert(0,"/home/hatch/workspace/RS/Thesis/biospectra/experiments/20_domain_gap_repair/src")
from common20 import *
from scipy import stats
m=load_real(); X=m[BANDS].to_numpy(float); bare=m[m.ndvi<0.12][BANDS].to_numpy(float)
z=np.load(EXP20/"outputs/lut_v2_flat.npz"); x0,y0=z["x"],z["y"]
def randz(x,y,seed,fbeta=None,shadow=False,haze=False):
    rng=np.random.default_rng(seed); x=x.copy(); y=y.copy(); n=len(x)
    if fbeta:
        f=rng.beta(*fbeta,n)[:,None]; soil=bare[rng.integers(0,len(bare),n)]
        x=(1-f)*x+f*soil; y[:,2:5]*=(1-f)
    if shadow: x=x*rng.uniform(0.85,1.0,n)[:,None]
    if haze:
        x=x+rng.uniform(0,0.02,n)[:,None]*np.array([1,.85,.7,.55,.45,.4,.35,.33,.15,.12])[None,:]
    return x,y
arms={
 "mix_only":randz(x0,y0,1,fbeta=(1.2,3.0)),
 "shadow_only":randz(x0,y0,2,shadow=True),
 "haze_only":randz(x0,y0,3,haze=True),
 "mix_weak":randz(x0,y0,4,fbeta=(1.0,5.7),shadow=True,haze=True),
 "mix_strong":randz(x0,y0,5,fbeta=(1.5,1.8),shadow=True,haze=True),
 "mix_shadow":randz(x0,y0,6,fbeta=(1.2,3.0),shadow=True),
}
rows=[]
for name,(x,y) in arms.items():
    for mode in ["raw","shape"]:
        p,sd,dist,_,_=lut_predict(x,y,X,mode); r=evaluate(m,p,dist); r.update(arm=name,mode=mode); rows.append(r)
        print(name,mode,{k:round(v,3) for k,v in r.items() if isinstance(v,float)},flush=True)
# importance reweighting domainrand neighbors toward Cab prior TN(40,18) / Cw prior TN(.0135,.006)
z=np.load(EXP20/"outputs/lut_v2_domainrand.npz"); x,y=z["x"],z["y"]
for mode in ["raw","shape"]:
    p,sd,dist,idx,d=lut_predict(x,y,X,mode)
    for name,wfun in [("cab_prior",lambda yy: stats.norm.pdf(yy[:,1],40,18)),
                      ("cw_prior",lambda yy: stats.norm.pdf(yy[:,0],0.0135,0.006)),
                      ("both_prior",lambda yy: stats.norm.pdf(yy[:,1],40,18)*stats.norm.pdf(yy[:,0],0.0135,0.006))]:
        w=1/(d+1e-6)*wfun(y[idx].reshape(-1,5)).reshape(idx.shape); w/=w.sum(1,keepdims=True)
        pp=np.einsum("ij,ijk->ik",w,y[idx]); r=evaluate(m,pp,dist); r.update(arm=name,mode=mode); rows.append(r)
        print(name,mode,{k:round(v,3) for k,v in r.items() if isinstance(v,float)},flush=True)
# ExtraTrees / MLP on domainrand
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
for name,model in [("extratrees",ExtraTreesRegressor(n_estimators=300,min_samples_leaf=2,n_jobs=4,random_state=0)),
                   ("mlp",MLPRegressor(hidden_layer_sizes=(128,64),max_iter=60,random_state=0))]:
    sc=StandardScaler().fit(x); model.fit(sc.transform(x),y[:,2:5])
    pp=np.zeros((len(X),5)); pp[:,2:5]=model.predict(sc.transform(X))
    r=evaluate(m,pp); r.update(arm=name,mode="domainrand"); rows.append(r)
    print(name,{k:round(v,3) for k,v in r.items() if isinstance(v,float)},flush=True)
pd.DataFrame(rows).to_csv(EXP20/"outputs/ablation.csv",index=False)
