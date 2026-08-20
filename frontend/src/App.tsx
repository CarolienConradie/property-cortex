import { Routes, Route } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import Layout from "./components/layout/Layout";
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
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          <Route path="/recommend" element={<Recommender />} />
          <Route path="/properties" element={<PropertySearch />} />
          <Route path="/properties/:id" element={<PropertyDetail />} />
          <Route path="/map" element={<InteractiveMap />} />
          <Route path="/docs" element={<Documentation />} />
          <Route path="/model-evaluation" element={<ModelEvaluation />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/ml" element={<MachineLearning />} />
            <Route path="/admin" element={<Admin />} />
            <Route path="/api-keys" element={<ApiKeys />} />
          </Route>
        </Route>
      </Routes>
    </>
  );
}
