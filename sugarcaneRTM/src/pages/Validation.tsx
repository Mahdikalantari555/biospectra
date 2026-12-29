import { useApp } from "../state";
import { Badge, Card, Note, Stat, Td, Th, Verdict } from "../components/ui";
import { FlaskConical, ShieldCheck, Table2 } from "lucide-react";

export default function Validation() {
  const { results } = useApp();
  const e1 = results.e1;

  return (
    <div className="flex flex-col gap-4">
      <Card
        title="اعتبارسنجی پیاده‌سازی در برابر مرجع مستقل"
        subtitle="پیاده‌سازی TypeScript به‌صورت مستقل از کد Python نوشته شده و در زمان اجرا با خروجی‌های مرجع مقایسه می‌شود"
        icon={<ShieldCheck size={18} />}
        glow
        actions={<Verdict pass={e1.allPass} label={e1.allPass ? "همه آزمون‌ها PASS" : "خطا"} />}
      >
        <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
          <Stat label="بدترین RMSE برگ (R و T)" value={e1.worstLeafRMSE.toExponential(1)} tone="brand" big
            sub="۲۰ مورد آزمون، ۴۲۱ نقطه طیفی در هر مورد" />
          <Stat label="بدترین RMSE تاج‌پوشش" value={e1.worstCanopyRMSE.toExponential(1)} tone="brand" big
            sub="۱۴ سناریو × ۴ عامل بازتاب (SDR/DHR/HDR/BHR)" />
          <Stat label="بدترین اختلاف میانگین ۲۱ جریان نوری" value={e1.worstStreamMean.toExponential(1)} tone="brand" big
            sub="tss, too, tsstoo, rdd, tdd, rsd, tsd, rdo, tdo, rso, rsos, rsod, ..." />
          <Stat label="آزمون‌های فیزیکی" value={`${e1.physics.filter((p) => p.pass).length}/9`} tone="brand" big
            sub="بقای انرژی، تقارن، هات‌اسپات، حدود مجانبی" />
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <Note tone="good">
            <b>مرجع:</b> پکیج <span className="num" dir="ltr">prosail v2.0.5</span> (J. Gomez‑Dans, UCL — GPLv3)، پیاده‌سازی استاندارد PROSPECT‑D (Feret et al. 2017) + FourSAIL (Verhoef et al. 2007). فیکسچرها با <span className="num" dir="ltr">tools/generate_data.py</span> روی شبکه ۴۰۰–۲۵۰۰nm تولید و در باندل جاسازی شده‌اند.
          </Note>
          <Note tone="info">
            <b>چرا خطا ≈ ۳×۱۰⁻⁷ و نه صفر؟</b> ضرایب جذب ویژه (SAC) برای جاسازی فشرده در Float32 کوانتیده شده‌اند؛ این کفِ دقتِ قابل انتظار است. تطابق در سطح نویز کوانتش یعنی پورت TypeScript از نظر عددی با مرجع <b>معادل</b> است.
          </Note>
        </div>
      </Card>

      <Card title="آزمون‌های تغییرناپذایی فیزیکی (P1–P9)" subtitle="خصیصه‌هایی که هر مدل انتقال تابش معتبر باید داشته باشد — مستقل از هر داده میدانی" icon={<FlaskConical size={18} />}>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr><Th>کد</Th><Th>آزمون</Th><Th>شرح</Th><Th>مقدار</Th><Th>آستانه</Th><Th>نتیجه</Th></tr>
            </thead>
            <tbody>
              {e1.physics.map((p) => (
                <tr key={p.id} className="hover:bg-panel3/30">
                  <Td mono className="font-bold text-brand">{p.id}</Td>
                  <Td className="font-medium">{p.titleFa}</Td>
                  <Td className="max-w-md !whitespace-normal text-[11.5px] text-muted">{p.detailFa}</Td>
                  <Td mono>{p.value}</Td>
                  <Td mono className="text-faint">{p.threshold}</Td>
                  <Td><Verdict pass={p.pass} /></Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="فیکسچرهای سطح برگ (۲۰ مورد)" subtitle="RMSE بازتاب/عبور در ۴۲۱ طول‌موج (۴۰۰:۵:۲۵۰۰nm) — پوشش N، رنگدانه‌ها، آب، ماده خشک، آنتوسیانین و حالت‌های پیری/تنش" icon={<Table2 size={18} />}>
          <div className="max-h-[420px] overflow-y-auto pl-1">
            <table className="w-full">
              <thead className="sticky top-0 bg-panel">
                <tr><Th>مورد</Th><Th>RMSE(R)</Th><Th>RMSE(T)</Th><Th>max|ΔR|</Th><Th /></tr>
              </thead>
              <tbody>
                {e1.leaf.map((r, i) => (
                  <tr key={i} className="hover:bg-panel3/30">
                    <Td>{r.label}</Td>
                    <Td mono>{r.rmseR.toExponential(1)}</Td>
                    <Td mono>{r.rmseT.toExponential(1)}</Td>
                    <Td mono className="text-faint">{r.maxR.toExponential(1)}</Td>
                    <Td><Verdict pass={r.pass} label="" /></Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="فیکسچرهای تاج‌پوشش (۱۴ سناریو)" subtitle="چهار عامل بازتاب: SDR (دوجهتی)، DHR، HDR، BHR + میانگین طیفی هر ۲۱ جریان FourSAIL — شامل خاک لخت، هات‌اسپات، LIDF‌های مختلف و هندسه‌های مایل" icon={<Table2 size={18} />}>
          <div className="max-h-[420px] overflow-y-auto pl-1">
            <table className="w-full">
              <thead className="sticky top-0 bg-panel">
                <tr><Th>سناریو</Th><Th>SDR</Th><Th>DHR</Th><Th>BHR</Th><Th>HDR</Th><Th>μ(۲۱جریان)</Th><Th /></tr>
              </thead>
              <tbody>
                {e1.canopy.map((r, i) => (
                  <tr key={i} className="hover:bg-panel3/30">
                    <Td>{r.label}</Td>
                    <Td mono>{r.rmseRsot.toExponential(1)}</Td>
                    <Td mono>{r.rmseRsdt.toExponential(1)}</Td>
                    <Td mono>{r.rmseRddt.toExponential(1)}</Td>
                    <Td mono>{r.rmseRdot.toExponential(1)}</Td>
                    <Td mono className="text-faint">{r.maxStreamMeanDelta.toExponential(1)}</Td>
                    <Td><Verdict pass={r.pass} label="" /></Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <Card title="منابع داده جاسازی‌شده" subtitle="provenance کامل — هر بایت داده طیفی که مدل مصرف می‌کند">
        <div className="grid gap-2 md:grid-cols-3">
          <Note tone="info">
            <Badge tone="brand">SAC برگ</Badge>
            <p className="mt-1.5">ضرایب جذب ویژه PROSPECT‑D (kab, kcar, kant, kbrown, kw, km) + ضریب شکست — از <span className="num" dir="ltr">dataSpec_PDB.m</span> (۲۰۱۷) همراه پکیج prosail؛ مرجع علمی: Feret et al. 2017, RSE 202:13‑21.</p>
          </Note>
          <Note tone="info">
            <Badge tone="brand">SRF سنجنده</Badge>
            <p className="mt-1.5">پاسخ طیفی میانگین Sentinel‑2A — سند رسمی ESA <span className="num" dir="ltr">COPE‑GSEG‑EOPG‑TN‑15‑0007 v4.0 (2024)</span>، نمونه‌برداری ۱nm. طول‌موج‌های معادل محاسبه‌شده با مقادیر ESA مطابقت دارد (B4=۶۶۴.۶، B11=۱۶۱۳.۷nm).</p>
          </Note>
          <Note tone="info">
            <Badge tone="brand">خاک مرجع</Badge>
            <p className="mt-1.5">طیف‌های خشک/تر مرجع همراه توزیع 4SAIL؛ مدل اختلاط خطی با اسکالر روشنایی و رطوبت (رویه رایج PROSAIL، cf. Atzberger 2003). برای خاک‌های خوزستان باید با طیف محلی جایگزین شود.</p>
          </Note>
        </div>
      </Card>
    </div>
  );
}
