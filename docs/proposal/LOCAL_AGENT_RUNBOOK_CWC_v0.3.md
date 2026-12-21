# راهنمای اجرای محلی پروپوزال CWC نسخه 0.3

**این فایل دستور اجرای ایجنت محلی است. سند علمی مرجع فقط `docs/proposal/PROPOSAL_CWC_v0.3.md` است.**  
این Runbook ترتیب اجرا، قرارداد ورودی/خروجی، کنترل کیفیت و نقاط توقف را مشخص می‌کند؛ اجازه نمی‌دهد نتایج مصنوعی به‌عنوان اعتبارسنجی واقعی گزارش شوند.

### تصمیم اجرایی مالک درباره منابع داده (2026-12-21)

برای پیاده‌سازی اجرایی F5، مالک انتخاب کرده است:
- **Sentinel-2 L2A از Microsoft Planetary Computer** به‌جای HLS؛ downloader رسمی موجود در مخزن `Mahdikalantari555/thesis_implementation` و GeoDataEngine باید reuse شوند.
- **Open-Meteo Archive** به‌عنوان منبع اصلی forcing روزانه (Tmean/Tmin/Tmax، precipitation، FAO-56 ET0 و shortwave radiation). ERA5-Land فقط منبع مقایسه/پشتیبان اختیاری است، نه وابستگی مسیر اصلی.
- این انتخاب، منبع ورودی را عوض می‌کند و نه فرضیه‌ها، تعریف CWC، مدل سه‌حالته یا Gateهای علمی پروپوزال را. observation operator باید با S2 سازگار باشد؛ HLS را با تغییر نام یا تبدیل ظاهری باندها وارد نکن.
- برای اجرای واقعی F5، مسیر downloader کاربر از طریق `experiments/15_khuzestan_deploy/prepare_inputs.py` مصرف می‌شود. هیچ downloader موازی MPC نساز.

## 0. قواعد غیرقابل‌مذاکره

1. ابتدا `AGENTS.md`، این Runbook و کل پروپوزال v0.3 را بخوان.
2. فقط از محیط `micromamba geo` و Python 3.11 استفاده کن. محیط جدید نساز و نسخه‌ی NumPy/SciPy/PROSAIL را بی‌دلیل ارتقا نده.
3. هیچ داده‌ی خام، توکن، کلید API یا فایل شخصی را commit نکن. خروجی‌ها فقط در مسیرهای gitignored و تازه ذخیره شوند.
4. هر اجرا باید در پوشه‌ی جدید باشد؛ خروجی قبلی را overwrite نکن.
5. هر مرحله چهار وضعیت مستقل دارد: **کد آماده، تست نرم‌افزاری، اجرای محلی، پذیرش علمی**. این‌ها را یکی فرض نکن.
6. اجرای F1 تا F5 باید مطابق Gateها باشد. اگر Gate رد شد، متوقف شو، علت و شواهد را در FINDING بنویس و مرحله‌ی بعد را اجرا نکن.
7. همه‌ی تقسیم‌ها در سطح سایت/تاریخ و مطابق پروپوزال باشند. هیچ نمونه‌ی locked-test در انتخاب مدل، آستانه یا پارامتر استفاده نشود.
8. واحدها را در نام ستون‌ها و metadata نگه دار:
   - `LAI`: m² m⁻²
   - `Cw`: cm، معادل تقریبی EWT برگ بر مبنای چگالی آب 1 g cm⁻³
   - `CWC_green = 10 × Cw_cm × LAI`: kg m⁻² زمین؛ فقط آب برگ سبز، نه ساقه/غلاف
   - SMAPVEX VWC/PALS VWC را بدون اثبات تعریف، CWC برگ ننام.
9. هیچ نتیجه‌ی مصنوعی، شبیه‌سازی، خروجی CI یا smoke test را دقت مزرعه‌ای/سنجنده‌ای قلمداد نکن.
10. قبل از commit: `git status`، diff کامل، تست‌های مرتبط، و اطمینان از عدم وجود داده/secret را بررسی کن. طبق سیاست پروژه، تغییرات عادی روی main؛ تغییر پرریسک با branch و PR.

## 1. آماده‌سازی محیط و مخزن

از ریشه‌ی مخزن:

```bash
git status --short --branch
git pull --ff-only origin main
git log -5 --oneline
micromamba run -n geo python --version
micromamba run -n geo python -c "import sys; print(sys.executable)"
```

انتظار: Python 3.11.x و interpreter داخل محیط `geo`.

نصب editable حداقلی (اگر قبلاً نصب نشده):

```bash
micromamba run -n geo python -m pip install -e "studio-app/backend[test,retrieval,prosail-upstream]"
```

نسخه‌ها را ثبت کن:

```bash
micromamba run -n geo python - <<'PY'
import sys, numpy, scipy, sklearn
import prosail
print("python", sys.version)
print("executable", sys.executable)
print("numpy", numpy.__version__)
print("scipy", scipy.__version__)
print("sklearn", sklearn.__version__)
print("prosail", getattr(prosail, "__version__", "unknown"))
PY
```

تست پایه قبل از هر تغییری:

```bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python -m pytest studio-app/backend/tests -q
micromamba run -n geo python -m unittest discover -s experiments/10_data_feasibility/tests -v
```

اگر تست پایه fail شد، اول آن را triage کن؛ با baseline قرمز به آزمایش علمی نرو.

## 2. F0 — امکان‌سنجی داده (اولین Gate واقعی)

### 2.1 دریافت منابع عمومی و بررسی اولیه

یک نام خروجی یکتا انتخاب کن. مثال زیر فقط نمونه است؛ اگر مسیر وجود دارد نام تازه بساز:

```bash
F0_OUT="experiments/10_data_feasibility/data/f0_$(date -u +%Y%m%dT%H%M%SZ)"
micromamba run -n geo python experiments/10_data_feasibility/run_f0.py --out-dir "$F0_OUT"
```

این اجرا GROUNDED EO را دریافت می‌کند و schema/date screen را انجام می‌دهد. فایل‌های اصلی:
- `f0_report.md` و `f0_report.json`
- `source_inventory.json`
- CSVهای دانلودشده و گزارش checksum

### 2.2 SMAPVEX16

توکن Earthdata را در shell محلی تنظیم کن؛ **هرگز آن را در چت، log یا فایل Git ننویس**:

```bash
read -rsp "Earthdata token: " EARTHDATA_TOKEN; export EARTHDATA_TOKEN; echo
micromamba run -n geo python experiments/10_data_feasibility/run_f0.py \
  --out-dir "experiments/10_data_feasibility/data/f0_smapvex_$(date -u +%Y%m%dT%H%M%SZ)" \
  --download-nsidc --stac-screen
unset EARTHDATA_TOKEN
```

اگر API به‌جای Bearer token به روش رسمی دیگری نیاز داشت، طبق مستندات Earthdata پیاده‌سازی کن؛ token را در command-line argument قرار نده.

### 2.3 بررسی‌های تکمیلی اجباری F0

اسکریپت فعلی F0 یک inventory و scene-footprint candidate تولید می‌کند. این‌ها **به‌تنهایی F0 را پاس نمی‌کنند**. اگر در کد موجود نیست، قبل از اعلام Gate باید پیاده‌سازی و تست شود:

- استخراج نام، واحد، معنای فیزیکی، روش اندازه‌گیری، support مکانی/زمانی و نوع گیاه برای تمام ستون‌های SMAPVEX16 از guide رسمی همان collection.
- تطبیق رکورد ground با Sentinel-2 در بازه‌ی ±۲ روز؛ دانلود/خواندن SCL واقعی و ارزیابی pixel/footprint QA در پشتیبانی مکانی متناظر. فقط وجود asset یا داخل بودن نقطه در footprint کافی نیست.
- ثبت scene ID، sensing time، platform، processing baseline، cloud/shadow/water exclusion، SCL class، فاصله‌ی زمانی، دلیل حذف و تعداد نمونه‌های باقی‌مانده.
- جلوگیری از نشت مکانی/زمانی در matchup؛ اگر footprint نمونه و پیکسل S2 هم‌مقیاس نیستند، روش aggregation و عدم‌قطعیت آن را مستند کن.
- بررسی CRO/GRA و فصل واقعی رشد در GROUNDED EO. گروه‌بندی calendar-year صرفاً proxy است؛ تا زمانی که season definition تأیید نشده آن را «فصل» گزارش نکن.
- دانلود/دریافت نسخه‌ی مجاز AmeriFlux US-Ne1، US-Ne2 و US-Ne3 با ثبت نسخه، DOI، license، attribution و پوشش زمانی. اگر login لازم است، فقط از credential محلی رسمی استفاده کن.
- برای forcing اصلی، Open-Meteo Archive را برای هر سایت/مختصات دریافت کن؛ نام متغیر، واحد، timezone، aggregation روزانه و تاریخ درخواست را ثبت کن. ET0 باید از متغیر رسمی FAO-56 API گرفته شود. ERA5-Land فقط برای مقایسه/پشتیبان اختیاری است.
- مشخص کردن اینکه آیا منبع مستقیم و قابل دفاع برای CWC برگ وجود دارد یا فقط VWC کل گیاه/PALS داریم. این دو هدف قابل جایگزینی خودکار نیستند.
- ثبت checksum، citation، DOI، نسخه و مجوز هر منبع.

### 2.4 خروجی و تصمیم F0

فایل نهایی را بساز/به‌روزرسانی کن:
`experiments/10_data_feasibility/FINDING.md` و در خروجی اجرای محلی `F0_data_feasibility.md`.

جدول Gate باید برای هر مورد مقدار عددی داشته باشد:
- تعداد رکوردهای ground واجد شرایط و تعداد site-seasonها
- تعداد matchهای ±۲ روز قبل از QA و بعد از pixel-level QA
- تفکیک تعداد S2A/S2B و baselineها
- تعداد نمونه‌ی معتبر برای LAI و برای هر متغیر آب، با تعریف و واحد دقیق
- تعداد روز/سایت قابل استفاده‌ی AmeriFlux و Open-Meteo (و در صورت اجرا، ERA5-Land مقایسه‌ای)
- baseline قابل ارزیابی برای H1 و تعداد نمونه‌ی قابل مقایسه

**F0 PASS فقط با شواهد واقعی**: مرجع سازگار و تعریف‌شده، matchup واقعی و QAشده، امکان ارزیابی baseline و مستند بودن محدودیت‌های مقیاس/تعریف هدف. اگر مرجع مستقیم CWC موجود نیست، صریحاً تعیین کن H1 قابل آزمون هست یا نه؛ VWC را به‌جای CWC معرفی نکن.

اگر F0 fail یا unresolved است: F1 را روی داده‌ی واقعی شروع نکن. فقط تست‌های نرم‌افزاری و pilot مصنوعی مجازند.

## 3. F1 — بازیابی تک‌تاریخ R

کد پایه:
- هسته‌ی مدل: `studio-app/backend/src/biospectra/retrieval/ensemble.py`
- forward PROSAIL و SRF: `experiments/shared/retrieval_core.py`
- runner: `experiments/11_retrieval_mlp/train.py`

### 3.1 کنترل SRF و forward model

از SRF رسمی موجود در repository استفاده کن و provenance/hash را ثبت کن:
`experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv`.

قبل از آموزش، ساختار، band mapping، طول موج، response normalization، پوشش طیفی و سازگاری PROSPECT-D + 4SAIL را audit کن. اگر SRF رسمی S2B موجود/قابل‌استفاده نیست، نبود آن را گزارش کن؛ SRF سنجنده‌ها را بدون منبع معتبر کپی یا تقریب نزن. HLS مسیر اصلی F5 نیست.

### 3.2 آموزش پایه‌ی مصنوعی

فقط پس از F0 PASS، دستور کامل پیش‌فرض:

```bash
F1_OUT="experiments/11_retrieval_mlp/outputs/main_$(date -u +%Y%m%dT%H%M%SZ)"
PYTHONPATH=studio-app/backend/src micromamba run -n geo python \
  experiments/11_retrieval_mlp/train.py \
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --samples 80460 --models 12 --max-iter 500 --seed 42 \
  --out "$F1_OUT/model.joblib"
```

ابتدا یک smoke کوچک با output جداگانه اجرا کن؛ سپس full run را اجرا کن. هر دو را جداگانه گزارش کن. مدل ۱۲ عضوی، یک hidden layer و ۵ نورون دارد. split پیش‌فرض 70/15/15 است؛ test قفل‌شده نباید در انتخاب hyperparameter دخالت کند.

### 3.3 تکمیل ارزیابی F1 روی داده‌ی واقعی

runner فعلی، آموزش synthetic و metrics synthetic را فراهم می‌کند؛ ایجنت باید مسیر ارزیابی واقعی را تکمیل کند، نه اینکه metrics مصنوعی را به‌عنوان H1 ارائه کند:
- preprocessing و باندهای یکسان با مقاله‌ی Ma را از متن کامل بازخوانی کن؛ اگر دقیقاً قابل بازتولید نیست، نام آن را «بازسازی الهام‌گرفته از Ma» بگذار نه reproduction.
- تطبیق sample-to-pixel را فقط از F0 تأییدشده بخوان.
- baselineهای NDMI و SNAP را روی دقیقاً همان نمونه‌ها، maskها، واحدها و splitها بساز.
- در صورت دسترسی، مدل/پیش‌پردازش مرجع Ma را از نویسندگان درخواست/مقایسه کن.
- RMSE/MAE/Bias/R² را برای LAI، Cw و CWC با واحد گزارش کن؛ absolute و rank-based مقایسه‌ی SMAPVEX16 را جدا نگه دار.
- bootstrap را در سطح سایت/تاریخ انجام بده، نه pixelهای هم‌بسته.
- H1 را دقیقاً طبق آستانه‌ی پروپوزال داوری کن. اگر فاصله از مرجع Ma بیش از 0.03 بود، پیاده‌سازی/تعریف هدف/واحد/پیش‌پردازش را audit کن و قبل از ادامه اصلاح کن.

**Gate F1:** H1 باید بررسی و تعیین تکلیف شده باشد. شکست H1 یعنی توقف و بازبینی R؛ به F2 علمی نرو.

## 4. F2 — twin و شناسایی‌پذیری

کد قابل استفاده:
- `studio-app/backend/src/biospectra/temporal/state_space.py`
- `studio-app/backend/src/biospectra/temporal/identifiability.py`
- `experiments/12_twin_identifiability/run_synthetic.py`

Runner فعلی یک آزمون حساسیت محلی روی process model ساده است؛ **به‌تنهایی twin کامل PROSAIL-rendered پروپوزال نیست**. تکمیل الزامی:
1. مسیرهای روزانه‌ی truth برای `[LAI, Cw, S]` و ورودی پنهان `I` بساز.
2. با PROSAIL-D و SRF رسمی، reflectance هر تاریخ را render کن؛ همان observation operator سنجنده را استفاده کن.
3. نویز سنجنده، ابر/سایه، missing dates و خطای process model را به‌صورت سناریوهای مستقل و با seed ثابت اعمال کن.
4. با retrieval منجمد F1، `[LAI, Cw]` را بازیابی کن؛ سپس حساسیت خروجی‌ها نسبت به حالت اولیه و پارامترهای process را با مقیاس‌بندی درست محاسبه کن.
5. سناریوهای dry-down، wet/rain، irrigation pulse، missing observations، observation noise و process misspecification را مقایسه کن.
6. negative control بساز؛ رتبه‌ی Jacobian، singular values و condition number را ذخیره کن.
7. فقط پارامترهای قابل‌شناسایی را گزارش کن. Local full-rank به معنی global identifiability نیست.

اجرای smoke موجود:

```bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/12_twin_identifiability/run_synthetic.py
```

خروجی در `experiments/12_twin_identifiability/outputs/synthetic/` است و فقط smoke است. Runner کامل را با output جدید اجرا و `FINDING.md` را به‌روز کن.

**Gate F2:** اگر Cw و S جداگانه شناسایی‌پذیر نیستند، طبق پروپوزال ادعای جداگانه‌ی آن‌ها را حذف کن و خروجی/ادعا را به CWC و رخداد آبیاری قابل دفاع محدود کن. اگر هیچ‌یک از Cw/S/I قابل‌شناسایی نیستند، مدل بیلان آب را به هموارساز آماری تقلیل بده و صریحاً ثبت کن.

## 5. F3 — مدل فرایند، EKF/UKF و RTS

کد reusable:
- `biospectra.temporal.state_space.CanopyWaterProcess`
- `biospectra.temporal.kalman.ekf_rts_smoother`
- `experiments/13_kalman_smoother/run_synthetic.py`

Runner موجود synthetic است و از همان process برای تولید و فیلتر استفاده می‌کند؛ این فقط تست integration است.

ترتیب تکمیل:
1. پارامترها و واحدهای معادلات پروپوزال را freeze و در config ثبت کن: GDD، بارش، ET0، LAI growth/senescence، `f_W(S)`، `Cw_max g(S)`، `tau`، ظرفیت خاک و `Kc(LAI)`.
2. از Open-Meteo daily forcing تأییدشده برای هر سایت/مزرعه استفاده کن؛ timezone=UTC، واحدها و روزانه‌سازی را مستند کن. ET0 از متغیر FAO-56 Open-Meteo می‌آید. ERA5-Land فقط در صورت مقایسه‌ی مستقل استفاده شود.
3. مشاهده‌ی R را به ترتیب تاریخ به `[LAI,Cw]` و covariance متناظر تبدیل کن. covariance ensemble را empirical calibrated فرض نکن؛ تا زمان calibration فقط diagnostic است.
4. EKF را اجرا کن؛ اگر غیرخطی بودن/خطی‌سازی مشکل‌ساز شد، UKF را فقط با آزمون و توجیه اضافه کن. RTS را روی خروجی filter اجرا کن.
5. داده‌ی گمشده و کانال‌های جزئی، innovation، innovation covariance، PSD و boundهای state را کنترل کن.
6. پارامترهای ایستا را فقط با likelihood/innovation و روی داده‌ی train/validation تخمین بزن؛ locked test ممنوع.
7. اگر برازش پارامترها rank-deficient یا ill-conditioned است، فقط ترکیب‌های identifiable را گزارش کن.
8. harvest/cut reset فقط با قاعده‌ی از پیش تعریف‌شده و شاهد کافی؛ reset را از anomaly یا ابر اشتباه نگیر.
9. H2/H3 را روی GROUNDED EO و SMAPVEX16؛ H4/H5 را به‌عنوان سازگاری کارکردی روی Mead ارزیابی کن. ET برج CWC ground truth نیست.
10. baseline تک‌تاریخ و smoother را روی split/نمونه‌ی یکسان مقایسه کن؛ bootstrap site/date و uncertainty calibration را ثبت کن.

اجرای smoke:

```bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/13_kalman_smoother/run_synthetic.py
```

**Gate F3:** H2–H5 را جداگانه داوری کن. اگر smoother بهبود نداد یا بدتر کرد، نتیجه‌ی منفی را حفظ کن؛ داده/معیار را برای ساختن بهبود دستکاری نکن.

## 6. F4 — امتناع (abstention)

کد reusable:
- `biospectra.temporal.abstention`
- `experiments/14_abstention/run_synthetic.py`

Runner موجود فقط رابطه‌ی مصنوعی score/error را بررسی می‌کند. برای داده‌ی واقعی:
1. scoreهای OOD را از معیارهای از پیش تعیین‌شده‌ی پروپوزال تولید کن: SCL/Fmask، فاصله‌ی kNN/Mahalanobis از training domain، innovation anomaly، و LAI بسیار پایین/خاک لخت.
2. reason codeها را مستقل نگه دار؛ یک ماسک نهایی بدون دلیل حذف نساز.
3. threshold را فقط روی validation تعیین کن. test صرفاً برای گزارش نهایی.
4. coverage-risk curve، تعداد پذیرفته/ردشده، error پذیرفته‌ها، stratification بر حسب سایت/تاریخ و confidence interval را گزارش کن.
5. uncertainty مدل را conformal یا تضمین پوشش 90٪ ننام. Conformal فقط اگر calibration split، exchangeability و n کافی برقرار باشد و دقیقاً مطابق پروپوزال اجرا شود.

اجرای smoke:

```bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/14_abstention/run_synthetic.py
```

**Gate F4:** H6 باید روی داده‌ی مستقل ارزیابی شود. اگر داده‌ی calibration کافی نیست، فقط «عدم‌قطعیت مدل» و reason codes گزارش شوند؛ ادعای conformal ممنوع.

## 7. F5 — انتقال منجمد به خوزستان

مسیر داده‌ی فعلی کاربر: 32 مزرعه‌ی KSC، پنج سال. برای اجرای F5 طبق تصمیم مالک، optical از Sentinel-2 L2A در Microsoft Planetary Computer و forcing روزانه از Open-Meteo Archive است. HLS L30/S30 و Sentinel-1 در داده‌های عملیاتی دیگر موجودند، اما ورودی اصلی این پیاده‌سازی نیستند؛ رادار S1 جزو نسخه‌ی اصلی این پروپوزال نیست.

ساختار جدید را طبق پروپوزال ایجاد کن:
`experiments/15_khuzestan_deploy/`
(مسیر `15_unknown_irrigation` آزمایش قدیمی و مستقل است؛ آن را overwrite یا rename نکن.)

الزامات:
- مدل R، process parameters و abstention thresholds را بعد از F1–F4 freeze کن؛ hash همه‌ی artifactها و configها را ثبت کن.
- از downloader تعاملی موجود در `thesis_implementation/scripts/download_sentinel2_interactive.py` استفاده کن. ده باند مدل به‌علاوه‌ی SCL را با `--resolution 20` دریافت کن. باندهای پیوسته bilinear و SCL فقط nearest-neighbour به شبکه‌ی مشترک 20 m منتقل شوند.
- scale بازتابندگی را از metadata واقعی asset/GeoDataEngine تأیید کن؛ از اعمال دو باره‌ی 0.0001 جلوگیری کن.
- solar geometry باید از MTL و view geometry از metadata معتبر استخراج شود. اگر view zenith/relative azimuth موجود نیست، مدل retrieval را با زاویه‌ی فرضی اجرا نکن؛ این یک blocker صریح است.
- از `experiments/15_khuzestan_deploy/prepare_inputs.py` برای ساخت bundle استفاده کن. NPZ باید CRS، affine transform، grid shape/resolution، تاریخ‌های نامنظم Sentinel-2 و محور روزانه‌ی Open-Meteo را جدا نگه دارد.
- Open-Meteo را برای هر مزرعه/مختصات نماینده جداگانه دریافت کن؛ forcing منطقه‌ای واحد را بدون تحلیل حساسیت به 32 مزرعه تعمیم نده. missing forcing را پرچم بزن.
- اجرای برداری/بچ‌شده روی 32 مزرعه؛ هیچ loop پیکسلی کند بدون benchmark.
- خروجی‌ها: CWC هفتگی/تاریخی، sigma، S نسبی (فقط اگر F2 اجازه داده)، احتمال/پرچم رخداد آبیاری (فقط اگر identifiability اجازه داده)، پذیرش/امتناع و reason code.
- GeoTIFFها CRS، transform، nodata، units، timestamp و provenance داشته باشند؛ سری زمانی و farm summary به CSV/Parquet.
- H7 فقط L1/L2: درصد پذیرش، سازگاری فنولوژی، رخدادهای قابل مشاهده و plausibility. بدون ground truth محلی، صحت یا دقت نیشکر ادعا نشود.
- اگر acceptance کمتر از 30٪ شد، کل منطقه را خارج از دامنه اعلام کن؛ threshold را برای افزایش پوشش دستکاری نکن.

هیچ اجرای F5 پیش از عبور از F4 و freeze شدن مدل انجام نشود.

## 8. F6 — نگارش و بسته‌بندی شواهد

پس از اتمام gateها:
- جدول فرضیه‌های H1–H7 با status: supported / rejected / inconclusive.
- جدول داده‌ها، DOI، license، version، units، support مکانی/زمانی، checksum.
- جدول مدل‌ها و baselineها، splitها، seedها و config hash.
- جدول نتایج با n واقعی، CI، exclusions، failures، boundary hits و runtime/RSS.
- محدودیت‌ها: target mismatch، عدم‌قطعیت کالیبره‌نشده، عدم دسترسی به reference محلی، domain shift و نتایج منفی.
- هیچ ادعای صنعتی فراتر از «لایه‌ی پایش»؛ خروجی توصیه‌ی آبیاری مستقیم نیست.

## 9. قرارداد خروجی هر مرحله

هر مرحله باید در پوشه‌ی خودش داشته باشد:
- `README.md`: روش و دستور اجرا
- `FINDING.md`: سؤال، فرضیه، طراحی، معیار پذیرش، وضعیت pending/executed/reviewed، نتایج واقعی و محدودیت
- `outputs/<run_id>/run_metadata.json`: commit SHA، timestamp UTC، environment/package versions، command، config/hash، seed، data checksums، elapsed time و peak RSS
- `summary.json` + CSV/GeoTIFFهای لازم
- log کامل و فهرست خطا/هشدارها

داده‌ی خام و credential داخل Git ممنوع. اگر اجرای بزرگ قطع شد، run را ناقص علامت بزن؛ خروجی ناقص را به‌عنوان نتیجه ثبت نکن.

## 10. گزارش نهایی به مالک

گزارش نهایی کوتاه و مستند باشد:
1. هر فاز: implemented / tested / executed / reviewed / gate decision.
2. دستور دقیق، exit code، زمان، peak RSS، seed و محیط.
3. مسیر همه‌ی artifactها و hash commit.
4. جدول H1–H7 با شواهد و محدودیت.
5. موارد fail/blocked و اقدام بعدی.
6. صریحاً اعلام کن کدام کارها اجرا نشده‌اند.

**توقف نهایی:** اگر دسترسی Earthdata/AmeriFlux/CDS یا داده‌ی معتبر کافی نیست، کد و smoke test را آماده نگه دار، اما ادعای اعتبارسنجی/انتقال علمی نکن و از مالک فقط دسترسی لازم را بخواه.
