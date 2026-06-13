import { Check, Loader2, AlertCircle } from "lucide-react";

const STAGES = [
  { key: "audio",    label: "Audio",      keywords: ["audio", "extract"] },
  { key: "transcribe", label: "Transcribe", keywords: ["transcrib", "speech"] },
  { key: "frames",   label: "Frames",     keywords: ["frame", "visual"] },
  { key: "captions", label: "Captions",   keywords: ["caption", "blip"] },
  { key: "index",    label: "Index",      keywords: ["index", "embed", "knowledge"] },
];

function getActiveStage(stage, percent) {
  if (!stage) return -1;
  const lower = stage.toLowerCase();
  return STAGES.findIndex((s) => s.keywords.some((k) => lower.includes(k)));
}

export default function ProcessingStatus({ status, percent, stage, error, onRetry }) {
  const activeIdx = getActiveStage(stage, percent);
  const isDone = status === "completed";
  const isFailed = status === "failed";

  return (
    <div className="w-full space-y-5">
      {/* Stage pipeline */}
      <div className="flex items-center gap-1">
        {STAGES.map((s, i) => {
          const done = isDone || (percent > 0 && i < activeIdx);
          const active = !isDone && i === activeIdx;
          const pending = !done && !active;

          return (
            <div key={s.key} className="flex items-center flex-1">
              <div className="flex flex-col items-center gap-1.5 flex-1">
                <div className={`
                  w-8 h-8 rounded-full flex items-center justify-center
                  transition-all duration-500 text-xs font-mono
                  ${done ? "bg-green-500/20 border border-green-500 text-green-400 glow-green" : ""}
                  ${active ? "bg-indigo-500/20 border border-indigo-500 text-indigo-300 glow-indigo animate-pulse" : ""}
                  ${pending ? "bg-[#1A1A1F] border border-[#2A2A32] text-[#475569]" : ""}
                  ${isFailed ? "bg-red-500/10 border border-red-500/50 text-red-400" : ""}
                `}>
                  {done ? <Check size={14} /> : active ? <Loader2 size={14} className="animate-spin" /> : i + 1}
                </div>
                <span className={`text-[10px] font-mono whitespace-nowrap
                  ${done ? "text-green-400" : active ? "text-indigo-300" : "text-[#475569]"}`}>
                  {s.label}
                </span>
              </div>
              {i < STAGES.length - 1 && (
                <div className={`h-px flex-1 mx-1 transition-colors duration-500
                  ${done ? "bg-green-500/40" : active ? "bg-indigo-500/40" : "bg-[#2A2A32]"}`}
                />
              )}
            </div>
          );
        })}
      </div>

      {/* Progress bar */}
      {!isFailed && (
        <div className="space-y-1.5">
          <div className="flex justify-between text-xs text-[#94A3B8]">
            <span className="truncate">{stage || (isDone ? "Ready" : "Waiting...")}</span>
            <span className="font-mono ml-2">{percent}%</span>
          </div>
          <div className="h-1.5 bg-[#2A2A32] rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-700
                ${isDone ? "bg-green-500" : "bg-indigo-500"}`}
              style={{ width: `${isDone ? 100 : percent}%` }}
            />
          </div>
        </div>
      )}

      {/* Error state */}
      {isFailed && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 space-y-2">
          <div className="flex items-start gap-2 text-red-400 text-sm">
            <AlertCircle size={16} className="mt-0.5 flex-shrink-0" />
            <span className="break-words">{error || "Processing failed."}</span>
          </div>
          {onRetry && (
            <button
              onClick={onRetry}
              className="text-xs px-3 py-1.5 rounded-md bg-red-500/20
                         hover:bg-red-500/30 text-red-300 transition-colors"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {/* Done state */}
      {isDone && (
        <div className="flex items-center gap-2 text-green-400 text-sm">
          <Check size={16} />
          <span>Ready to explore →</span>
        </div>
      )}
    </div>
  );
}
