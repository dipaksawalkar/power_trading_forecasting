import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";
import Layout from "./components/Layout";
import { ToastProvider } from "./components/Toast";
import Overview from "./pages/Overview";
import Forecasting from "./pages/Forecasting";
import MarketAnalytics from "./pages/MarketAnalytics";
import WeatherAnalytics from "./pages/WeatherAnalytics";
import ModelPerformance from "./pages/ModelPerformance";
import TradingStrategy from "./pages/TradingStrategy";
import MlflowExperiments from "./pages/MlflowExperiments";
import DataManagement from "./pages/DataManagement";
import SettingsPage from "./pages/Settings";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ToastProvider>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Overview />} />
            <Route path="/forecast" element={<Forecasting />} />
            <Route path="/market" element={<MarketAnalytics />} />
            <Route path="/weather" element={<WeatherAnalytics />} />
            <Route path="/model" element={<ModelPerformance />} />
            <Route path="/trading" element={<TradingStrategy />} />
            <Route path="/mlflow" element={<MlflowExperiments />} />
            <Route path="/data" element={<DataManagement />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  </React.StrictMode>
);
