import { Button, Menu } from "../../components/ui";
import { openProfile, showSettingsView } from "../page/pageController";
import type { StatusView } from "./status";
import type { StartStep, StepAction } from "./steps";

function go(action: StepAction): void {
  if (action === "open-regions") openProfile({ regions: true });
  else showSettingsView(action === "open-voice" ? "voice" : action === "open-extra" ? "extra" : "translate");
}

/** The status sentence; opening it shows what is missing and the full text of an error. */
export function StatusButton({ status, steps }: { status: StatusView; steps: StartStep[] | null }) {
  const missing = steps?.some((step) => !step.done);
  return (
    <Menu
      variant="ghost"
      chevron={false}
      align="right"
      label={
        <>
          <span className={status.tone ? `dot ${status.tone}` : "dot"} />
          {status.text}
        </>
      }
    >
      {status.detail && <p className="status-detail">{status.detail}</p>}
      {missing ? (
        steps!.map((step) => (
          <div key={step.action} className="step">
            <i className={step.done ? "dot ok" : "dot warn"} />
            <span>{step.text}</span>
            {!step.done && <Button onClick={() => go(step.action)}>Mở</Button>}
          </div>
        ))
      ) : (
        <p className="step muted">Đã thiết lập đủ.</p>
      )}
    </Menu>
  );
}
