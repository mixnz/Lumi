import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { startPageController } from "./features/page/pageController";

createRoot(document.getElementById("app")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

startPageController();
