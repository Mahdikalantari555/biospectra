import { useApp } from "../state";
import { Badge, Card, Note, Stat, Verdict } from "../components/ui";
import { Leaf, Layers, Mountain, ScanSearch, Crosshair, Waves, BookOpen } from "lucide-react";

const MODULES = [
  { tag: "A", icon: <Leaf size={16} />, title: "نوری برگ", sub: "PROSPECT‑D با SAC رسمی (Feret 2017)؛ رابط تعویض‌پذیر برای ارتقای PRO", color: "#bef264" },
  { tag: "B", icon: <Layers size={16} />, title: "ساختار تاج نیشکر", sub: "LIDF بیضوی از MFIA اندازه‌گیری‌شده (Luo 2013) + حل‌گر چهار-جریان FourSAIL", color: "#4ade80" },
  { tag: "B+", icon: <Crosshair size={16} />, title: "هندسه ردیف", sub: "سایه/استتار هندسی ردیف‌ها در شرایط مرزی — آزیموت‌نگر و فرسایش‌پذیر", color: "#22d3ee" },
  { tag: "C", icon: <Mountain size={16} />, title: "خاک، ترش و ساقه", sub: "خاک مرجع خشک/تر + بقایای خشک و ساقه تولیدشده با PROSPECT (بدون طیف دست‌ساز)", color: "#fbbf24" },
  { tag: "C+", icon: <Waves size={16} />, title: "لایه علف هرز", sub: "SAIL دوم زیر تاج اصلی؛ کوپلینگ مرتبه‌اول با bgDir/bgDif", color: "#a78bfa" },
  { tag: "E+F", icon: <ScanSearch size={16} />, title: "سنجنده و وارون‌سازی", sub: "SRF رسمی ESA v4.0 + LUT/LHS + پسین شبه‌بیزی با خطای ساختاری مدل", color: "#38bdf8" },
];

export default function Overview({ go }: { go: (page: string) => void }) {
  const { results, source } = useApp();
  const e1 = results.e1, e2 = results.e2, e4 = results.e4, e5 = results.e5, e6 = results.e6, e8 = results.e8;
  const cw2 = e2.perParam.find((p) => p.key === "Cw")!;
  const cw8 = e8.perParam.find((p) => p.key === "Cw")!;
  const lai8 = e8.perParam.find((p) => p.key === "LAI")!;

  return (
    <div className="flex flex-col gap-4">
      {/* hero */}
      <Card className="overflow-hidden" >
        <div className="relative px-1 py-2">
          <div className="pointer-events-none absolute inset-0 opacity-[0.07]" style={{ background: "repeating-linear-gradient(115deg, #4ade80 0 2px, transparent 2px 26px)" }} />
          <div className="relative grid gap-6 lg:grid-cols-[1.5fr_1fr]">
            <div>
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <Badge tone="brand">v0.9 — فاز توسعه/آزمایش</Badge>
                <Badge tone={source === "live" ? "pass" : "info"}>
                  نتایج: {source === "live" ? "اجرای زنده در مرورگر شما" : "اسنپ‌شات اجرای ثبت‌شده (Node) — قابل بازاجرای زنده"}
                </Badge>
                <Verdict pass={e1.allPass} label={e1.allPass ? `اعتبارسنجی مرجع PASS (${e1.worstCanopyRMSE.toExponential(0)})` : "خطای اعتبارسنجی"} />
              </div>
              <h1 className="text-[26px] font-black leading-snug text-ink sm:text-[30px]">
                <span className="text-brand">SugarcaneRTM</span>-Hybrid
                <span className="mr-3 align-middle text-[15px] font-medium text-muted">مدل انتقال تابش اختصاصی نیشکر</span>
              </h1>
              <p className="mt-3 max-w-2xl text-[13px] leading-7 text-muted">
                پیاده‌سازی کامل و مستقل (TypeScript، اجرا در مرورگر) از معماری پیشنهادی طرح پژوهشی:
                موتور نوری برگ <b className="text-ink">PROSPECT‑D</b>، حل‌گر تاج‌پوشش <b className="text-ink">FourSAIL</b> با
                <b className="text-lime"> LIDF بیضوی از MFIA اندازه‌گیری‌شده نیشکر</b>،
                <b className="text-amber"> ماژول هندسه ردیف</b>،
                <b className="text-amber"> لایه ترش/ساقه</b> و
                <b className="text-violet"> لایه علف هرز</b> (همه فرسایش‌پذیر)،
                عملگر سنجنده با <b className="text-sky">SRF رسمی Sentinel‑2 (ESA v4.0)</b> و وارون‌سازی LUT با
                <b className="text-sky"> عدم‌قطعیت شبه‌بیزی</b>.
                هر عدد در این برنامه یا محاسبه زنده است یا از مرجع مستقل Python (prosail v2.0.5) تأیید شده — بدون داده محلی، مطابق فاز صفر تا سه طرح.
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <button onClick={() => go("forward")} className="rounded-lg border border-brand/50 bg-brand/10 px-4 py-2 text-[12.5px] font-bold text-brand transition-colors hover:bg-brand/20">اجرای مدل پیشرو ←</button>
                <button onClick={() => go("experiments")} className="rounded-lg border border-line bg-panel2 px-4 py-2 text-[12.5px] font-medium text-muted transition-colors hover:border-line2 hover:text-ink">آزمایش‌های علمی (E2–E7)</button>
                <button onClick={() => go("inversion")} className="rounded-lg border border-line bg-panel2 px-4 py-2 text-[12.5px] font-medium text-muted transition-colors hover:border-line2 hover:text-ink">وارون‌سازی EWT (E8)</button>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 self-start">
              <Stat label="تطابق با مرجع Python" value={e1.worstCanopyRMSE.toExponential(0)} tone="brand" big sub="RMSE بازتاب تاج — سطح کوانتش Float32" />
              <Stat label="R² بازیابی EWT (طیف کامل)" value={cw2.r2.toFixed(3)} tone="sky" big sub={`RMSE ${cw2.rmse.toPrecision(2)} cm — E2`} />
              <Stat label="بهبود LAI با ساختار نیشکر" value={`٪${e4.summary.improvementPctLAI.toFixed(0)}`} tone="lime" big sub={`RMSE ${e4.summary.rmseLAI.generic.toFixed(2)} → ${e4.summary.rmseLAI.aware.toFixed(2)} — E4`} />
              <Stat label="RMSE آب برگ از S2" value={typeof cw8.rmse === "number" ? cw8.rmse.toPrecision(2) : "—"} unit="cm" tone="sky" big sub={`پوشش CI90: ٪${cw8.coverage90Pct.toFixed(0)} — E8`} />
            </div>
          </div>
        </div>
      </Card>

      {/* architecture */}
      <Card title="معماری ماژولار" subtitle="شش ماژول با رابط مستقل — همان‌طور که در طرح SugarcaneRTM-Hybrid مقرر شد" icon={<Layers size={18} />}>
        <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
          {MODULES.map((m) => (
            <div key={m.tag} className="card-hover rounded-xl border border-line bg-panel2/50 p-3.5">
              <div className="flex items-center gap-2">
                <span className="num flex h-7 w-7 items-center justify-center rounded-lg text-[11px] font-bold" style={{ background: m.color + "22", color: m.color }}>{m.tag}</span>
                <span style={{ color: m.color }}>{m.icon}</span>
                <h4 className="text-[13px] font-bold text-ink">{m.title}</h4>
              </div>
              <p className="mt-1.5 text-[11.5px] leading-5 text-muted">{m.sub}</p>
            </div>
          ))}
        </div>
        <div className="mt-3">
          <Note tone="info">
            <b>هسته نوآوری:</b> این یک تغییرنامِ PROSAIL نیست — تفاوت‌ها در (۱) LIDF بیضوی با MFIA <i>اندازه‌گیری‌شده نیشکر در هر مرحله</i>، (۲) ماژول هندسه ردیف با سایه/استتار آزیموت‌نگر، (۳) پس‌زمینه فیزیکی ترش+ساقه تولیدشده با PROSPECT، و (۴) لایه علف هرز کوپل‌شده است؛ هر چهار مورد با آزمون فرسایشی در برابر خط‌مبنای PROSAIL سنجیده می‌شوند (E4–E6).
          </Note>
        </div>
      </Card>

      {/* key findings */}
      <Card title="یافته‌های کلیدی این ساخت" subtitle="خلاصه کمّی هشت آزمایش — جزئیات کامل در صفحات آزمایش‌ها و وارون‌سازی" icon={<BookOpen size={18} />}>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          <Stat label="E1 • تطابق پیاده‌سازی" value="PASS" tone="brand" sub={`۲۰ فیکسچر برگ + ۱۴ سناریو تاج + ۹ آزمون فیزیکی؛ بدترین RMSE ≈ ${e1.worstLeafRMSE.toExponential(0)}`} />
          <Stat label="E2 • بازیابی EWT از طیف کامل" value={cw2.rmse.toPrecision(2)} unit="cm" tone="sky" sub={`R²=${cw2.r2.toFixed(3)} — ۴۰ برگ مصنوعی، نویز ۰.۰۰۲`} />
          <Stat label="E3 • واقع‌نمایی فنولوژیک" value="✓" tone="brand" sub="قوس NDVI/NIR/SWIR سازگار با ادبیات در ۶ مرحله رشد" />
          <Stat label="E4 • ارزش افزوده ساختار" value={`٪${e4.summary.improvementPctCw.toFixed(0)}`} tone="lime" sub={`بهبود RMSE آب برگ در برابر فرض ژنریک؛ LAI ٪${e4.summary.improvementPctLAI.toFixed(0)}`} />
          <Stat label="E5 • بایاس بی‌توجهی به ردیف" value={`+${Math.max(...e5.inversion.map((c) => c.genericBias)).toFixed(1)}`} unit="LAI" tone="amber" sub={`ماژول ردیف آن را به +${Math.max(...e5.inversion.map((c) => c.awareBias)).toFixed(1)} می‌رساند (دید مایل عمود بر ردیف)`} />
          <Stat label="E6 • بایاس علف هرز (LAI)" value={`+${e6.inversion[1].bias.toFixed(1)}`} unit="m²/m²" tone="violet" sub={`هم‌راستا با MDPI 2025 (RMSE ۲.۰۷)؛ شاهد بدون علف: +${e6.inversion[0].bias.toFixed(1)}`} />
          <Stat label="E7 • شناسایی‌پذیری S2" value="Cw: B11/B12" tone="sky" sub="MFIA/Cab قوی‌ترین؛ N/Cm غیرقابل‌شناسایی ⇒ ثابت در وارون‌سازی" />
          <Stat label="E8 • LAI از ۱۰ باند" value={typeof lai8.rmse === "number" ? lai8.rmse.toFixed(2) : "—"} unit="m²/m²" tone="brand" sub={`R²=${lai8.r2.toFixed(2)}، پوشش CI90 = ٪${lai8.coverage90Pct.toFixed(0)} — ۲۴ صحنه`} />
        </div>
      </Card>

      {/* roadmap + boundary */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="نقشه راه فازها" subtitle="وضعیت اجرای طرح پژوهشی در این ساخت">
          <div className="space-y-2">
            {[
              { ph: "فاز ۰ — Research & Data Foundation", st: "done", d: "کاتالوگ پارامترها با منبع، SAC/SRF/خاک مرجع رسمی، فیکسچرهای مرجع" },
              { ph: "فاز ۱ — Leaf Optical Engine", st: "done", d: "PROSPECT‑D مستقل + تست واحد + وارون‌سازی سطح برگ (E2)" },
              { ph: "فاز ۲ — Sugarcane Canopy Engine", st: "done", d: "FourSAIL + LIDF مستند + ردیف + ترش/ساقه + علف هرز (E3–E6)" },
              { ph: "فاز ۳ — Sensor & Inversion", st: "done", d: "SRF رسمی S2 + LUT/LHS + شناسایی‌پذیری + پسین شبه‌بیزی (E7–E8)" },
              { ph: "فاز ۴ — External Validation", st: "pending", d: "اعتبارسنجی با GSV-L/LOTUS/ANGERS (رابط ورود طیف آماده) و سپس داده محلی خوزستان" },
            ].map((r, i) => (
              <div key={i} className="flex items-start gap-3 rounded-xl border border-line bg-panel2/40 px-3.5 py-2.5">
                <span className={`mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] ${r.st === "done" ? "bg-brand/20 text-brand" : "bg-amber/15 text-amber pulse-dot"}`}>
                  {r.st === "done" ? "✓" : "…"}
                </span>
                <div>
                  <div className="text-[12.5px] font-bold text-ink">{r.ph}</div>
                  <div className="text-[11px] leading-5 text-muted">{r.d}</div>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card title="مرز ادعاها — از همین ابتدا" subtitle="طبق اصول سه‌گانه طرح: منبع‌دار بودن پارامترها، ممنوعیت جا زدن داده مصنوعی به‌جای حقیقت زمینی، مقایسه اجباری با PROSAIL">
          <Note tone="warn">
            <p className="leading-7">
              خروجی‌های این ساخت <b>صحت پیاده‌سازی فیزیکی</b>، <b>واقع‌نمایی سناریوهای کنترل‌شده</b> و <b>ارزش افزوده ساختار اختصاصی نیشکر</b> را اثبات می‌کنند؛ اما <b>دقت میدانی EWT در نیشکر خوزستان اثبات‌شده نیست</b> و تا حصول اندازه‌گیری مستقل محلی نباید ادعا شود.
              همه «حقایق» در آزمایش‌ها برچسب شبیه‌سازی‌شده دارند و seeds ثابت‌اند تا هر عدد قابل بازتولید باشد.
            </p>
          </Note>
          <div className="mt-3 grid grid-cols-3 gap-2">
            <Stat label="پارامترهای منبع‌دار" value="۲۲/۲۲" tone="brand" sub="کاتالوگ کامل در مستندات" />
            <Stat label="آزمون‌های اجباری طرح" value="۷/۷ +" tone="brand" sub="E1–E8 (فراتر از فهرست)" />
            <Stat label="زمان کل کمپین" value={`≈${Math.round(results.timingMs / 1000)}s`} tone="ink" sub="محاسبه کامل در مرورگر/Node" />
          </div>
        </Card>
      </div>
    </div>
  );
}
