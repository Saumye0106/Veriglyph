import { AlertTriangle, Check } from "lucide-react";
import type { Change, Progress } from "../api/types";

type State = "done" | "active" | "blocked" | "todo";
interface Step { name: string; detail: string; state: State; owner: string; waiting?: string }

/** Role value for an owner label. Software steps have no human role, so they never wait on someone. */
const OWNER_ROLE: Record<string, string> = { "Labeling engineer": "labeling_engineer", "QA reviewer": "qa_reviewer", Regulatory: "regulatory" };

/** The path every change takes. It is a real sequence, so the steps are numbered. */
const WAITING_FOR: Record<string, string> = {
  "Labeling engineer": "Waiting for a labeling engineer",
  "QA reviewer": "Waiting for the QA reviewer",
  Regulatory: "Waiting for regulatory",
};

export function pipelineSteps(change: Change, p: Progress | undefined, role?: string): Step[] {
  const analyzed = change.status !== "received";
  const n = p?.impacted ?? 0;
  const drafted = p?.drafted ?? 0, blocked = p?.blocking ?? 0;
  const decided = (p?.approved ?? 0) + (p?.released ?? 0);
  const inReview = (p?.in_review ?? 0) + decided + (p?.rejected ?? 0);
  const allDrafted = analyzed && n > 0 && drafted === n;
  const allDecided = n > 0 && decided === n;
  const released = n > 0 && (p?.released ?? 0) === n;
  const steps: Omit<Step, "owner" | "waiting">[] = [
    { name: "Received", detail: "From the source system", state: "done" },
    { name: "Affected labels", detail: analyzed ? `${n.toLocaleString()} labels affected` : "Not run yet", state: analyzed ? "done" : "active" },
    { name: "Drafts", detail: analyzed ? `${drafted.toLocaleString()} of ${n.toLocaleString()} prepared` : "Waiting", state: !analyzed ? "todo" : allDrafted ? "done" : "active" },
    { name: "Checks", detail: drafted ? (blocked ? `${blocked.toLocaleString()} blocked by findings` : `${(p?.checked ?? 0).toLocaleString()} checked, none blocking`) : "Waiting", state: !drafted ? "todo" : blocked ? "blocked" : (p?.checked ?? 0) === n ? "done" : "active" },
    { name: "Review", detail: inReview ? `${decided.toLocaleString()} of ${n.toLocaleString()} approved` : "Not opened", state: allDecided ? "done" : inReview ? "active" : "todo" },
    { name: "Release", detail: released ? "Signed package issued" : "Not released", state: released ? "done" : allDecided ? "active" : "todo" },
  ];
  const owners = ["Software", "Software", "Labeling engineer", "Software", "QA reviewer", "Regulatory"];
  return steps.map((s, i) => {
    const owner = owners[i];
    const ownerRole = OWNER_ROLE[owner];
    const waiting = s.state === "active" && ownerRole && role !== ownerRole ? WAITING_FOR[owner] : undefined;
    return { ...s, owner, waiting };
  });
}

export function PipelineRail({ change, progress, role }: { change: Change; progress?: Progress; role?: string }) {
  const steps = pipelineSteps(change, progress, role);
  return (
    <ol className="rail" aria-label="Progress of this change">
      {steps.map((s, i) => (
        <li key={s.name} style={{ ["--n" as string]: i }} className={s.state} aria-current={s.state === "active" ? "step" : undefined}>
          <span className="mark" aria-hidden>{s.state === "done" ? <Check size={14} /> : s.state === "blocked" ? <AlertTriangle size={14} /> : i + 1}</span>
          <div>
            <div className="name">{s.name}<span className="sr-only">, {s.state === "done" ? "done" : s.state === "blocked" ? "blocked" : s.state === "active" ? "in progress" : "not started"}</span></div>
            <div className="detail num">{s.detail}</div>
            <div className="owner">{s.owner}</div>
            {s.waiting && <div className="owner waiting">{s.waiting}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}
