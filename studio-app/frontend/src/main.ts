import "./style.css";
import { mountShell, registerView } from "./app/shell";
import { fa } from "./i18n/fa";
import { renderWorkbench } from "./features/workbench";
import { renderSynthetic } from "./features/synthetic";
import { renderUncertainty } from "./features/uncertainty";
import { renderExperiments } from "./features/experiments";
import { renderSatellite } from "./features/satellite";
import { renderResults } from "./features/results";

registerView({ path: "/workbench", title: fa.nav.workbench, render: renderWorkbench });
registerView({ path: "/synthetic", title: fa.nav.synthetic, render: renderSynthetic });
registerView({ path: "/uncertainty", title: fa.nav.uncertainty, render: renderUncertainty });
registerView({ path: "/experiments", title: fa.nav.experiments, render: renderExperiments });
registerView({ path: "/satellite", title: fa.nav.satellite, render: renderSatellite });
registerView({ path: "/results", title: fa.nav.results, render: renderResults });

void mountShell();
