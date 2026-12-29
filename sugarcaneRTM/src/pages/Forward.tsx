import { useMemo, useState } from "react";
import { simulateSugarcane, toGenericBaseline, SugarcaneRTMParams } from "../model/sugarcaneRTM";
import { computeIndices, RETRIEVAL_BANDS, toS2Bands, BAND_COLORS, S2_BAND_META } from "../model/sentinel2";
import { spec5 } from "../utils/spec";
import { SpectralChart, VBarChart } from "../components/charts";
import { Badge, Card, Chip, Group, Note, Slider, Stat, Toggle } from "../components/ui";
import { GROWTH_STAGES } from "../model/growthStages";
import { Download, Leaf, Layers, Mountain, Ruler, Sun, Trash2, Shrub } from "lucide-react";

export default function Forward() {
  const [params, setParams] = useState<SugarcaneRTMParams>(() => structuredClone(GROWTH_STAGES[3].params));
  const [activeStage, setActiveStage] = useState<string>("rapid-elong");
  const [showLeaf, setShowLeaf] = useState(false);
  const [showBg, setShowBg] = useState(true);
  const [compareGeneric, setCompareGeneric] = useState(true);

  const set = (fn: (p: SugarcaneRTMParams) => void) =>
    setParams((prev) => {
      const next = structuredClone(prev);
      fn(next);
      return next;
    });

  const sim = useMemo(() => simulateSugarcane(params), [params]);
  const generic = useMemo(
    () => (compareGeneric ? simulateSugarcane(toGenericBaseline(params)) : null),
    [params, compareGeneric],
  );
  const bands = useMemo(() => toS2Bands(sim.sdr), [sim]);
  const idx = useMemo(() => computeIndices(bands), [bands]);
  const gBands = useMemo(() => (generic ? toS2Bands(generic.sdr) : null), [generic]);

  const bandPositions = RETRIEVAL_BANDS.map((b) => ({
    lam: S2_BAND_META[b].lamEq, label: b, color: BAND_COLORS[b],
  }));

  const exportCsv = () => {
    let csv = "wavelength_nm,leaf_R,leaf_T,soil_R,background_dir_R,sugarcane_SDR" + (generic ? ",generic_PROSAIL_SDR" : "") + "\n";
    for (let i = 0; i < 2101; i += 5) {
      csv += `${400 + i},${sim.leafR[i].toFixed(6)},${sim.leafT[i].toFixed(6)},${sim.soilOnly[i].toFixed(6)},${sim.bgDir[i].toFixed(6)},${sim.sdr[i].toFixed(6)}`;
      if (generic) csv += `,${generic.sdr[i].toFixed(6)}`;
      csv += "\n";
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "sugarcaneRTM_spectrum.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const series = [
    { name: "بازتاب تاج‌پوشش نیشکر (SDR)", color: "#4ade80", data: spec5(sim.sdr), step: 5, width: 2.4 },
    ...(generic ? [{ name: "خط‌مبنا: PROSAIL ژنریک", color: "#94a3b8", data: spec5(generic.sdr), step: 5, dashed: true, width: 1.6 }] : []),
    ...(showBg ? [
      { name: "پس‌زمینه مؤثر (خاک/ترش/ساقه/علف)", color: "#fbbf24", data: spec5(sim.bgDir), step: 5, width: 1.2 },
      { name: "خاک مرجع", color: "#a16207", data: spec5(sim.soilOnly), step: 5, dashed: true, width: 1 },
    ] : []),
    ...(showLeaf ? [
      { name: "بازتاب برگ", color: "#bef264", data: spec5(sim.leafR), step: 5, width: 1.2 },
      { name: "عبور برگ", color: "#a78bfa", data: spec5(sim.leafT), step: 5, dashed: true, width: 1.2 },
    ] : []),
  ];

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_355px]">
      {/* ---------------- main column ---------------- */}
      <div className="flex min-w-0 flex-col gap-4">
        <Card
          title="شبیه‌سازی پیشرو — صحنه نیشکر"
          subtitle="PROSPECT-D + FourSAIL با هندسه ردیف، لایه ترش/ساقه و علف هرز • محاسبه زنده در مرورگر (شبیه‌سازی کامل ≈ ۱ تا ۳ میلی‌ثانیه)"
          actions={
            <button onClick={exportCsv} className="flex items-center gap-1.5 rounded-lg border border-line bg-panel2 px-3 py-1.5 text-[11.5px] text-muted transition-colors hover:border-brand/50 hover:text-brand">
              <Download size={13} /> CSV طیف
            </button>
          }
        >
          <div className="mb-3 flex flex-wrap gap-1.5">
            {GROWTH_STAGES.map((s) => (
              <Chip key={s.id} active={activeStage === s.id}
                onClick={() => { setParams(structuredClone(s.params)); setActiveStage(s.id); }}>
                {s.nameFa}
              </Chip>
            ))}
            <Chip active={activeStage === "custom"} onClick={() => setActiveStage("custom")}>دلخواه</Chip>
          </div>
          <SpectralChart series={series} showBands bandPositions={bandPositions} yMax={1.02} height={330} />
          <div className="mt-3 flex flex-wrap gap-x-3 gap-y-1.5">
            <Toggle checked={showLeaf} onChange={(v) => { setShowLeaf(v); if (v) setActiveStage("custom"); }} label="نمایش طیف برگ (R/T)" />
            <Toggle checked={showBg} onChange={setShowBg} label="نمایش پس‌زمینه و خاک" />
            <Toggle checked={compareGeneric} onChange={setCompareGeneric} label="مقایسه با PROSAIL ژنریک (بدون ردیف/ترش/علف، LIDF کروی)" />
          </div>
        </Card>

        <div className="grid gap-4 md:grid-cols-2">
          <Card title="بازتاب باندهای Sentinel-2" subtitle="عملگر سنجنده: SRF رسمی ESA نسخه ۴.۰ (۲۰۲۴) — کانوالوشن ۱ نانومتری">
            <VBarChart
              items={RETRIEVAL_BANDS.map((b) => ({
                label: b, value: bands[b], color: BAND_COLORS[b],
                title: `${b} @ ${S2_BAND_META[b].lamEq} nm — sugarcane: ${bands[b].toFixed(4)}${gBands ? ` / generic: ${gBands[b].toFixed(4)}` : ""}`,
              }))}
              yMax={0.7}
            />
            {gBands && (
              <div className="num mt-2 flex flex-wrap justify-center gap-x-3 gap-y-0.5 text-[10px] text-faint" dir="ltr">
                {RETRIEVAL_BANDS.map((b) => {
                  const d = ((bands[b] - gBands[b]) / Math.max(1e-6, gBands[b])) * 100;
                  return <span key={b} className={Math.abs(d) > 5 ? "text-amber" : undefined}>{b}: {d >= 0 ? "+" : ""}{d.toFixed(1)}%</span>;
                })}
              </div>
            )}
            {gBands && <p className="mt-1 text-center text-[10.5px] text-faint">درصد اختلاف ساختار نیشکر نسبت به خط‌مبنای ژنریک در هر باند</p>}
          </Card>

          <Card title="شاخص‌های طیفی" subtitle="از باندهای شبیه‌سازی‌شده Sentinel-2">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <Stat label="NDVI" value={idx.NDVI.toFixed(3)} tone="brand" sub="(B8−B4)/(B8+B4)" />
              <Stat label="NDRE" value={idx.NDRE.toFixed(3)} tone="lime" sub="لبه سرخ (B8A,B5)" />
              <Stat label="NDMI" value={idx.NDMI.toFixed(3)} tone="sky" sub="رطوبت (B8A,B11)" />
              <Stat label="MSI" value={idx.MSI.toFixed(3)} tone="amber" sub="تنش آبی B11/B8A" />
              <Stat label="CI-RE" value={idx.CIRE.toFixed(2)} tone="violet" sub="کلروفیل B7/B4−1" />
              <Stat label="SAVI" value={idx.SAVI.toFixed(3)} tone="brand" sub="L=0.5" />
            </div>
          </Card>
        </div>

        <Card title="قطرهای فیزیکی صحنه" subtitle="خروجی‌های میانی حل‌گر چهار-جریان و ماژول ردیف">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
            <Stat label="τ مسیر خورشید (tss)" value={sim.sail.tss.toFixed(3)} tone="amber" />
            <Stat label="τ مسیر دید (too)" value={sim.sail.too.toFixed(3)} tone="amber" />
            <Stat label="τ جفت (tsstoo)" value={sim.sail.tsstoo.toFixed(3)} tone="amber" sub="اثر هات‌اسپات" />
            <Stat label="خاک مرئی" value={((sim.row?.visibleSoil ?? 1) * 100).toFixed(0) + "٪"} tone="sky" sub={sim.row ? "ماژول ردیف" : "بدون ردیف"} />
            <Stat label="سهم آفتاب‌گیر خاک" value={((sim.row?.sunlitShare ?? 1) * 100).toFixed(0) + "٪"} tone="sky" sub={sim.row ? `باند سایه ${sim.row.shadowBandSun.toFixed(2)}m` : "—"} />
            <Stat label="سهم تک‌پراکندگی" value={(mean(sim.sail.rsos) / Math.max(1e-9, mean(sim.sail.rso)) * 100).toFixed(0) + "٪"} tone="violet" sub="rsos/rso (میانگین طیفی)" />
            <Stat label="زمان محاسبه" value={sim.timingMs.toFixed(2)} unit="ms" tone="ink" sub="کل زنجیره A→D" />
          </div>
        </Card>
      </div>

      {/* ---------------- controls column ---------------- */}
      <div className="flex flex-col gap-3" onPointerDown={() => activeStage !== "custom" && setActiveStage("custom")}>
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[13px] font-bold text-ink">پارامترهای صحنه</h2>
          <Badge tone="brand">زنده</Badge>
        </div>

        <Group title={<span className="flex items-center gap-1.5"><Leaf size={14} /> A • نوری برگ (PROSPECT-D)</span>}>
          <Slider label="N — ساختار مزوفیل" value={params.leaf.N} min={1} max={2.5} step={0.05} digits={2} onChange={(v) => set((p) => { p.leaf.N = v; })} hint="منبع: Jacquemoud 1995 (۱–۲.۵)" />
          <Slider label="Cab — کلروفیل" unit="µg/cm²" value={params.leaf.Cab} min={0} max={80} step={1} digits={0} onChange={(v) => set((p) => { p.leaf.Cab = v; })} hint="بازه مستند: ۱۵–۴۵ (ISPRS)؛ تا ۷۵ برای سناریو" />
          <Slider label="Car — کاروتنوئید" unit="µg/cm²" value={params.leaf.Car} min={0} max={20} step={0.5} digits={1} onChange={(v) => set((p) => { p.leaf.Car = v; })} />
          <Slider label="Cw — آب برگ (EWT)" unit="cm" value={params.leaf.Cw} min={0.002} max={0.04} step={0.0005} digits={4} color="sky" onChange={(v) => set((p) => { p.leaf.Cw = v; })} hint="MDPI 2025 برای نیشکر: ۰.۰۱–۰.۰۳" />
          <Slider label="Cm — ماده خشک" unit="g/cm²" value={params.leaf.Cm} min={0.002} max={0.016} step={0.0005} digits={4} onChange={(v) => set((p) => { p.leaf.Cm = v; })} />
          <Slider label="CBrown — رنگدانه پیری" value={params.leaf.CBrown} min={0} max={1} step={0.01} digits={2} onChange={(v) => set((p) => { p.leaf.CBrown = v; })} />
          <Slider label="آنتوسیانین" unit="µg/cm²" value={params.leaf.ant ?? 0} min={0} max={60} step={1} digits={0} color="violet" onChange={(v) => set((p) => { p.leaf.ant = v; })} />
        </Group>

        <Group title={<span className="flex items-center gap-1.5"><Layers size={14} /> B • ساختار تاج‌پوشش</span>}>
          <Slider label="LAI" unit="m²/m²" value={params.canopy.LAI} min={0} max={8} step={0.1} digits={1} onChange={(v) => set((p) => { p.canopy.LAI = v; p.row.height = p.canopy.height; })} hint="IntechOpen 2024: نیشکر ۰.۵–۸" />
          <Slider label="MFIA — زاویه برگ" unit="°" value={params.canopy.MFIA} min={15} max={85} step={1} digits={0} onChange={(v) => set((p) => { p.canopy.MFIA = v; })} hint="Luo 2013: ۳۱° رشد سریع تا ۷۱° جوانه‌زنی" />
          <Slider label="ارتفاع تاج" unit="m" value={params.canopy.height} min={0.2} max={3.5} step={0.05} digits={2} onChange={(v) => set((p) => { p.canopy.height = v; p.row.height = v; })} />
          <Slider label="هات‌اسپات (عرض برگ/ارتفاع)" value={params.canopy.hotspot} min={0.005} max={0.1} step={0.001} digits={3} onChange={(v) => set((p) => { p.canopy.hotspot = v; })} />
        </Group>

        <Group title={<span className="flex items-center gap-1.5"><Ruler size={14} /> B+ • هندسه ردیف نیشکر</span>} color="text-lime" defaultOpen={false}>
          <Toggle checked={params.row.enabled} onChange={(v) => set((p) => { p.row.enabled = v; })} label="ماژول ردیف فعال" hint="خاموش = فرض تاج‌پوشش همگن (مانند PROSAIL استاندارد)" />
          <Slider label="فاصله ردیف‌ها" unit="m" value={params.row.spacing} min={0.9} max={1.8} step={0.05} digits={2} onChange={(v) => set((p) => { p.row.spacing = v; })} hint="۱.۱ (فوجیان) تا ۱.۸ (فلوریدا)؛ خوزستان ۱.۴–۱.۸" />
          <Slider label="عرض تاج ردیف" unit="m" value={params.row.canopyWidth} min={0.1} max={1.6} step={0.05} digits={2} onChange={(v) => set((p) => { p.row.canopyWidth = v; })} />
          <Slider label="آزیموت ردیف‌ها" unit="°" value={params.row.azimuth} min={0} max={180} step={5} digits={0} onChange={(v) => set((p) => { p.row.azimuth = v; })} />
          {sim.row && (
            <Note tone="info">
              <span className="num" dir="ltr">gap={sim.row.gap.toFixed(2)}m · shadow={sim.row.shadowBandSun.toFixed(2)}m · occlusion(view)={sim.row.occlusionBandView.toFixed(2)}m</span>
            </Note>
          )}
        </Group>

        <Group title={<span className="flex items-center gap-1.5"><Trash2 size={14} /> C • کف: ترش + ساقه</span>} color="text-amber" defaultOpen={false}>
          <Toggle checked={params.understory.enabled} onChange={(v) => set((p) => { p.understory.enabled = v; })} label="لایه زیرپوشش فعال" hint="ترش (برگ خشک) + ساقه — هر دو با PROSPECT-D تولید می‌شوند" />
          <Slider label="پوشش ترش" value={params.understory.trashCover} min={0} max={0.9} step={0.05} digits={2} onChange={(v) => set((p) => { p.understory.trashCover = v; })} />
          <Slider label="سهم ساقه (غیر ترش)" value={params.understory.stalkShare} min={0} max={0.8} step={0.05} digits={2} onChange={(v) => set((p) => { p.understory.stalkShare = v; })} />
        </Group>

        <Group title={<span className="flex items-center gap-1.5"><Shrub size={14} /> C+ • لایه علف هرز</span>} color="text-violet" defaultOpen={false}>
          <Toggle checked={params.weed.enabled} onChange={(v) => set((p) => { p.weed.enabled = v; })} label="لایه علف هرز فعال" hint="SAIL دوم زیر تاج اصلی (کوپلینگ مرتبه اول)" />
          <Slider label="LAI علف هرز" unit="m²/m²" value={params.weed.LAI} min={0} max={2.5} step={0.1} digits={1} onChange={(v) => set((p) => { p.weed.LAI = v; })} />
          <Slider label="ارتفاع علف" unit="m" value={params.weed.height} min={0.1} max={1} step={0.05} digits={2} onChange={(v) => set((p) => { p.weed.height = v; })} />
          <Slider label="Cab علف" unit="µg/cm²" value={params.weed.Cab} min={5} max={60} step={1} digits={0} onChange={(v) => set((p) => { p.weed.Cab = v; })} />
        </Group>

        <Group title={<span className="flex items-center gap-1.5"><Mountain size={14} /> C • خاک</span>} color="text-amber" defaultOpen={false}>
          <Slider label="روشنایی خاک" value={params.soil.brightness} min={0.4} max={1.8} step={0.05} digits={2} onChange={(v) => set((p) => { p.soil.brightness = v; })} hint="اسکالر Price-style (Atzberger 2003)" />
          <Slider label="رطوبت سطح خاک" value={params.soil.moisture} min={0} max={1} step={0.05} digits={2} color="sky" onChange={(v) => set((p) => { p.soil.moisture = v; })} hint="اختلاط خطی طیف مرجع خشک/تر 4SAIL" />
        </Group>

        <Group title={<span className="flex items-center gap-1.5"><Sun size={14} /> هندسه تابش و دید</span>} color="text-sky" defaultOpen={false}>
          <Slider label="زنیت خورشید" unit="°" value={params.geo.sunZenith} min={5} max={80} step={1} digits={0} onChange={(v) => set((p) => { p.geo.sunZenith = v; })} />
          <Slider label="آزیموت خورشید" unit="°" value={params.geo.sunAzimuth} min={0} max={360} step={5} digits={0} onChange={(v) => set((p) => { p.geo.sunAzimuth = v; })} />
          <Slider label="زنیت سنجنده" unit="°" value={params.geo.viewZenith} min={0} max={60} step={1} digits={0} onChange={(v) => set((p) => { p.geo.viewZenith = v; })} hint="Sentinel-2: تا ۲۰.۶° در حالت دوگانه" />
          <Slider label="آزیموت سنجنده" unit="°" value={params.geo.viewAzimuth} min={0} max={360} step={5} digits={0} onChange={(v) => set((p) => { p.geo.viewAzimuth = v; })} />
          <Slider label="کسر نور منتشر (skyl)" value={params.geo.skyl} min={0} max={1} step={0.05} digits={2} onChange={(v) => set((p) => { p.geo.skyl = v; })} />
        </Group>

        <Note tone="warn">
          خروجی این صفحه <b>شبیه‌سازی فیزیکی</b> است، نه اندازه‌گیری میدانی. تا زمان اعتبارسنجی با داده محلی خوزستان، اعداد را به‌عنوان «حقیقت زمینی» نقل نکنید (اصل ۲ طرح پژوهشی).
        </Note>
      </div>
    </div>
  );
}

function mean(a: Float64Array): number {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += a[i];
  return s / a.length;
}
