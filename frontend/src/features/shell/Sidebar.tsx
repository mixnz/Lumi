import { Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { announce } from "../../lib/appEvents";
import { useProfileList } from "./useProfileList";
import { useWatch } from "./useWatch";

/** The profiles (one per game or app) and the entry to the general settings. */
export function Sidebar() {
  const { profiles, active } = useProfileList();
  const view = usePageState("view", "view-changed");
  const { watching } = useWatch();

  return (
    <aside id="sidebar">
      <h1>Lumi</h1>
      <div className="side-title">Game / App</div>
      <ul id="profile-list">
        {profiles.map((profile) => {
          const current = profile.id === active;
          return (
            <li key={profile.id}>
              <button
                type="button"
                title={profile.name}
                aria-current={current && view === "profile" ? "true" : undefined}
                className={current && watching ? "running" : undefined}
                onClick={() => announce("open-profile", { id: profile.id })}
              >
                {profile.name}
              </button>
            </li>
          );
        })}
      </ul>
      <Button className="side-add" onClick={() => announce("profile-add")}>
        + Thêm
      </Button>
      <div className="spacer" />
      <Button id="nav-settings" className="side-item" aria-current={view === "settings" ? "true" : undefined} onClick={() => announce("open-settings")}>
        ⚙ Thiết lập
      </Button>
    </aside>
  );
}
