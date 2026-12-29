import { useRef, useState } from "react";
import { useApp } from "../state";
import { Badge, Card, Chip, Note, Progress, Slider, Stat, Td, Th, Verdict } from "../components/ui";
import { HistogramChart, ScatterChart } from "../components/charts";
import {
  FREE_AWARE, MODEL_SIGMA, effSigma, makeNominalSim, gaussianNoisyObs,
} from "../experiments";
import { buildLUTAsync, invertLUT, LUT } from "../model/inversion";
import { RETRIEVAL_BANDS } from "../model/sentinel2";
import { ScanSearch, Crosshair, Play } from "lucide-react";

const PARAM_COLORS: Record<string, string> = {
  LAI: "#4ade80", MFIA: "#a78bfa", Cab: "#bef264", Cw: "#38bdf8",
  CBrown: "#f97316", soilBrightness: "#fbbf24",
};

let sharedLut: Promise<LUT> | null = null;
function getSharedLut(onProg?: (f: number) => void): Promise<LUT> {
  if (!sharedLut) {
    sharedLut = buildLUTAsync(
      FREE_AWARE,
      RETRIEVAL_BANDS as unknown as string[],
      3000, 202,
      makeNominalSim(),
      onProg ? (d, t) => onProg(d / t) : undefined,
      32,
    );
  }
  return sharedLut;
}

export default function Inversion() {
  const { results } = useApp();
  const e8 = results.e8;
  const [selParam, setSelParam] = useState("Cw");
  const post = e8.posterior.find((p) => p.key === selParam) ?? e8.posterior[3];

  return (
    <div className="flex flex-col gap-4">
      <Card
        title="E8 • وارون‌سازی Sentinel-2 با عدم‌قطعیت — تمرکز بر EWT"
        subtitle="۲۴ صحنه حقیقت شبیه‌سازی‌شده (LHS در بازه‌های مستند) → ۱۰ باند S2 با نویز σ=2٪·R+0.003 → وارون‌سازی با LUT ۳۰۰۰ عضوی ساختار-آگاه و پسین شبه‌بیزی"
        icon={<ScanSearch size={18} />}
        glow
        actions={<Badge tone="info">میانگین ESS پسین: <span className="num mr-1">{e8.ess}</span></Badge>}
      >
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr><Th>پارامتر</Th><Th>RMSE</Th><Th>R²</Th><Th>بایاس</Th><Th>پوشش CI90</Th><Th>میانگین عرض CI</Th><Th>قضاوت</Th></tr>
            </thead>
            <tbody>
              {e8.perParam.map((p) => (
                <tr key={p.key} className="hover:bg-panel3/30">
                  <Td className="font-medium"><span className="num mr-1 inline-block h-2 w-2 rounded-full" style={{ background: PARAM_COLORS[p.key] }} />{p.labelFa} <span className="num text-faint">({p.key})</span></Td>
                  <Td mono>{typeof p.rmse === "number" ? p.rmse.toPrecision(3) : p.rmse} <span className="text-[10px] text-faint">{p.unit}</span></Td>
                  <Td mono className={p.r2 > 0.6 ? "text-brand" : p.r2 > 0.3 ? "text-amber" : "text-rose"}>{p.r2.toFixed(2)}</Td>
                  <Td mono className="text-muted">{typeof p.bias === "number" ? p.bias.toPrecision(2) : p.bias}</Td>
                  <Td mono className={p.coverage90Pct >= 80 ? "text-brand" : "text-amber"}>{p.coverage90Pct.toFixed(0)}٪</Td>
                  <Td mono className="text-faint">{typeof p.meanCIWidth === "number" ? p.meanCIWidth.toPrecision(2) : p.meanCIWidth}</Td>
                  <Td><Verdict pass={p.r2 > 0.3} label={p.r2 > 0.6 ? "قابل بازیابی" : p.r2 > 0.3 ? "نسبی" : "ضعیف"} /></Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          <Note tone="good">
            <b>EWT (هدف اصلی پروژه):</b> از ۱۰ باند Sentinel-2 با RMSE ≈ <span className="num">{e8.perParam.find((p) => p.key === "Cw")!.rmse.toPrecision(2)} cm</span> و بایاس <span className="num">+{e8.perParam.find((p) => p.key === "Cw")!.bias.toPrecision(2)} cm</span> بازیابی می‌شود (≈٪۱۵ میانگینِ دامنه حقیقت). بایاس مثبتِ کوچک با ادبیات SWIR-RTM سازگار است (رقابت Cw با CBrown و رطوبت خاک در SWIR). LAI تا اشباع NIR خوب بازیابی می‌شود (R²≈{e8.perParam.find((p) => p.key === "LAI")!.r2.toFixed(2)}).
          </Note>
          <Note tone="warn">
            <b>مرز ادعا:</b> این اعداد از «حقیقت شبیه‌سازی‌شده» به دست آمده‌اند و صرفاً <b>قابلیت ذاتی</b> روش (دقت، دقت‌سنجی و کالیبره بودن CI) را نشان می‌دهند — نه دقت میدانی در خوزستان. CBrown و soilBrightness با R²≈۰ عملاً از ۱۰ باند قابل تفکیک نیستند؛ باید با پیش‌دانسته (مثلاً تاریخچه مزرعه) مقید شوند.
          </Note>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="پراکندگی حقیقت در برابر بازیابی" subtitle="میانگین وزنی پسین (top-۳۰۰۰ LUT، وزن exp(−χ²/2) با σ_eff)">
          <div className="grid grid-cols-2 gap-3">
            {["Cw", "LAI", "Cab", "MFIA"].map((k) => {
              const sc = e8.scatter.find((s) => s.key === k)!;
              const pp = e8.perParam.find((p) => p.key === k)!;
              return (
                <div key={k} className="rounded-xl border border-line bg-panel2/50 p-2">
                  <ScatterChart points={sc.points} xLabel={`${k} حقیقت`} yLabel={`${k} بازیابی`} color={PARAM_COLORS[k]} stats={{ r2: pp.r2, rmse: typeof pp.rmse === "number" ? pp.rmse : undefined, bias: typeof pp.bias === "number" ? pp.bias : undefined, n: sc.points.length }} size={190} />
                </div>
              );
            })}
          </div>
        </Card>

        <Card title="پسین یک سناریوی نمونه" subtitle="توزیع وزنی اعضای LUT برای سناریوی شاهد — میانه، CI۹۰٪ و خط حقیقت">
          <div className="mb-3 flex flex-wrap gap-1.5">
            {e8.posterior.map((p) => (
              <Chip key={p.key} active={p.key === post.key} color={PARAM_COLORS[p.key]} onClick={() => setSelParam(p.key)}>
                <span className="num">{p.key}</span> — {p.labelFa}
              </Chip>
            ))}
          </div>
          <HistogramChart
            centers={post.centers} counts={post.counts}
            truth={post.truth} median={post.median} p05={post.p05} p95={post.p95}
            color={PARAM_COLORS[post.key] ?? "#4ade80"}
            unit={post.unit} height={210}
          />
          <div className="mt-2 grid grid-cols-4 gap-2">
            <Stat label="حقیقت" value={post.truth.toPrecision(3)} tone="rose" />
            <Stat label="میانه پسین" value={post.median.toPrecision(3)} tone="ink" />
            <Stat label="p05" value={post.p05.toPrecision(3)} tone="sky" />
            <Stat label="p95" value={post.p95.toPrecision(3)} tone="sky" />
          </div>
        </Card>
      </div>

      <InteractiveInverter />
    </div>
  );
}

// ---------------------------------------------------------------------------
function InteractiveInverter() {
  const [truth, setTruth] = useState<Record<string, number>>({ LAI: 4.5, MFIA: 39, Cab: 45, Cw: 0.012, CBrown: 0.1, soilBrightness: 1.0 });
  const [noise, setNoise] = useState(1);
  const [state, setState] = useState<{
    busy: boolean; prog: number;
    out?: { est: Record<string, number>; ci: Record<string, [number, number]>; cost: number; ess: number; obsBands: Record<string, number>; fitBands: Record<string, number> };
    err?: string;
  }>({ busy: false, prog: 0 });
  const seedRef = useRef(4242);

  const run = async () => {
    setState({ busy: true, prog: 0 });
    try {
      const lut = await getSharedLut((f) => setState((s) => ({ ...s, prog: f })));
      const sim = makeNominalSim();
      const bandsTruth = sim(truth);
      const clean = Float64Array.from(RETRIEVAL_BANDS.map((b) => bandsTruth[b]));
      const sigmaObs = Float64Array.from(RETRIEVAL_BANDS.map((_, i) => (0.02 * clean[i] + 0.003) * noise));
      const obs = gaussianNoisyObs(clean, sigmaObs, seedRef.current++);
      const inv = invertLUT(lut, obs, effSigma(sigmaObs), { topK: 25 });
      const est: Record<string, number> = {};
      const ci: Record<string, [number, number]> = {};
      for (const p of lut.params) {
        est[p.key] = inv.stats[p.key].mean;
        ci[p.key] = [inv.stats[p.key].p05, inv.stats[p.key].p95];
      }
      const fit: Record<string, number> = {};
      const bestX: Record<string, number> = {};
      lut.params.forEach((p, j) => (bestX[p.key] = lut.X[inv.bestIndex][j]));
      const fitB = sim(bestX);
      RETRIEVAL_BANDS.forEach((b) => (fit[b] = fitB[b]));
      const obsB: Record<string, number> = {};
      RETRIEVAL_BANDS.forEach((b, i) => (obsB[b] = obs[i]));
      setState({ busy: false, prog: 1, out: { est, ci, cost: inv.bestCost, ess: inv.ess, obsBands: obsB, fitBands: fit } });
    } catch (e) {
      setState({ busy: false, prog: 0, err: String(e) });
    }
  };

  const inCI = (k: string) => state.out ? truth[k] >= state.out.ci[k][0] && truth[k] <= state.out.ci[k][1] : false;

  return (
    <Card
      title="وارون‌سازی تعاملی تک‌صحنه"
      subtitle="«حقیقت» را با لغزنده‌ها بسازید → مدل مشاهده ۱۰ باند + نویز → وارون‌سازی با LUT مشترک ۳۰۰۰ عضوی (ساخت در نخستین اجرا ≈ ۴ ثانیه)"
      icon={<Crosshair size={18} />}
      actions={
        <button onClick={run} disabled={state.busy}
          className="flex items-center gap-1.5 rounded-lg border border-brand/50 bg-brand/10 px-3.5 py-1.5 text-[12px] font-bold text-brand transition-colors hover:bg-brand/20 disabled:opacity-50">
          <Play size={14} /> {state.busy ? "در حال اجرا…" : "اجرای وارون‌سازی"}
        </button>
      }
    >
      <div className="grid gap-4 lg:grid-cols-[330px_minmax(0,1fr)]">
        <div className="flex flex-col gap-1">
          <Slider label="LAI حقیقت" unit="m²/m²" value={truth.LAI} min={0.3} max={7.5} step={0.1} digits={1} onChange={(v) => setTruth((t) => ({ ...t, LAI: v }))} />
          <Slider label="MFIA حقیقت" unit="°" value={truth.MFIA} min={24} max={78} step={1} digits={0} color="violet" onChange={(v) => setTruth((t) => ({ ...t, MFIA: v }))} />
          <Slider label="Cab حقیقت" unit="µg/cm²" value={truth.Cab} min={12} max={68} step={1} digits={0} onChange={(v) => setTruth((t) => ({ ...t, Cab: v }))} />
          <Slider label="EWT (Cw) حقیقت" unit="cm" value={truth.Cw} min={0.005} max={0.028} step={0.0005} digits={4} color="sky" onChange={(v) => setTruth((t) => ({ ...t, Cw: v }))} />
          <Slider label="CBrown حقیقت" value={truth.CBrown} min={0} max={0.6} step={0.01} digits={2} onChange={(v) => setTruth((t) => ({ ...t, CBrown: v }))} />
          <Slider label="روشنایی خاک حقیقت" value={truth.soilBrightness} min={0.6} max={1.5} step={0.05} digits={2} color="amber" onChange={(v) => setTruth((t) => ({ ...t, soilBrightness: v }))} />
          <Slider label="ضریب نویز" unit="×σ" value={noise} min={0.25} max={3} step={0.25} digits={2} onChange={setNoise} hint="σ پایه: 2٪·R + 0.003" />
          {state.busy && <div className="mt-2"><Progress frac={state.prog} label="ساخت/بارگذاری LUT…" /></div>}
          {state.err && <div className="mt-2"><Note tone="warn">{state.err}</Note></div>}
        </div>
        <div>
          {!state.out && !state.busy && (
            <div className="flex h-full min-h-[220px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line2 text-faint">
              <ScanSearch size={26} />
              <p className="text-[12px]">پس از ساخت «حقیقت»، وارون‌سازی را اجرا کنید</p>
              <p className="num text-[10.5px]" dir="ltr">σ_model = {MODEL_SIGMA} (model discrepancy)</p>
            </div>
          )}
          {state.out && (
            <div className="fade-up">
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead><tr><Th>پارامتر</Th><Th>حقیقت</Th><Th>بازیابی (میانگین پسین)</Th><Th>CI۹۰٪</Th><Th>پوشش</Th></tr></thead>
                  <tbody>
                    {Object.keys(truth).map((k) => (
                      <tr key={k} className="hover:bg-panel3/30">
                        <Td className="font-medium">{k}</Td>
                        <Td mono className="text-rose">{(truth as Record<string, number>)[k].toPrecision(3)}</Td>
                        <Td mono className="text-brand">{state.out!.est[k].toPrecision(3)}</Td>
                        <Td mono className="text-[11px] text-muted" dir="ltr">[{state.out!.ci[k][0].toPrecision(2)}, {state.out!.ci[k][1].toPrecision(2)}]</Td>
                        <Td><Verdict pass={inCI(k)} label={inCI(k) ? "داخل CI" : "خارج CI"} /></Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Stat label="هزینه برازش (χ²/n)" value={state.out.cost.toFixed(2)} tone={state.out.cost < 4 ? "brand" : "amber"} sub="≈۱ یعنی در حد نویز" />
                <Stat label="ESS پسین" value={state.out.ess.toFixed(0)} tone="violet" sub="اندازه مؤثر نمونه وزنی" />
              </div>
              <div className="mt-2 rounded-xl border border-line bg-panel2/40 p-3">
                <div className="mb-2 text-[11.5px] font-bold text-muted">برازش باند به باند — مشاهده (نویزی) در برابر بهترین عضو LUT</div>
                <div className="grid grid-cols-5 gap-1.5 sm:grid-cols-10">
                  {RETRIEVAL_BANDS.map((b) => {
                    const o = state.out!.obsBands[b], f = state.out!.fitBands[b];
                    const scale = Math.max(o, f, 0.05);
                    return (
                      <div key={b} className="flex flex-col items-center gap-0.5">
                        <div className="flex h-12 items-end gap-[2px]">
                          <div className="w-2 rounded-t bg-sky/70" style={{ height: `${(o / scale) * 100}%` }} title={`obs ${o.toFixed(4)}`} />
                          <div className="w-2 rounded-t bg-brand/80" style={{ height: `${(f / scale) * 100}%` }} title={`fit ${f.toFixed(4)}`} />
                        </div>
                        <span className="num text-[8.5px] text-faint">{b}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </Card>
  );
}
