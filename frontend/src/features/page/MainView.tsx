import { usePageState } from "../../hooks/usePageState";
import { ProfileSettings } from "../profile/ProfileSettings";
import { RegionEditor } from "../regions/RegionEditor";
import { SettingsView } from "../settings/SettingsView";
import { ProfileHead } from "../shell/ProfileHead";

/** The main area: one profile (its tabs) or the general settings. Both stay mounted; the other is hidden. */
export function MainView() {
  const view = usePageState("view");
  return (
    <main>
      <div id="view-profile" hidden={view !== "profile"}>
        <ProfileHead />
        <RegionEditor />
        <ProfileSettings />
      </div>
      <div id="view-settings" hidden={view !== "settings"}>
        <SettingsView />
      </div>
    </main>
  );
}
