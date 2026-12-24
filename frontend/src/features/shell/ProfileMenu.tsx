import { Icon, Menu } from "../../components/ui";
import type { IconName } from "../../components/ui";
import { createProfile, deleteProfile, openProfile, renameProfile } from "../page/pageController";
import { useProfileList } from "./useProfileList";
import { useWatch } from "./useWatch";

const ACTIONS: { label: string; icon: IconName; run: () => unknown; danger?: boolean }[] = [
  { label: "Thêm profile", icon: "plus", run: () => createProfile(false) },
  { label: "Đổi tên", icon: "pen", run: renameProfile },
  { label: "Nhân bản", icon: "copy", run: () => createProfile(true) },
  { label: "Xóa profile", icon: "trash", run: deleteProfile, danger: true },
];

/** The profiles (one per game or app) and what can be done with the active one. */
export function ProfileMenu() {
  const { profiles, active } = useProfileList();
  const { watching } = useWatch();
  const name = profiles.find((profile) => profile.id === active)?.name ?? "Profile";

  return (
    <div className="profile-menu">
      <Menu label={<span className="ellipsis">{name}</span>}>
        {profiles.map((profile) => (
          <button key={profile.id} type="button" className="menu-item" aria-current={profile.id === active || undefined} onClick={() => openProfile({ id: profile.id })}>
            <span className={profile.id === active && watching ? "dot ok" : "dot"} />
            <span className="ellipsis">{profile.name}</span>
          </button>
        ))}
        <hr />
        {ACTIONS.map((action) => (
          <button key={action.label} type="button" className={action.danger ? "menu-item danger" : "menu-item"} onClick={() => void action.run()}>
            <Icon name={action.icon} />
            {action.label}
          </button>
        ))}
      </Menu>
    </div>
  );
}
