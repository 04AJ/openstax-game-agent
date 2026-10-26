import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import InstructorShell, { ComingSoon } from "./instructor/InstructorShell";
import LibraryPage from "./instructor/LibraryPage";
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
          <Route path="generate" element={<ComingSoon title="Generate a game" step="Step 10" />} />
          <Route path="settings" element={<ComingSoon title="Settings presets" step="Step 10" />} />
          <Route path="pair" element={<ComingSoon title="Pair engine, pack, and settings" step="Step 10" />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>,
);
