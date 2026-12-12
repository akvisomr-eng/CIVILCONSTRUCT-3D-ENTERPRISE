import { useEffect, useRef } from "react";

export type LogLevel = "info" | "ok" | "warn" | "err" | "solver";
export interface LogLine { id: number; time: string; level: LogLevel; msg: string }

let seq = 0;
export function mkLog(level: LogLevel, msg: string): LogLine {
  const d = new Date();
  const time = d.toTimeString().slice(0, 8);
  return { id: ++seq, time, level, msg };
}

export default function Console({
  lines, onClear, solverState,
}: {
  lines: LogLine[];
  onClear: () => void;
  solverState: { status: string; dof: number | null };
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [lines]);

  const statusID: Record<string, string> = {
    idle: "menganggur",
    solving: "menghitung",
    converged: "konvergen",
    error: "galat",
  };

  return (
    <div className="console">
      <div className="console-head">
        <span style={{ fontSize: 9, letterSpacing: "0.16em", color: "var(--txt-3)", textTransform: "uppercase" }}>
          Konsol Teknik
        </span>
        <span className={`badge ${solverState.status === "converged" ? "ok" : solverState.status === "error" ? "bad" : "muted"}`}>
          solver: {statusID[solverState.status] ?? solverState.status}
        </span>
        {solverState.dof !== null && <span className="mono small muted">DOF {solverState.dof}</span>}
        <div className="grow" />
        <span className="mono small muted">{lines.length} peristiwa</span>
        <button className="btn sm ghost" onClick={onClear}>Bersihkan</button>
      </div>
      <div className="console-log" ref={ref}>
        {lines.map((l) => (
          <div key={l.id} className={`log-line log-${l.level}`}>
            <span className="log-time">{l.time}</span>
            <span className="log-msg">{l.msg}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
