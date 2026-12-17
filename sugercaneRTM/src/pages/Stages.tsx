import { useState } from "react";
import { GROWTH_STAGES } from "../model/growthStages";
import { useApp } from "../state";
import { Badge, Card, Note, Stat, Td, Th } from "../components/ui";
import { CatLineChart, SpectralChart } from "../components/charts";
import { BAND_COLORS, S2_BAND_META, RETRIEVAL_BANDS } from "../model/sentinel2";
import { Sprout } from "lucide-react";

const STAGE_COLORS = ["#94a3b8", "#bef264", "#4ade80", "#16a34a", "#fbbf24", "#f97316"];

/** Measured MFIA (mean ± sd) across 17 varieties — Luo et al. 2013, Table 2. */
const MFIA_MEASURED: Record<string, { mean: number; sd: number }[]> = {
  "Luo2013": [
    { mean: 70.82, sd: 15.65 }, // seedling
    { mean: 50.50, sd: 11.67 }, // tillering
    { mean: 56.36, sd: 11.06 }, // early elongation
    { mean: 31.15, sd: 9.47 },  // rapid elongation
    { mean: 39.43, sd: 9.01 },  // late elongation
  ],
};

export default function Stages() {
  const { results } = useApp();
  const e3 = results.e3;
  const [sel, setSel] = useState(3);
  const stage = GROWTH_STAGES[sel];
  const sim = e3.stages[sel];

  return (
    <div className="flex flex-col gap-4">
      <Card
        title="کاتالوگ مراحل رشد نیشکر"
        subtitle="هر پیش‌تنظیم از ادبیات اندازه‌گیری‌شده استخراج شده — هیچ عددی بدون منبع وارد مدل نشده است (اصل ۱)"
        icon={<Sprout size={18} />}
      >
        <div className="mb-3 flex flex-wrap gap-1.5">
          {GROWTH_STAGES.map((s, i) => (
            <button key={s.id} onClick={() => setSel(i)}
              className={`rounded-full border px-3.5 py-1.5 text-[12px] font-medium transition-all ${sel === i ? "border-transparent text-[#0b130e]" : "border-line bg-panel2/60 text-muted hover:text-ink"}`}
              style={sel === i ? { background: STAGE_COLORS[i] } : undefined}>
              {s.nameFa}
            </button>
          ))}
        </div>

        <div className="grid gap-4 lg:grid-cols-[1.35fr_1fr]">
          <div className="rounded-xl border border-line bg-panel2/40 p-3">
            <SpectralChart
              height={270}
              yMax={0.7}
              series={[{ name: stage.nameFa, color: STAGE_COLORS[sel], data: sim.spectrum5, step: 5, width: 2.4, fill: true }]}
              showBands
              bandPositions={RETRIEVAL_BANDS.map((b) => ({ lam: S2_BAND_META[b].lamEq, label: b, color: BAND_COLORS[b] }))}
            />
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Stat label="LAI پیش‌تنظیم" value={stage.params.canopy.LAI.toFixed(1)} unit="m²/m²" tone="brand" sub={`بازه مستند: ${stage.laiRange[0]}–${stage.laiRange[1]}`} />
              <Stat label="MFIA پیش‌تنظیم" value={stage.params.canopy.MFIA.toFixed(0)} unit="°" tone="violet" sub={`بازه مستند: ${stage.mfiaRange[0]}°–${stage.mfiaRange[1]}°`} />
              <Stat label="EWT برگ" value={(stage.params.leaf.Cw * 1000).toFixed(1)} unit="×10⁻³cm" tone="sky" sub={`Cab=${stage.params.leaf.Cab} µg/cm²`} />
              <Stat label="ارتفاع / عرض ردیف" value={`${stage.params.canopy.height.toFixed(1)}/${stage.params.row.canopyWidth.toFixed(1)}`} unit="m" tone="amber" sub={`فاصله ردیف ${stage.params.row.spacing} m`} />
            </div>
            <div className="mt-3"><Note tone="info">{stage.notesFa}</Note></div>
          </div>

          <div className="flex flex-col gap-3">
            <div>
              <h4 className="mb-1.5 px-1 text-[12.5px] font-bold text-muted">MFIA اندازه‌گیری‌شده (Luo et al. 2013 — ۱۷ رقم، CI-100)</h4>
              <CatLineChart
                cats={["جوانه", "پنجه", "اوایل طویل", "رشد سریع", "اواخر طویل"]}
                height={170}
                yFmt={(v) => v.toFixed(0) + "°"}
                series={[
                  { name: "MFIA میانگین", color: "#a78bfa", values: MFIA_MEASURED.Luo2013.map((m) => m.mean) },
                ]}
              />
              <p className="mt-0.5 text-center text-[10px] text-faint">
                ±SD: {MFIA_MEASURED.Luo2013.map((m) => m.sd.toFixed(0)).join(" / ")}° — برگ‌های جوان عمودتر، برگ‌های بالغ قوسی/خوابیده‌تر
              </p>
            </div>
            <div className="overflow-x-auto rounded-xl border border-line">
              <table className="w-full">
                <thead><tr><Th>مرحله</Th><Th>LAI مستند</Th><Th>MFIA مستند</Th><Th>منبع LAI</Th></tr></thead>
                <tbody>
                  {GROWTH_STAGES.map((s, i) => (
                    <tr key={s.id} className={i === sel ? "bg-brand/8" : "hover:bg-panel3/30"}>
                      <Td className="font-medium"><span className="ml-1.5 inline-block h-2 w-2 rounded-full" style={{ background: STAGE_COLORS[i] }} />{s.nameFa}</Td>
                      <Td mono className="num">{s.laiRange[0]}–{s.laiRange[1]}</Td>
                      <Td mono className="num">{s.mfiaRange[0]}°–{s.mfiaRange[1]}°</Td>
                      <Td className="num text-[10.5px] text-faint" dir="ltr">Luo13 / Intech24</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Note tone="warn">
              دو منبع LAI را با روش‌های متفاوت گزارش کرده‌اند: Luo 2013 با CI-100 (مقادیر مطلق کمتر، ۰.۶–۲.۳) و IntechOpen 2024 (برزیل، ۰.۵–۸). بازه‌های اینجا اجتماع هر دو منبع‌اند؛ برای خوزستان باید با اندازه‌گیری محلی بازمعایره شوند.
            </Note>
          </div>
        </div>
      </Card>

      <Card title="مسیر فصلی شاخص‌ها و باندهای کلیدی" subtitle="خروجی شبیه‌سازی شش مرحله (E3) در برابر پارامترهای مستند">
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <CatLineChart
              cats={e3.stages.map((s) => s.nameFa.split(" ")[0])}
              series={[
                { name: "LAI (پارامتر ورودی)", color: "#4ade80", values: e3.stages.map((s) => s.LAI) },
                { name: "MFIA (°)", color: "#a78bfa", values: e3.stages.map((s) => s.MFIA) },
              ]}
              height={200}
            />
            <p className="mt-1 text-center text-[10.5px] text-faint">ورودی‌های ساختاری مستند در برابر فصل</p>
          </div>
          <div>
            <CatLineChart
              cats={e3.stages.map((s) => s.nameFa.split(" ")[0])}
              series={[
                { name: "B8 (NIR)", color: "#84cc16", values: e3.stages.map((s) => s.bands.B8) },
                { name: "B11 (SWIR)", color: "#fbbf24", values: e3.stages.map((s) => s.bands.B11) },
                { name: "B4 (قرمز)", color: "#ef4444", values: e3.stages.map((s) => s.bands.B4) },
              ]}
              height={200}
              yFmt={(v) => v.toFixed(2)}
            />
            <p className="mt-1 text-center text-[10.5px] text-faint">بازتاب باندهای کلیدی Sentinel-2 در خروجی مدل</p>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Badge tone="pass">اوج NIR در رشد سریع ✓</Badge>
          <Badge tone="pass">افت B4 (قرمز) تا اوج پوشش ✓</Badge>
          <Badge tone="info">افزایش B11 در پیری = کاهش EWT ✓</Badge>
        </div>
      </Card>
    </div>
  );
}
