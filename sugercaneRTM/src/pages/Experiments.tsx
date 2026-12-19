import { useMemo, useState } from "react";
import { useApp } from "../state";
import { Badge, Card, Note, Stat, Td, Th, Verdict } from "../components/ui";
import { AzimuthChart, CatLineChart, HBarChart, Heatmap, ProfileChart, ScatterChart, SpectralChart } from "../components/charts";
import { BAND_COLORS, S2_BAND_META } from "../model/sentinel2";
import { FlaskConical, Sprout, Wheat, Rows3, Bug, Radar } from "lucide-react";

const PARAM_COLORS: Record<string, string> = {
  LAI: "#4ade80", MFIA: "#a78bfa", Cab: "#bef264", Cw: "#38bdf8",
  CBrown: "#f97316", soilBrightness: "#fbbf24", N: "#94a3b8", Cm: "#64748b",
};

export default function Experiments() {
  return (
    <div className="flex flex-col gap-4">
      <E2 />
      <E3 />
      <E4 />
      <E5 />
      <E6 />
      <E7 />
    </div>
  );
}

// ---------------------------------------------------------------------------
function E2() {
  const { results } = useApp();
  const e2 = results.e2;
  return (
    <Card
      title={<span>E2 • بازیابی پارامترهای برگ از طیف کامل</span>}
      subtitle="سؤال: آیا پارامترهای فیزیولوژیک برگ نیشکر از طیف بازتاب برگ (۴۰۰–۲۵۰۰nm) قابل بازیابی‌اند؟ — ۴۰ برگ مصنوعی (LHS)، نویز σ=0.002، LUT با ۲۵۰۰ عضو"
      icon={<Sprout size={18} />}
      actions={<Badge tone="info">طیف کامل = سناریوی آزمایشگاهی/ASD</Badge>}
    >
      <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead><tr><Th>پارامتر</Th><Th>RMSE</Th><Th>R²</Th><Th>بایاس</Th><Th>nRMSE٪</Th></tr></thead>
            <tbody>
              {e2.perParam.map((p) => (
                <tr key={p.key} className="hover:bg-panel3/30">
                  <Td className="font-medium"><span className="num mr-1 inline-block h-2 w-2 rounded-full" style={{ background: PARAM_COLORS[p.key] ?? "#fff" }} />{p.labelFa} <span className="num text-faint">({p.key})</span></Td>
                  <Td mono>{p.rmse.toPrecision(3)} <span className="text-[10px] text-faint">{p.unit}</span></Td>
                  <Td mono className={p.r2 > 0.85 ? "text-brand" : p.r2 > 0.5 ? "text-amber" : "text-rose"}>{p.r2.toFixed(3)}</Td>
                  <Td mono className="text-muted">{p.bias.toPrecision(2)}</Td>
                  <Td mono className="text-muted">{p.relRmsePct.toFixed(1)}٪</Td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-3">
            <Note tone="good">
              <b>نتیجه:</b> آب برگ (EWT) با <span className="num">R²={e2.perParam.find((p) => p.key === "Cw")?.r2.toFixed(3)}</span> و RMSE ≈ <span className="num">{e2.perParam.find((p) => p.key === "Cw")?.rmse.toPrecision(2)} cm</span> از طیف کامل کاملاً قابل بازیابی است — شرط لازم برای هدف اصلی پروژه. ماده خشک (Cm) و CBrown ضعیف‌ترند: همبستگی ذاتی با N و آب در PROSPECT (ill-posedness شناخته‌شده).
            </Note>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {["Cw", "Cab", "N", "CBrown"].map((k) => {
            const sc = e2.scatter.find((s) => s.key === k)!;
            const pp = e2.perParam.find((p) => p.key === k)!;
            return (
              <div key={k} className="rounded-xl border border-line bg-panel2/50 p-2">
                <ScatterChart
                  points={sc.points}
                  xLabel={`${k} حقیقت (شبیه‌سازی)`} yLabel={`${k} بازیابی`}
                  color={PARAM_COLORS[k]}
                  stats={{ r2: pp.r2, rmse: pp.rmse, n: sc.points.length }}
                  size={180}
                />
              </div>
            );
          })}
        </div>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
function E3() {
  const { results } = useApp();
  const e3 = results.e3;
  const colors = ["#94a3b8", "#bef264", "#4ade80", "#16a34a", "#fbbf24", "#f97316"];
  return (
    <Card
      title="E3 • شبیه‌سازی پیشرو در شش مرحله رشد"
      subtitle="سؤال: آیا بازتاب شبیه‌سازی‌شده تاج‌پوشش نیشکر در طول فصل واقع‌گرایانه است؟ — پارامترها از پیش‌تنظیمات مستند (Luo 2013، IntechOpen 2024)"
      icon={<Wheat size={18} />}
      actions={
        <span className="flex gap-1.5">
          <Verdict pass={e3.checks.ndviRisesToPeak} label="روند NDVI" />
          <Verdict pass={e3.checks.nirPeakAtRapidElongation} label="اوج NIR در رشد سریع" />
        </span>
      }
    >
      <SpectralChart
        height={280}
        yMax={0.75}
        series={e3.stages.map((s, i) => ({ name: s.nameFa, color: colors[i], data: s.spectrum5, step: 5, width: 1.8 }))}
        showBands
        bandPositions={Object.keys(BAND_COLORS).filter((b) => b !== "B9").map((b) => ({ lam: S2_BAND_META[b]?.lamEq ?? 0, label: b, color: BAND_COLORS[b] }))}
      />
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div>
          <CatLineChart
            cats={e3.stages.map((s) => s.nameFa.split(" ")[0])}
            series={[
              { name: "NDVI", color: "#4ade80", values: e3.stages.map((s) => s.indices.NDVI) },
              { name: "NDMI (رطوبت)", color: "#38bdf8", values: e3.stages.map((s) => s.indices.NDMI) },
              { name: "NDRE", color: "#bef264", values: e3.stages.map((s) => s.indices.NDRE) },
            ]}
          />
          <p className="mt-1 text-center text-[10.5px] text-faint">مراحل: جوانه‌زنی ← پنجه‌زنی ← اوایل/رشد سریع/اواخر طویل شدن ← رسیدگی ← پیری</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead><tr><Th>مرحله</Th><Th>LAI</Th><Th>MFIA°</Th><Th>B8</Th><Th>B11</Th><Th>NDVI</Th><Th>NDMI</Th><Th>خاک مرئی</Th></tr></thead>
            <tbody>
              {e3.stages.map((s) => (
                <tr key={s.id} className="hover:bg-panel3/30">
                  <Td className="font-medium">{s.nameFa}</Td>
                  <Td mono>{s.LAI.toFixed(1)}</Td>
                  <Td mono>{s.MFIA.toFixed(0)}</Td>
                  <Td mono>{s.bands.B8.toFixed(3)}</Td>
                  <Td mono>{s.bands.B11.toFixed(3)}</Td>
                  <Td mono className="text-brand">{s.indices.NDVI.toFixed(3)}</Td>
                  <Td mono className="text-sky">{s.indices.NDMI.toFixed(3)}</Td>
                  <Td mono className="text-faint">{(s.diag.visibleSoil * 100).toFixed(0)}٪</Td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-2"><Note tone="good"><b>واقع‌نمایی:</b> قوس کلاسیک فنولوژی بازتاب است: NDVI از ≈{e3.stages[0].indices.NDVI.toFixed(2)} (جوانه‌زنی با زمین تقریباً لخت) به ≈{e3.stages[3].indices.NDVI.toFixed(2)} در اوج پوشش می‌رسد و در پیری با افزایش CBrown افت می‌کند؛ اوج NIR (B8) دقیقاً در مرحله رشد سریع (LAI≈6.5) و افت NDMI در پیری (کاهش EWT) دیده می‌شود.</Note></div>
        </div>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
function E4() {
  const { results } = useApp();
  const e4 = results.e4;
  return (
    <Card
      title="E4 • ارزش افزوده ساختار اختصاصی نیشکر در برابر PROSAIL ژنریک"
      subtitle="سؤال: آیا نمایش ساختار نیشکر (MFIA اندازه‌گیری‌شده، هندسه ردیف، ترش/ساقه) نسبت به فرض‌های استاندارد PROSAIL (LIDF کروی، خاک لخت، بدون ردیف) خطای بازیابی را کم می‌کند؟ — هر دو بازو با LUT یکسان ۵-بُعدی و هندسه معلوم"
      icon={<FlaskConical size={18} />}
      glow
    >
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <Stat label="بهبود RMSE شاخص LAI" value={`٪${e4.summary.improvementPctLAI.toFixed(0)}`} tone="brand" big
          sub={<span className="num" dir="ltr">{e4.summary.rmseLAI.generic.toFixed(2)} → {e4.summary.rmseLAI.aware.toFixed(2)} m²/m²</span>} />
        <Stat label="بهبود RMSE آب برگ (EWT)" value={`٪${e4.summary.improvementPctCw.toFixed(0)}`} tone="sky" big
          sub={<span className="num" dir="ltr">{(e4.summary.rmseCw.generic * 1000).toFixed(2)} → {(e4.summary.rmseCw.aware * 1000).toFixed(2)} ×10⁻³ cm</span>} />
        <Stat label="بهبود برازش طیفی (fit RMSE)" value={`٪${e4.summary.fitImprovementPct.toFixed(0)}`} tone="violet" big
          sub={<span className="num" dir="ltr">{e4.summary.fitRMSE.generic.toFixed(4)} → {e4.summary.fitRMSE.aware.toFixed(4)}</span>} />
        <Stat label="بایاس LAI" value={<>ژنریک <span className="num text-rose">+{e4.summary.biasLAI.generic.toFixed(2)}</span></>} tone="ink" big
          sub={<>نیشکر: <span className="num text-brand">{e4.summary.biasLAI.aware.toFixed(2)}</span> — حذف برآورد بیش‌سیستماتیک</>} />
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>
              <Th rowSpan={2}>مرحله (حقیقت شبیه‌سازی‌شده)</Th>
              <Th colSpan={4} align="center">بازوی ژنریک — LIDF کروی، خاک لخت، بدون ردیف</Th>
              <Th colSpan={4} align="center">بازوی نیشکر — MFIA اندازه‌گیری‌شده + ردیف + ترش/ساقه</Th>
            </tr>
            <tr><Th>LAI</Th><Th>EWT(cm)</Th><Th>CI90 LAI</Th><Th>fit</Th><Th>LAI</Th><Th>EWT(cm)</Th><Th>CI90 LAI</Th><Th>fit</Th></tr>
          </thead>
          <tbody>
            {e4.stages.map((s) => (
              <tr key={s.id} className="hover:bg-panel3/30">
                <Td>
                  <div className="font-medium">{s.nameFa}</div>
                  <div className="num text-[10.5px] text-faint" dir="ltr">truth: LAI={s.truth.LAI}, EWT={s.truth.Cw}</div>
                </Td>
                <Td mono className={Math.abs(s.generic.LAI - s.truth.LAI) > 1 ? "text-rose" : ""}>{s.generic.LAI.toFixed(2)}</Td>
                <Td mono className={Math.abs(s.generic.Cw - s.truth.Cw) > 0.003 ? "text-rose" : ""}>{s.generic.Cw.toFixed(4)}</Td>
                <Td mono className="text-[10.5px] text-faint" dir="ltr">[{s.generic.LAIci[0].toFixed(1)}, {s.generic.LAIci[1].toFixed(1)}]</Td>
                <Td mono className="text-muted">{s.generic.fitRMSE.toFixed(4)}</Td>
                <Td mono className={Math.abs(s.aware.LAI - s.truth.LAI) > 1 ? "text-rose" : "text-brand"}>{s.aware.LAI.toFixed(2)}</Td>
                <Td mono className="text-sky">{s.aware.Cw.toFixed(4)}</Td>
                <Td mono className="text-[10.5px] text-faint" dir="ltr">[{s.aware.LAIci[0].toFixed(1)}, {s.aware.LAIci[1].toFixed(1)}]</Td>
                <Td mono className="text-muted">{s.aware.fitRMSE.toFixed(4)}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <Note tone="good">
          <b>یافته کلیدی:</b> در تاج‌های باز (پنجه‌زنی، رسیدگی) که پس‌زمینه — خاک، ترش و هندسه ردیف — سهم بزرگی از سیگنال دارد، بازوی ژنریک LAI را تا <span className="num">+۱.۹</span> واحد برآورد بیش می‌کند و EWT را تا <span className="num">−۴۴٪</span> کمتر نشان می‌دهد؛ بازوی ساختار-آگاه هر دو را اصلاح می‌کند. این همان مکانیسمی است که MDPI 2025 برای پس‌زمینه علف هرز در نیشکر گزارش کرد (RMSE معکوس‌سازی ۰.۶۹ در برابر ۲.۰۷ m²/m²).
        </Note>
        <Note tone="warn">
          <b>حد تفسیر:</b> در رشد سریع (LAI=6.5) فاصله بازوی ژنریک برای LAI کوچک می‌شود — چون اشباع NIR در تاج بسته، LAI را از هر مدلی تقریباً «حدس‌زدنی» می‌کند؛ اما خطای EWT ژنریک در همان مرحله <span className="num">−۴۴٪</span> می‌ماند و برازش طیفی‌اش ۳ برابر بدتر است. تفاوت ساختاری، دقیقاً در مراحل حساس آبیاری/برداشت دیده می‌شود.
        </Note>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
function E5() {
  const { results } = useApp();
  const e5 = results.e5;
  return (
    <Card
      title="E5 • آزمون فرسایشی هندسه ردیف"
      subtitle="سؤال: آیا نمایش ردیف‌های کشت ضروری است؟ — صحنه پنجه‌زنی (LAI=1.6)، جاروب آزیموت دید در vza=30°، و وارون‌سازی مینی در دو راستای موازی/عمود بر ردیف"
      icon={<Rows3 size={18} />}
    >
      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <div>
          <AzimuthChart
            azimuths={e5.sweep.azimuths}
            yLabel="B8 reflectance"
            series={[
              { name: "ماژول ردیف روشن", color: "#4ade80", values: e5.sweep.onB8 },
              { name: "ردیف خاموش (همگن)", color: "#94a3b8", values: e5.sweep.offB8, dashed: true },
            ]}
          />
          <div className="mt-2 grid grid-cols-3 gap-2">
            <Stat label="ناهمسانگردی آزیموتی B8 — ردیف روشن" value={`٪${e5.anisotropyPct.on.toFixed(1)}`} tone="brand" sub="max−min / mean در جاروب ۳۶۰°" />
            <Stat label="ردیف خاموش" value={`٪${e5.anisotropyPct.off.toFixed(1)}`} tone="ink" sub="فقط از هات‌اسپات/ψ" />
            <Stat label="خاک مرئی (عمود/موازی)" value={<span className="num" dir="ltr">{(Math.min(...e5.sweep.visSoil) * 100).toFixed(0)}٪/{(Math.max(...e5.sweep.visSoil) * 100).toFixed(0)}٪</span>} tone="sky" sub="ماژول هندسی ردیف" />
          </div>
        </div>
        <div>
          <HBarChart
            items={e5.inversion.flatMap((c) => [
              { label: `${c.view.split("(")[0]}— ژنریک`, value: c.genericBias, color: "#94a3b8", sub: `est ${c.genericLAI.toFixed(2)}` },
              { label: `${c.view.split("(")[0]}— نیشکر`, value: c.awareBias, color: "#4ade80", sub: `est ${c.awareLAI.toFixed(2)}` },
            ])}
            fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2)}
          />
          <p className="mt-1 text-center text-[10.5px] text-faint">بایاس LAI (m²/m²) در وارون‌سازی — حقیقت: LAI={e5.inversion[0].truthLAI}</p>
          <div className="mt-3">
            <Note tone="good">
              <b>نتیجه:</b> در دید مایل، خاکِ بین ردیف‌ها بسته به آزیموت دید نسبت به ردیف‌ها بین ≈{(Math.min(...e5.sweep.visSoil) * 100).toFixed(0)}٪ و ≈{(Math.max(...e5.sweep.visSoil) * 100).toFixed(0)}٪ از کف صحنه را تشکیل می‌دهد. بی‌توجهی به ردیف‌ها بایاس LAI را در دید عمود بر ردیف تا <span className="num">+{Math.max(...e5.inversion.map((c) => c.genericBias)).toFixed(1)}</span> می‌رساند؛ ماژول ردیف آن را به <span className="num">+{Math.max(...e5.inversion.map((c) => c.awareBias)).toFixed(1)}</span> کاهش می‌دهد (≈{((1 - Math.max(...e5.inversion.map((c) => Math.abs(c.awareBias))) / Math.max(...e5.inversion.map((c) => Math.abs(c.genericBias)))) * 100).toFixed(0)}٪ بهبود بدترین حالت).
            </Note>
          </div>
        </div>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
function E6() {
  const { results } = useApp();
  const e6 = results.e6;
  return (
    <Card
      title="E6 • آزمون فرسایشی لایه علف هرز"
      subtitle="سؤال: آیا لایه علف هرز تخمین را تغییر می‌دهد؟ — صحنه پنجه‌زنی با LAIweed از ۰ تا ۲ و وارون‌سازی با LUT علف-کور"
      icon={<Bug size={18} />}
      actions={<Badge tone="info">هم‌راستا با MDPI 2025 (RS 17:2014)</Badge>}
    >
      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <CatLineChart
            cats={e6.levels.map((l) => l.weedLAI.toFixed(1))}
            yFmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(0) + "٪"}
            series={[
              { name: "ΔB8 (NIR) ٪", color: "#4ade80", values: e6.levels.map((l) => l.dB8Pct) },
              { name: "ΔB11 (SWIR) ٪", color: "#fbbf24", values: e6.levels.map((l) => l.dB11Pct) },
            ]}
            height={200}
          />
          <p className="text-center text-[10.5px] text-faint">LAI لایه علف هرز (پهن‌برگ، MFIA≈32°)</p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <Stat label="ΔB8 در LAIweed=2" value={`+٪${e6.levels[4].dB8Pct.toFixed(1)}`} tone="brand" sub="گزارش میدانی MDPI 2025: +13.6٪ (برجک)" />
            <Stat label="ΔNDVI در LAIweed=2" value={`+${e6.levels[4].dNDVI.toFixed(3)}`} tone="lime" sub="تورم شاخص سبزی بدون رشد نیشکر" />
          </div>
        </div>
        <div>
          <div className="space-y-2">
            {e6.inversion.map((c, i) => (
              <div key={i} className="rounded-xl border border-line bg-panel2/50 p-3">
                <div className="flex items-center justify-between">
                  <span className="text-[12.5px] font-medium text-ink">{c.weedLAI === 0 ? "شاهد: بدون علف هرز" : `صحنه با علف هرز LAI=${c.weedLAI}`}</span>
                  <Badge tone={Math.abs(c.bias) > 1 ? "fail" : "pass"}>
                    بایاس LAI: <span className="num mr-1">{c.bias >= 0 ? "+" : ""}{c.bias.toFixed(2)}</span>
                  </Badge>
                </div>
                <div className="num mt-2 flex items-center gap-2 text-[11px]" dir="ltr">
                  <span className="text-faint">truth {c.truthLAI.toFixed(1)}</span>
                  <div className="relative h-2.5 flex-1 rounded bg-panel">
                    <div className="absolute inset-y-0 left-0 rounded bg-line2" style={{ width: `${(c.estLAI / 8) * 100}%` }} />
                    <div className="absolute inset-y-[-3px] w-[2px] bg-rose" style={{ left: `${(c.truthLAI / 8) * 100}%` }} />
                    <div className="absolute inset-y-[-3px] w-[2px] bg-brand" style={{ left: `${(c.estLAI / 8) * 100}%` }} />
                  </div>
                  <span className={Math.abs(c.bias) > 1 ? "text-rose" : "text-brand"}>est {c.estLAI.toFixed(2)}</span>
                </div>
                <div className="num mt-1 text-[10.5px] text-faint" dir="ltr">EWT: truth {c.truthCw.toFixed(4)} → est {c.estCw.toFixed(4)} cm</div>
              </div>
            ))}
          </div>
          <div className="mt-3">
            <Note tone="warn">
              <b>نتیجه:</b> علف هرزِ سبز زیر تاجِ باز، NIR را تا ≈۱۵٪ بالا می‌برد و وارون‌سازیِ علف-کور LAI نیشکر را <span className="num">+{e6.inversion[1].bias.toFixed(1)} m²/m²</span> برآورد بیش می‌کند (شاهد: +{e6.inversion[0].bias.toFixed(1)}). این بازتولید مستقلِ یافته MDPI 2025 است (RMSE ۲.۰۷ در برابر ۰.۶۹ m²/m²) و ضرورت نگه‌داشتن ماژول علف هرز را نشان می‌دهد.
            </Note>
          </div>
        </div>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
function E7() {
  const { results } = useApp();
  const e7 = results.e7;
  const [selProfile, setSelProfile] = useState<string[]>(["LAI", "Cw", "Cab", "MFIA", "CBrown", "soilBrightness"]);
  const profiles = useMemo(() => e7.profiles.filter((p) => selProfile.includes(p.key)), [e7, selProfile]);

  const ranked = useMemo(() => [...e7.profiles].sort((a, b) => b.contrast - a.contrast), [e7]);

  return (
    <Card
      title="E7 • شناسایی‌پذیری پارامترها با ۱۰ باند Sentinel-2"
      subtitle="سؤال: کدام پارامترها با ۱۰ باند قابل بازیابی‌اند؟ — حساسیت نرمال‌شده باند×پارامتر + پروفایل هزینه حاشیه‌ای از LUT ۳۰۰۰ عضوی"
      icon={<Radar size={18} />}
    >
      <div className="grid gap-4 xl:grid-cols-2">
        <div>
          <Heatmap
            rowLabels={e7.bands}
            rowColors={e7.bands.map((b) => BAND_COLORS[b])}
            colLabels={e7.sensParams.map((p) => p.key)}
            values={e7.sensMatrix}
            caption="حساسیت نسبی: |ΔR_b| به‌ازای تغییر یک‌چهارمِ دامنه پارامتر، نرمال‌شده به R باند • صحنه مرجع: LAI=2.5"
          />
          <div className="mt-3 grid grid-cols-2 gap-2">
            <Stat label="بیشترین حساسیت B11/B12" value="Cw (آب برگ)" tone="sky" sub="SWIR تنها کانال قوی EWT در S2" />
            <Stat label="بیشترین حساسیت B2–B5" value="Cab" tone="lime" sub="VIS/لبه سرخ ← کلروفیل" />
          </div>
        </div>
        <div>
          <ProfileChart
            profiles={profiles.map((p) => ({
              name: `${p.key} (کنتراست ${p.contrast.toPrecision(2)}×)`,
              color: PARAM_COLORS[p.key] ?? "#94a3b8",
              xs: p.centers,
              ys: p.costs.map((c) => (c < 0 ? -1 : c / Math.max(1e-9, p.minCost))),
              trueValue: p.trueValue,
            }))}
          />
          <div className="mt-2 flex flex-wrap justify-center gap-1">
            {e7.profiles.map((p) => (
              <button key={p.key} onClick={() => setSelProfile((s) => s.includes(p.key) ? s.filter((k) => k !== p.key) : [...s, p.key])}
                className={`num rounded-full border px-2.5 py-0.5 text-[10.5px] transition-colors ${selProfile.includes(p.key) ? "border-brand/60 bg-brand/10 text-brand" : "border-line bg-panel2 text-faint hover:text-muted"}`}>
                {p.key}
              </button>
            ))}
          </div>
          <div className="mt-3">
            <HBarChart
              items={ranked.map((p) => ({ label: `${p.key} — ${p.labelFa}`, value: Math.min(p.contrast, 70), color: PARAM_COLORS[p.key] ?? "#94a3b8", sub: `contrast ${p.contrast.toPrecision(3)}` }))}
              fmt={() => ""}
            />
            <p className="mt-1 text-center text-[10.5px] text-faint">کنتراست پروفایل = نسبت هزینه p90 به کمینه؛ هرچه بزرگ‌تر، پارامتر با S2 شناسایی‌پذیرتر</p>
          </div>
        </div>
      </div>
      <div className="mt-3">
        <Note tone="info">
          <b>جمع‌بندی شناسایی‌پذیری:</b> با ۱۰ باند S2، <span className="num">MFIA</span> و <span className="num">Cab</span> قوی‌ترین امضا را دارند (کنتراست ≈{Math.round(ranked[0].contrast)}× و ≈{Math.round(ranked[1].contrast)}×)، سپس <span className="num">CBrown/Cw/LAI</span>؛ <span className="num">soilBrightness</span> ضعیف‌ترین است و با LAI/CBrown هم‌پوشانی دارد. پارامترهای N و Cm در سطح تاج‌پوشش عملاً غیرقابل‌شناسایی‌اند — پس در وارون‌سازی ثابت نگه داشته می‌شوند (انتخاب آگاهانه، نه پیش‌فرض).
        </Note>
      </div>
    </Card>
  );
}
