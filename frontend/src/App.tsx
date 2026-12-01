import { Routes, Route } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import Layout from "./components/layout/Layout";
import { DEMO } from "@/demo/flag";
import ProtectedRoute from "./components/auth/ProtectedRoute";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import PropertySearch from "./pages/PropertySearch";
import Recommender from "./pages/Recommender";
import PropertyDetail from "./pages/PropertyDetail";
import InteractiveMap from "./pages/InteractiveMap";
import MachineLearning from "./pages/MachineLearning";
import ModelEvaluation from "./pages/ModelEvaluation";
import Admin from "./pages/Admin";
import Documentation from "./pages/Documentation";
import ApiKeys from "./pages/ApiKeys";

export default function App() {
  return (
    <>
      <Toaster
        position="top-right"
        toastOptions={{
          style: {
            background: "#1e293b",
            color: "#f1f5f9",
            border: "1px solid #334155",
          },
        }}
      />
      <Routes>
        {/* The demo registers no authentication routes at all. Hiding the link
            would not be enough: /register is reachable by typing it, and the
            real registration endpoint creates an account for anyone who asks.
            Not rendering the route means the demo build has no page that can
            submit one. The endpoint itself is closed separately, server-side,
            by app.core.config.registration_allowlist. */}
        {!DEMO && <Route path="/login" element={<Login />} />}
        {!DEMO && <Route path="/register" element={<Register />} />}
        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          {/* The recommender ranks national stock. Across three districts it
              would be a weak version of the best feature in the product, so the
              demo leaves it out rather than shipping a thin one. */}
          {!DEMO && <Route path="/recommend" element={<Recommender />} />}
          <Route path="/properties" element={<PropertySearch />} />
          <Route path="/properties/:id" element={<PropertyDetail />} />
          <Route path="/map" element={<InteractiveMap />} />
          {/* Eleven of its twelve links point into the repository, which is
              private, so a reviewer following any of them gets GitHub's 404.
              A page that is mostly dead ends is worse than no page; the one
              internal link it carries is already in the sidebar. */}
          {!DEMO && <Route path="/docs" element={<Documentation />} />}
          <Route path="/model-evaluation" element={<ModelEvaluation />} />
          {/* Training runs, pipeline triggers and API-key minting. All three
              need a live backend, and the last must never appear in a demo. */}
          {!DEMO && (
            <Route element={<ProtectedRoute />}>
              <Route path="/ml" element={<MachineLearning />} />
              <Route path="/admin" element={<Admin />} />
              <Route path="/api-keys" element={<ApiKeys />} />
            </Route>
          )}
        </Route>
      </Routes>
    </>
  );
}
