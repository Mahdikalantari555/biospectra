import { Badge, Card, Note, Td, Th } from "../components/ui";
import { PARAMETER_CATALOG, GROUP_LABELS_FA, CatalogEntry } from "../model/parameterCatalog";
import { FIXTURE_META } from "../data/validationFixtures";
import { RESULTS_VERSION } from "../experiments";
import { BookOpen, Database, FileCode2, Quote, TriangleAlert } from "lucide-react";

const GROUPS: CatalogEntry["group"][] = ["leaf", "canopy", "sugarcane", "background", "weed", "geometry"];

export default function Docs() {
  return (
    <div className="flex flex-col gap-4">
      <Card title="روش‌شناسی — SugarcaneRTM‑Hybrid" subtitle="معادلات و تقریب‌های هر ماژول، به همان ترتیبی که در کد اجرا می‌شوند" icon={<BookOpen size={18} />}>
        <div className="grid gap-3 lg:grid-cols-2">
          <MethodCard tag="A" title="نوری برگ — PROSPECT‑D">
            <p>برگ به‌عنوان N لایه فشرده با ضریب شکست <span className="num">n(λ)</span>. ضریب جذب کل هر لایه:</p>
            <Eq>k(λ) = [C_ab·k_ab + C_ar·k_car + C_anth·k_anth + C_brown·k_brown + C_w·k_w + C_m·k_m] / N</Eq>
            <p>ضخامت نوری لایه با انتگرال نمایی <span className="num">τ = (1−k)e^(−k) + k²·E₁(k)</span>، بازتاب/عبور تک‌لایه (Allen 1969) با عبور سطح ایزوتروپیک (Stern 1964، زاویه α=40°) و تجمیع N لایه با بازگشت استوکس (1862). ضرایب جذب ویژه (SAC) عیناً از داده رسمی PROSPECT‑D (Feret et al. 2017) جاسازی شده‌اند — هیچ عدد دست‌سازی در منحنی‌های جذب وجود ندارد.</p>
            <p className="text-faint">وضعیت PROSPECT‑PRO: پارامترسازی C_w و C_m مستقل (سبک PRO) فعال است؛ افزودن جزء C_bc نیازمند فایل ضرایب رسمی PRO است و به‌عنوان ارتقای بعدی ثبت شده — طبق اصل ۱ بدون منبع وارد نمی‌شود.</p>
          </MethodCard>

          <MethodCard tag="B" title="ساختار تاج + حل‌گر چهار-جریان — FourSAIL">
            <p>توزیع زاویه برگ: توزیع بیضوی کمپبل (1990) از MFIA با ۱۸ کلاس زاویه — چون MFIA نیشکر در ادبیات مستقیماً اندازه‌گیری شده (Luo 2013). ضرایب خاموشی <span className="num">k_s, k_o</span> و توابع پراکندگی حجمی از انتگرال‌گیری <span className="num">volscatt</span> روی کلاس‌ها.</p>
            <p>حل تحلیلی چهار-جریان Verhoef (1984/2007): جریان‌های مستقیم/منتشر نزولی و صعودی، برهم‌کنش با پس‌زمینه، و تابع هات‌اسپات با انتگرال سیمپسون نمایی ۲۰ گامی روی <span className="num">α = (d_so/hot)·2/(k_s+k_o)</span>.</p>
            <Eq>SDR = (1−s_ky)·r_sot + s_ky·r_dot &nbsp;&nbsp;(اختلاط کلاسیک SAIL)</Eq>
          </MethodCard>

          <MethodCard tag="B+" title="ماژول هندسه ردیف (تقریب مرتبه اول)">
            <p>سطح مقطع مستطیلی ردیف با تناوب <span className="num">s</span>، عرض تاج <span className="num">w</span> و ارتفاع <span className="num">h</span>. برای آزیموت نسبی <span className="num">Δφ</span>:</p>
            <Eq>باند سایه خورشید: L_s = h·tanθ_s·|sin Δφ_s|</Eq>
            <Eq>باند استتار دید: L_v = h·tanθ_v·|sin Δφ_v|</Eq>
            <Eq>خاک مرئی: f_vis = max(0, (s−w) − L_v)/s ؛ سهم آفتاب‌گیر: f_sun = clamp(((s−w)−L_s)/(s−w), 0, 1)</Eq>
            <p>خاک سایه‌دار فقط نور منتشر می‌گیرد ⇒ در فرمول‌بندی ضریب بازتاب، با <span className="num">s_ky</span> مقیاس می‌شود. پس‌زمینه مؤثر برای دو جریان مستقیم/منتشر جدا ساخته می‌شود (bgDir/bgDif). <b>محدودیت ثبت‌شده:</b> کوپلینگ کامل ردیف در چهار-جریان (معادل SAILrow) در فاز بعدی است؛ ماژول فعلی تنها شرایط مرزی پس‌زمینه را تعدیل می‌کند و آزمون فرسایشی E5 بزرگی اثرش را کمّی می‌کند.</p>
          </MethodCard>

          <MethodCard tag="C" title="پس‌زمینه و لایه‌ها">
            <p><b>خاک:</b> اختلاط خطی طیف‌های مرجع خشک/تر 4SAIL با اسکالر روشنایی (رویه رایج PROSAIL؛ Atzberger 2003). برای خوزستان باید با طیف خاک محلی جایگزین شود (رابط آماده است).</p>
            <p><b>ترش + ساقه:</b> به‌جای طیف دست‌ساز، هر دو با PROSPECT‑D تولید می‌شوند — ترش: برگ کاملاً قهوه‌ای خشک (C_brown=1, C_w=0.003)؛ ساقه: بافت آبدار کم‌کلروفیل (C_w≈0.025, C_ab≈15). تقریب: ساقه به‌عنوان بافت تخت و لامبرتی، هندسه استوانه‌ای در v1 حل نمی‌شود.</p>
            <p><b>علف هرز:</b> SAIL دوم (LAI، LIDF و بیوشیمی مستقل) روی پس‌زمینه؛ خروجی‌های r_sot/r_dot آن به‌عنوان bgDir/bgDif لایه اصلی. کوپلینگ مرتبه اول: پراکندش چندگانه بین‌لایه‌ای فراتر از BRDF پس‌زمینه لحاظ نمی‌شود (مستند).</p>
          </MethodCard>

          <MethodCard tag="E" title="عملگر سنجنده — Sentinel-2">
            <p>بازتاب هر باند = کانوالوشن طیف ۱ نانومتری با SRF میانگین رسمی S2A (سند ESA <span className="num">COPE‑GSEG‑EOPG‑TN‑15‑0007 v4.0, 2024</span>)، نرمال‌شده به جمع ۱. طول‌موج‌های معادل استخراجی با جدول ESA منطبق‌اند (اختلاف &lt;0.1nm). باندهای بازیابی: B2–B8A, B11, B12 (ده باند پوشش گیاهی؛ B9 بخار آب و B10 سیروس خارج از بازیابی).</p>
          </MethodCard>

          <MethodCard tag="F" title="وارون‌سازی و عدم‌قطعیت">
            <p>نمونه‌گیری Latin Hypercube در بازه‌های مستند (seed ثابت ⇒ تکرارپذیر). تابع هزینه:</p>
            <Eq>cost = (1/n_b)·Σ_b [(R_obs,b − R_sim,b)/σ_b]² ، σ_b = 0.02·R_b + 0.003</Eq>
            <p>وزن‌دهی شبه‌بیزی اعضای LUT با جمله خطای ساختاری مدل (model discrepancy):</p>
            <Eq>w_i ∝ exp(−χ²_i/2) ، σ_eff,b = √(σ_obs,b² + σ_model²) ، σ_model = 0.011</Eq>
            <p>برآوردگر: میانگین وزنی پسین (در آزمون‌های کالیبراسیون نسبت به best‑K دقیق‌تر بود)؛ عدم‌قطعیت: چندک‌های وزنی ۵٪/۹۵٪. شناسایی‌پذیری: ماتریس حساسیت نرمال + پروفایل هزینه حاشیه‌ای از LUT.</p>
          </MethodCard>
        </div>
      </Card>

      <Card title="کاتالوگ پارامترها و منابع" subtitle="اصل ۱: هیچ پارامتری بدون منبع یا توجیه فیزیکی وارد مدل نشده" icon={<Database size={18} />}>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead><tr><Th>نماد</Th><Th>پارامتر</Th><Th>واحد</Th><Th>بازه</Th><Th>نومینال</Th><Th>آزاد در وارون‌سازی</Th><Th>منبع</Th></tr></thead>
            <tbody>
              {GROUPS.map((g) => (
                <GroupRows key={g} group={g} />
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="محدودیت‌ها و فرض‌های صریح" icon={<TriangleAlert size={18} />}>
          <ul className="list-inside list-disc space-y-2 text-[12.5px] leading-6 text-ink/90">
            <li>حل‌گر یک‌بعدی/همگن به‌همراه تصحیح هندسی مرتبه‌اول ردیف؛ کوپلینگ کامل ردیف در چهار-جریان (SAILrow) و حل سه‌بعدی واقعی در فاز بعدی — فقط اگر آزمایش‌ها ضرورت نشان دهند.</li>
            <li>ساقه به‌صورت بافت تخت لامبرتی تقریب زده شده؛ هندسه استوانه‌ای و جهت‌گیری عمودی ساقه‌ها در v1 حل نمی‌شود.</li>
            <li>کوپلینگ لایه علف هرز مرتبه اول است (بدون پراکندش چندگانه کامل بین‌لایه‌ای).</li>
            <li>طیف‌های خاک مرجع عمومی‌اند؛ خاک‌های خوزستان (شور/آهکی) باید با کتابخانه طیفی محلی یا نمونه‌برداری جایگزین شوند.</li>
            <li>N و Cm در سطح تاج از ۱۰ باند S2 قابل شناسایی نیستند (E7) ⇒ ثابت فرض شده‌اند؛ اگر داده طیف‌نگار میدانی در دسترس باشد باید آزاد شوند.</li>
            <li>درصد رطوبت غلاف (LSM) خروجی این مدل نیست؛ ماژول فیزیولوژیک جداگانه با رابطه معتبر EWT-برگ ↔ رطوبت-غلاف نیاز دارد (طبق طرح، خارج از فاز جاری).</li>
            <li>همه «حقایق» در آزمایش‌ها شبیه‌سازی‌شده‌اند و هیچ‌جا به‌عنوان داده میدانی معرفی نمی‌شوند (اصل ۲).</li>
          </ul>
        </Card>

        <Card title="مرز ادعاهای علمی" subtitle="چه چیزی را می‌توان ادعا کرد و چه چیزی را نه — بدون داده محلی" icon={<Quote size={18} />}>
          <table className="w-full">
            <thead><tr><Th>نتیجه</Th><Th>قابل ادعا؟</Th><Th>شواهد این ساخت</Th></tr></thead>
            <tbody>
              <tr><Td className="!whitespace-normal">صحت محاسبات و پیاده‌سازی فیزیکی</Td><Td><Badge tone="pass">بله</Badge></Td><Td className="!whitespace-normal text-[11px] text-muted">تطابق ۳×۱۰⁻⁷ با مرجع مستقل + ۹ آزمون فیزیکی (E1)</Td></tr>
              <tr><Td className="!whitespace-normal">واقع‌نمایی طیف‌های شبیه‌سازی‌شده</Td><Td><Badge tone="pass">بله</Badge></Td><Td className="!whitespace-normal text-[11px] text-muted">روند فنولوژیک سازگار با ادبیات (E3)</Td></tr>
              <tr><Td className="!whitespace-normal">ارزش افزوده ساختار نیشکر در سناریوی کنترل‌شده</Td><Td><Badge tone="pass">بله</Badge></Td><Td className="!whitespace-normal text-[11px] text-muted">بهبود ٪۷۵ RMSE-LAI و ٪۸۱ EWT در برابر فرض ژنریک (E4)</Td></tr>
              <tr><Td className="!whitespace-normal">ضرورت ماژول ردیف/علف هرز</Td><Td><Badge tone="pass">بله</Badge></Td><Td className="!whitespace-normal text-[11px] text-muted">آزمون‌های فرسایشی E5/E6 + هم‌راستایی با MDPI 2025</Td></tr>
              <tr><Td className="!whitespace-normal">دقت واقعی EWT در نیشکر خوزستان</Td><Td><Badge tone="fail">خیر</Badge></Td><Td className="!whitespace-normal text-[11px] text-muted">نیازمند اندازه‌گیری میدانی مستقل (فاز ۴)</Td></tr>
              <tr><Td className="!whitespace-normal">انتقال‌پذیری به همه ارقام/مناطق</Td><Td><Badge tone="fail">خیر</Badge></Td><Td className="!whitespace-normal text-[11px] text-muted">بدون اعتبارسنجی محلی ادعا نشود</Td></tr>
            </tbody>
          </table>
        </Card>
      </div>

      <Card title="تکرارپذیری" subtitle="هر عددی که در این برنامه می‌بینید یا در مرورگر شما بازتولید می‌شود یا از اجرای ثبت‌شده زیر آمده است" icon={<FileCode2 size={18} />}>
        <div className="grid gap-3 lg:grid-cols-3">
          <Note tone="info">
            <b>تولید داده‌های مرجع</b>
            <p className="num mt-1 rounded bg-[#0a100d] px-2 py-1.5 text-[11px]" dir="ltr">pip install prosail openpyxl<br />python3 tools/generate_data.py</p>
            <p className="mt-1 text-[11px] text-faint">خروجی: src/data/prospectSpectra.ts, soilSpectra.ts, sentinel2Srf.ts, validationFixtures.ts • مرجع: {FIXTURE_META.referencePackage}</p>
          </Note>
          <Note tone="info">
            <b>اجرای headless کمپین آزمایش‌ها</b>
            <p className="num mt-1 rounded bg-[#0a100d] px-2 py-1.5 text-[11px]" dir="ltr">npx esbuild tools/run_campaign.ts --bundle --platform=node --format=esm --outfile=/tmp/c.mjs<br />node /tmp/c.mjs</p>
            <p className="mt-1 text-[11px] text-faint">خروجی: tools/data/results.json (همان ساختار نتایج زنده مرورگر) • زمان ≈ ۲۰ ثانیه</p>
          </Note>
          <Note tone="info">
            <b>اعتبارسنجی عددی</b>
            <p className="num mt-1 rounded bg-[#0a100d] px-2 py-1.5 text-[11px]" dir="ltr">npx esbuild tools/test_entry.ts --bundle --platform=node --format=esm --outfile=/tmp/t.mjs && node /tmp/t.mjs</p>
            <p className="mt-1 text-[11px] text-faint">فیکسچر برگ/تاج + ۹ آزمون فیزیکی • seeds ثابت: LUTها ۱۰۱/۲۰۲/۳۰۳/۶۰۰+/۹۱۰+ • نسخه نتایج v{RESULTS_VERSION}</p>
          </Note>
        </div>
      </Card>

      <Card title="مآخذ کلیدی" icon={<Quote size={18} />}>
        <ol className="list-decimal space-y-2 pr-5 text-[12px] leading-6 text-ink/90">
          <li>Féret, J.-B., et al. (2017). PROSPECT-D: towards modeling leaf optical properties through a complete decomposition of leaf chemical composition. <i>Remote Sensing of Environment</i> 202, 13–21.</li>
          <li>Verhoef, W., Jia, L., Xiao, Q., Su, Z. (2007). Unified optical-thermal four-stream radiative transfer theory for homogeneous vegetation canopies. <i>IEEE TGRS</i> 45(6), 1808–1822. • Verhoef, W. (1984). Light scattering by leaf layers… <i>RSE</i> 14, 125–141.</li>
          <li>Gomez-Dans, J. (2018). <span className="num" dir="ltr">prosail v2.0.5</span> [Python package, GPLv3] — مرجع تولید فیکسچرهای اعتبارسنجی.</li>
          <li>ESA (2024). Sentinel-2 Spectral Response Functions, <span className="num" dir="ltr">COPE-GSEG-EOPG-TN-15-0007 v4.0</span>. sentiwiki.copernicus.eu</li>
          <li>Luo, J., Que, Y., Zhang, H., Xu, L. (2013). Seasonal variation of the canopy structure parameters and its correlation with yield-related traits in sugarcane. <i>The Scientific World Journal</i> 2013:801486. (LAI و MFIA مرحله‌ای ۱۷ رقم)</li>
          <li>Investigating the Influence of the Weed Layer on Crop Canopy Reflectance and LAI Inversion… in a Sugarcane Field (2025). <i>Remote Sensing</i> 17(12):2014. mdpi.com</li>
          <li>Agrometeorological Aspects of Sugarcane (2024). IntechOpen. (مسیر فصلی LAI ۰.۵→۸)</li>
          <li>Jacquemoud, F., et al. (1995). Extraction of vegetation biophysical parameters by inversion of the PROSPECT+SAIL models on sugar beet canopy reflectance data. <i>RSE</i> 54, 53–67. (قیدهای وارون‌سازی)</li>
          <li>Row Spacing, Cultivar and Crop Effects on Sugarcane LAI and Yields (2017). ASA/CSSA/SSSA Intl. Meeting. (فاصله ردیف ۱.۲–۱.۸ متر)</li>
          <li>Campbell, G.S. (1990). Derivation of an angle density function for canopies with ellipsoidal leaf angle distributions. <i>Agri. For. Met.</i> 49, 173–176.</li>
        </ol>
      </Card>
    </div>
  );
}

function MethodCard({ tag, title, children }: { tag: string; title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-panel2/40 p-3.5">
      <div className="mb-2 flex items-center gap-2">
        <span className="num flex h-6 w-6 items-center justify-center rounded-md bg-brand/15 text-[11px] font-bold text-brand">{tag}</span>
        <h4 className="text-[13px] font-bold text-ink">{title}</h4>
      </div>
      <div className="space-y-2 text-[12px] leading-6 text-muted">{children}</div>
    </div>
  );
}

function Eq({ children }: { children: React.ReactNode }) {
  return (
    <div className="num overflow-x-auto rounded-lg border border-line/70 bg-[#0a100d] px-3 py-2 text-[11.5px] text-lime" dir="ltr">
      {children}
    </div>
  );
}

function GroupRows({ group }: { group: CatalogEntry["group"] }) {
  const items = PARAMETER_CATALOG.filter((e) => e.group === group);
  return (
    <>
      <tr className="bg-panel3/40">
        <Td colSpan={7} className="!border-b-0 pt-2.5 text-[11.5px] font-bold text-brand">{GROUP_LABELS_FA[group]}</Td>
      </tr>
      {items.map((e) => (
        <tr key={e.key} className="hover:bg-panel3/30">
          <Td mono className="font-semibold text-lime">{e.symbol}</Td>
          <Td className="!whitespace-normal font-medium">{e.nameFa}<span className="num block text-[10px] text-faint">{e.nameEn}</span></Td>
          <Td className="num text-faint">{e.unit}</Td>
          <Td mono className="num">{e.min} – {e.max}</Td>
          <Td mono className="num text-muted">{e.nominal}</Td>
          <Td>{e.freeDefault ? <Badge tone="pass">آزاد</Badge> : <Badge tone="neutral">ثابت</Badge>}</Td>
          <Td className="!whitespace-normal max-w-sm text-[10.5px] leading-5 text-faint">{e.source}</Td>
        </tr>
      ))}
    </>
  );
}
