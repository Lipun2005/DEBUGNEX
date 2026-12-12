import "./DashboardRobot.css";

interface DashboardRobotProps {
  status: "idle" | "thinking" | "scanning" | "verifying" | "error";
  onClick: () => void;
}

const statusLabels = {
  idle: "Ready to help",
  thinking: "Thinking...",
  scanning: "Scanning code...",
  verifying: "Verifying fix...",
  error: "Needs attention"
};

export default function DashboardRobot({
  status,
  onClick
}: DashboardRobotProps) {
  return (
    <button
      type="button"
      className={`dashboard-robot robot-${status}`}
      onClick={onClick}
      aria-label="Open DEBUGNEX AI Assistant"
      title="Talk to DEBUGNEX"
    >
      <span className="robot-status">{statusLabels[status]}</span>

      <span className="robot-character">
        <span className="robot-antenna">
          <span />
        </span>

        <span className="robot-head">
          <span className="robot-ear left" />
          <span className="robot-ear right" />
          <span className="robot-face">
            <span className="robot-eye" />
            <span className="robot-eye" />
            <span className="robot-smile" />
          </span>
        </span>

        <span className="robot-neck" />

        <span className="robot-torso">
          <span className="robot-chest-light" />
          <span className="robot-chest-label">N</span>
          <span className="robot-chest-line" />
        </span>

        <span className="robot-arm left">
          <span className="robot-hand" />
        </span>
        <span className="robot-arm right">
          <span className="robot-hand" />
        </span>

        <span className="robot-leg left">
          <span className="robot-foot" />
        </span>
        <span className="robot-leg right">
          <span className="robot-foot" />
        </span>

        <span className="robot-shadow" />
      </span>

      <span className="robot-caption">DEBUGNEX AI</span>
    </button>
  );
}