import { BookOpen } from "lucide-react";

const sections = [
  { title: "Getting Started", items: ["Architecture Overview", "Installation Guide", "Configuration", "Quick Start"] },
  { title: "Data Sources", items: ["Valuation Rolls", "OpenStreetMap", "Crime Statistics", "Economic Data", "Census Data"] },
  { title: "API Reference", items: ["Properties", "Suburbs", "Market Data", "ML Predictions", "Investment"] },
  { title: "Machine Learning", items: ["Model Overview", "Feature Engineering", "Training Pipeline", "Explainability"] },
  { title: "Architecture", items: ["Domain Model", "Database Schema", "ETL Pipeline", "GIS Layer"] },
  { title: "Deployment", items: ["Docker Setup", "Environment Variables", "Scaling", "Monitoring"] },
];

export default function Documentation() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">Documentation</h1>
        <p className="text-surface-400 text-sm mt-1">Comprehensive guide to the Property Cortex platform</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {sections.map((section) => (
          <div key={section.title} className="glass-panel p-5">
            <h2 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
              <BookOpen className="w-3.5 h-3.5 text-brand-400" />
              {section.title}
            </h2>
            <ul className="space-y-2">
              {section.items.map((item) => (
                <li key={item}>
                  <button className="text-sm text-surface-400 hover:text-brand-300 transition-colors">{item}</button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
