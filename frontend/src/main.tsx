import type { ComponentType } from "react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Dock } from "./features/dock/Dock";
import { MainView } from "./features/page/MainView";
import { startPageController } from "./features/page/pageController";
import { Sidebar } from "./features/shell/Sidebar";
import { StartBanner } from "./features/shell/StartBanner";
import { TopBar } from "./features/shell/TopBar";

// The page (src/lumi/web/index.html) marks where each part goes: <div data-island="sidebar"></div>.
const ISLANDS: Record<string, ComponentType> = {
  sidebar: Sidebar,
  topbar: TopBar,
  banner: StartBanner,
  main: MainView,
  dock: Dock,
};

document.querySelectorAll<HTMLElement>("[data-island]").forEach((element) => {
  const Island = ISLANDS[element.dataset.island ?? ""];
  if (Island) {
    createRoot(element).render(
      <StrictMode>
        <Island />
      </StrictMode>,
    );
  }
});

startPageController();
