// Member 2: plain answers about data impact, recovery and risk
const count = (n) => Number(n).toLocaleString();

function impactText(kind, impact) {
  const n = impact?.affected_rows;
  if (n === null || n === undefined) return "Not checked against data.";
  if (kind === "NO_DATA_EFFECT") return "No stored rows are changed.";
  const of = `${count(n)} of ${count(impact.total_rows)} rows`;
  if (kind === "DROP_COLUMN") return `${of} would lose a value.`;
  if (kind === "DROP_TABLE") return `${of} would be deleted.`;
  if (kind === "SET_NOT_NULL") return `${of} are empty and would block this change.`;
  if (kind === "ADD_UNIQUE") return `${of} have duplicate values.`;
  if (kind === "SHRINK_VARCHAR") return `${of} have text that is too long.`;
  if (kind === "ADD_REQUIRED_COLUMN") return `${of} would have no value for the new column.`;
  return `${of} are affected.`;
}

function recoveryText(undo) {
  if (undo?.data_recoverable === true) return "Yes, no stored data is lost by this.";
  if (undo?.data_recoverable === false) return "No, not without a backup.";
  return "Unknown, this change type is not checked.";
}

export default function Member2Answer({ change }) {
  if (!change.data_impact) return null;
  const { analysis_type, data_impact, reversibility, risk_score } = change;
  const answers = [
    ["How much data is affected?", impactText(analysis_type, data_impact)],
    ["Can we get the data back?", recoveryText(reversibility)],
    ["How risky is it?", `${risk_score.risk_level} (score ${risk_score.score} out of 100)`],
    ["How do we know?", data_impact.evidence],
  ];
  return (
    <div className="p-3 rounded-xl bg-cyan-500/10 border border-cyan-500/30 grid grid-cols-1 md:grid-cols-2 gap-3">
      {answers.map(([question, answer]) => (
        <div key={question}>
          <p className="text-slate-400">{question}</p>
          <p className="text-sm font-semibold text-white">{answer}</p>
        </div>
      ))}
    </div>
  );
}