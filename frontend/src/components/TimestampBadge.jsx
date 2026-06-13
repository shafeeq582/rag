export default function TimestampBadge({ startTime, endTime, onClick }) {
  const fmt = (s) => {
    if (s == null) return "??:??";
    const t = Math.floor(s);
    const h = Math.floor(t / 3600);
    const m = Math.floor((t % 3600) / 60);
    const sec = t % 60;
    if (h > 0) return `${h}:${String(m).padStart(2,"0")}:${String(sec).padStart(2,"0")}`;
    return `${String(m).padStart(2,"0")}:${String(sec).padStart(2,"0")}`;
  };

  return (
    <button
      onClick={() => onClick?.(startTime)}
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full
                 bg-indigo-500/20 border border-indigo-500/40 text-indigo-300
                 font-mono text-xs hover:bg-indigo-500/30 hover:border-indigo-400
                 hover:glow-indigo transition-all duration-150 cursor-pointer"
    >
      {fmt(startTime)}{endTime != null ? ` — ${fmt(endTime)}` : ""}
    </button>
  );
}
