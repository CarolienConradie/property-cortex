import { Link } from "react-router-dom";
import { BookOpen, ExternalLink, FlaskConical, Layers } from "lucide-react";

// `main`, not `master`: the repository has no master branch, so every link
// built from this constant answered 404 — including for the one person who
// can see the repository at all.
const REPO = "https://github.com/CarolienConradie/property-cortex/blob/main";

interface Entry {
  label: string;
  blurb: string;
  href: string;
  internal?: boolean;
}

const sections: { title: string; entries: Entry[] }[] = [
  {
    title: "Model & evaluation",
    entries: [
      {
        label: "Model evaluation",
        blurb: "The same model scored under four splits — live in this app",
        href: "/model-evaluation",
        internal: true,
      },
      {
        label: "Model card",
        blurb: "Intended use, honest metrics, failure modes, limitations",
        href: `${REPO}/docs/ml/model-card.md`,
      },
      {
        label: "Leakage and evaluation",
        blurb: "Notebook: how much of the model's accuracy is an illusion",
        href: `${REPO}/research/02_leakage_and_evaluation.ipynb`,
      },
      {
        label: "Model and residuals",
        blurb: "Notebook: where the model fails, with SHAP and residual maps",
        href: `${REPO}/research/03_model_and_residuals.ipynb`,
      },
    ],
  },
  {
    title: "Data",
    entries: [
      {
        label: "Dataset catalogue",
        blurb: "Every source: licence, refresh cadence, known defects",
        href: `${REPO}/docs/datasets/README.md`,
      },
      {
        label: "Oudtshoorn valuation roll",
        blurb: "17,843 real valuations — endpoint, fields, data problems",
        href: `${REPO}/docs/datasets/oudtshoorn-valuation-roll.md`,
      },
      {
        label: "Theewaterskloof valuation roll",
        blurb: "17,105 valuations — the two-layer join and sectional title",
        href: `${REPO}/docs/datasets/theewaterskloof-valuation-roll.md`,
      },
      {
        label: "Sources that do not work",
        blurb: "Cape Town and George, recorded so nobody re-investigates",
        href: `${REPO}/docs/datasets/unavailable-sources.md`,
      },
      {
        label: "Data provenance",
        blurb: "Notebook: is the target variable real, and what is wrong with it",
        href: `${REPO}/research/01_data_provenance.ipynb`,
      },
    ],
  },
  {
    title: "Architecture",
    entries: [
      {
        label: "Project goals and architecture",
        blurb: "ADR-001",
        href: `${REPO}/docs/adr/ADR-001-project-goals-and-architecture.md`,
      },
      {
        label: "Data sources and licensing",
        blurb: "ADR-002",
        href: `${REPO}/docs/adr/ADR-002-data-sources-and-licensing.md`,
      },
      {
        label: "Domain model",
        blurb: "Entities, relationships and the PostGIS layer",
        href: `${REPO}/docs/architecture/domain-model.md`,
      },
      {
        label: "README",
        blurb: "Setup, tech stack, and the project's central question",
        href: "https://github.com/CarolienConradie/property-cortex#readme",
      },
    ],
  },
  {
    title: "API",
    entries: [
      {
        label: "Interactive API reference",
        blurb: "OpenAPI/Swagger, served by the backend",
        href: "http://localhost:8000/docs",
      },
      {
        label: "ReDoc",
        blurb: "Same schema, reference layout",
        href: "http://localhost:8000/redoc",
      },
    ],
  },
];

export default function Documentation() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">Documentation</h1>
        <p className="text-surface-400 text-sm mt-1">
          Every link here goes to something that exists. Start with the{" "}
          <Link to="/model-evaluation" className="text-brand-400 underline">
            model evaluation
          </Link>{" "}
          — it is the point of the project.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {sections.map((section) => (
          <div key={section.title} className="glass-panel p-5">
            <h2 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
              {section.title === "Model & evaluation" ? (
                <FlaskConical className="w-3.5 h-3.5 text-brand-400" />
              ) : section.title === "Architecture" ? (
                <Layers className="w-3.5 h-3.5 text-brand-400" />
              ) : (
                <BookOpen className="w-3.5 h-3.5 text-brand-400" />
              )}
              {section.title}
            </h2>
            <ul className="space-y-3">
              {section.entries.map((entry) => (
                <li key={entry.label}>
                  {entry.internal ? (
                    <Link
                      to={entry.href}
                      className="group block text-sm text-brand-300 hover:text-brand-200 transition-colors"
                    >
                      {entry.label}
                    </Link>
                  ) : (
                    <a
                      href={entry.href}
                      target="_blank"
                      rel="noreferrer"
                      className="group inline-flex items-center gap-1 text-sm text-brand-300 hover:text-brand-200 transition-colors"
                    >
                      {entry.label}
                      <ExternalLink className="w-3 h-3 opacity-50 group-hover:opacity-100" />
                    </a>
                  )}
                  <p className="text-xs text-surface-500">{entry.blurb}</p>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <p className="text-xs text-surface-500">
        Repository links point to GitHub and require access to the private repo. API links
        assume the backend is running locally on port 8000.
      </p>
    </div>
  );
}
