import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import DashboardPage from "./instructor/DashboardPage";
import GeneratePage from "./instructor/GeneratePage";
import InstructorShell from "./instructor/InstructorShell";
import LibraryPage from "./instructor/LibraryPage";
import PairPage from "./instructor/PairPage";
import RunPage from "./instructor/RunPage";
import RunsPage from "./instructor/RunsPage";
import SettingsPage from "./instructor/SettingsPage";
import GamePicker from "./pages/GamePicker";
import NotFound from "./pages/NotFound";
import PlayPage from "./pages/PlayPage";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<GamePicker />} />
        <Route path="/play/:gameDataId" element={<PlayPage />} />
        <Route path="/instructor/preview/:gameDataId" element={<PlayPage preview />} />
        <Route path="/instructor" element={<InstructorShell />}>
          <Route index element={<LibraryPage />} />
          <Route path="generate" element={<GeneratePage />} />
          <Route path="runs" element={<RunsPage />} />
          <Route path="runs/:runId" element={<RunPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="pair" element={<PairPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>,
);
