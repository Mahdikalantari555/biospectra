import "./style.css";
import { mountShell, registerView } from "./app/shell";
import { fa } from "./i18n/fa";
import { renderDashboard } from "./features/dashboard";
import { renderWorkbench } from "./features/workbench";
import { renderSpectral } from "./features/spectral";
import { renderSynthetic } from "./features/synthetic";
import { renderUncertainty } from "./features/uncertainty";
import { renderExperiments } from "./features/experiments";
import { renderSatellite } from "./features/satellite";
import { renderTemporal } from "./features/temporal";
import { renderResults } from "./features/results";

registerView({ path: "/dashboard", title: fa.nav.dashboard, render: renderDashboard });
registerView({ path: "/workbench", title: fa.nav.workbench, render: renderWorkbench });
registerView({ path: "/spectral", title: fa.nav.spectral, render: renderSpectral });
registerView({ path: "/synthetic", title: fa.nav.synthetic, render: renderSynthetic });
registerView({ path: "/uncertainty", title: fa.nav.uncertainty, render: renderUncertainty });
registerView({ path: "/experiments", title: fa.nav.experiments, render: renderExperiments });
registerView({ path: "/satellite", title: fa.nav.satellite, render: renderSatellite });
registerView({ path: "/temporal", title: fa.nav.temporal, render: renderTemporal });
registerView({ path: "/results", title: fa.nav.results, render: renderResults });

void mountShell();
