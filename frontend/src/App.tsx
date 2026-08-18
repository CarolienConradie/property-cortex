import { Routes, Route } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import Layout from "./components/layout/Layout";
import ProtectedRoute from "./components/auth/ProtectedRoute";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import SuburbExplorer from "./pages/SuburbExplorer";
import PropertySearch from "./pages/PropertySearch";
import PropertyDetail from "./pages/PropertyDetail";
import InteractiveMap from "./pages/InteractiveMap";
import MarketTrends from "./pages/MarketTrends";
import InvestmentCalculator from "./pages/InvestmentCalculator";
import Predictions from "./pages/Predictions";
import CompareSuburbs from "./pages/CompareSuburbs";
import ForSaleListings from "./pages/ForSaleListings";
import Portfolio from "./pages/Portfolio";
import MachineLearning from "./pages/MachineLearning";
import ModelEvaluation from "./pages/ModelEvaluation";
import Admin from "./pages/Admin";
import Documentation from "./pages/Documentation";
import Assistant from "./pages/Assistant";
import ApiKeys from "./pages/ApiKeys";
import DataQuality from "./pages/DataQuality";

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
          <Route path="/suburbs/:code?" element={<SuburbExplorer />} />
          <Route path="/properties" element={<PropertySearch />} />
          <Route path="/properties/:id" element={<PropertyDetail />} />
          <Route path="/map" element={<InteractiveMap />} />
          <Route path="/market" element={<MarketTrends />} />
          <Route path="/invest" element={<InvestmentCalculator />} />
          <Route path="/compare" element={<CompareSuburbs />} />
          <Route path="/listings" element={<ForSaleListings />} />
          <Route path="/docs" element={<Documentation />} />
          <Route path="/model-evaluation" element={<ModelEvaluation />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/predictions" element={<Predictions />} />
            <Route path="/portfolio" element={<Portfolio />} />
            <Route path="/ml" element={<MachineLearning />} />
            <Route path="/admin" element={<Admin />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/data-quality" element={<DataQuality />} />
            <Route path="/api-keys" element={<ApiKeys />} />
          </Route>
        </Route>
      </Routes>
    </>
  );
}
