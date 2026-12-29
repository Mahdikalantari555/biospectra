# Synthetic v3 parameter rationale

Evidence first (diagnosis vs Exp20 LUT, real farm spectra): synthetic NDVI
distribution is far too green (NDVI>0.75: 21% synthetic vs 3% real;
NDVI<0.15: 1% vs 20%); at low NDVI/winter real spectra are darker than
synthetic in every band, at high NDVI/summer real red-edge/NIR are brighter
than synthetic reconstruction (+0.05 at B8). Missing/wrongly-independent
variables and the v3 fix:

| Variable | Exp20 v2 | v3 | Rationale |
|---|---|---|---|
| Phenology stage | none; parameters independent | stage by sampled real month, farms asynchronous | LAI/Cab/Cbrown co-vary through the season; independent draws create impossible canopies (high LAI + senescent Cab in spring) |
| LAI | stage mixture, independent | stage ranges 0.05-0.7 bare to 3.0-6.2 peak | sugarcane LAI literature in Exp19 priors; real NDVI shares |
| Cab | uniform 10-90 independent | stage ranges, peak 40-82, senescence 14-48 | chlorophyll rises with canopy development, falls in senescence |
| Cw | uniform 0.004-0.035 independent | tied to Cm via relative water content 0.55-0.92 + stressed tail | leaf water and dry matter are physically coupled; independent Cw/Cm creates unrealistic SWIR |
| Cm | truncnorm independent | stage ranges, senescent leaves heavier (0.008-0.020) | leaf mass per area grows with leaf age |
| Cbrown | 20% senescent tail, independent | stage-tied, senescence 0.08-0.65, bare/trash 0.02-0.45 | brown pigment = senescent/dry leaves and trash blanket, seasonal |
| lidfa/hspot | lidfa 65±8, hspot 0.01-0.10 | stage ranges, hspot up to 0.40 at low LAI | row structure/clumping strongest before canopy closure |
| Soil in PROSAIL | psoil/rsoil wide | 40% wet-soil draw (dark) | irrigated soil under canopy is wet and dark, esp. SWIR |
| Soil gap fraction | Beta mean 0.29, independent | mean falls with LAI (0.72*exp(-0.55 LAI)+0.06) | row gaps close as canopy grows; independent fraction made peak too bare and bare season too green |
| Soil endmember | real bare farm spectra, pooled | + wet variant, SWIR-darkening factor (B11 x0.72, B12 x0.62) | wet soil darkens most in SWIR (water absorption) |
| Trash endmember | none | real low-NDVI autumn farm spectra, fraction stage-tied | sugarcane trash/senescent litter is a real surface component |
| Shadow | none in final mix | scaling by sun zenith and LAI, up to -22% | row shadow at high sun zenith; winter real spectra darker |
| Haze/dust | none in final mix | small haze always, 5% dust events (blue-decaying) | Khuzestan dust; 2020-09-02 is the extreme case |
| Geometry/SRF | uniform ranges, S2A only | real scene date/platform/sun angles, S2A/S2B SRF | seasonal geometry drives part of the seasonal brightness cycle |
| Flat arm | 100% flat | 20% flat-coverage retained | keeps target coverage wide; phenology prior must not become a straitjacket |

Targets unchanged: CWC = 10*Cw*LAI kg/m2, CCC = 0.01*Cab*LAI g/m2,
area-weighted by green fraction. Nothing tuned to SL2P.
