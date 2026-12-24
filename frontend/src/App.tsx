import { Dock } from "./features/dock/Dock";
import { MainView } from "./features/page/MainView";
import { Header } from "./features/shell/Header";

/** The whole page: header, the profile or the settings, and the dock (app.css lays out ``#app``). */
export function App() {
  return (
    <>
      <Header />
      <MainView />
      <Dock />
    </>
  );
}
