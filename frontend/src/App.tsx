import { Dock } from "./features/dock/Dock";
import { MainView } from "./features/page/MainView";
import { Sidebar } from "./features/shell/Sidebar";
import { StartBanner } from "./features/shell/StartBanner";
import { TopBar } from "./features/shell/TopBar";

/** The whole page: the profiles on the left, everything else on the right (app.css lays out ``#app``). */
export function App() {
  return (
    <>
      <Sidebar />
      <div id="content">
        <TopBar />
        <StartBanner />
        <MainView />
        <Dock />
      </div>
    </>
  );
}
