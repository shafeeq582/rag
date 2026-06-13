import { useState } from "react";
import { ChevronDown, ChevronUp, Zap } from "lucide-react";
import TimestampBadge from "./TimestampBadge";
import FrameViewer from "./FrameViewer";

export default function AnswerCard({ answer, sources, retrievedChunks, processingTimeMs, confidence, onSeek }) {
  const [showSources, setShowSources] = useState(false);
  const visualChunks = (retrievedChunks || []).filter((c) => c.source_type === "image_caption");

  return (
    <div className="panel p-4 space-y-3">
      {/* Answer text */}
      <div className="text-sm text-[#F1F5F9] leading-relaxed whitespace-pre-wrap">
        {answer}
      </div>

      {/* Frame thumbnails */}
      {visualChunks.length > 0 && (
        <div className="flex gap-2 flex-wrap">
          {visualChunks.map((c, i) => (
            <FrameViewer
              key={i}
              framePath={c.frame_path}
              timestamp={c.start_time}
              caption={c.text}
            />
          ))}
        </div>
      )}

      {/* Sources toggle */}
      {sources?.length > 0 && (
        <div>
          <button
            onClick={() => setShowSources((v) => !v)}
            className="flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-indigo-300 transition-colors"
          >
            {showSources ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            {sources.length} source{sources.length !== 1 ? "s" : ""}
          </button>
          {showSources && (
            <div className="mt-2 space-y-2">
              {sources.map((s, i) => (
                <div key={i} className="flex items-start gap-2 p-2 rounded-lg bg-[#0F0F11] border border-[#2A2A32]">
                  <TimestampBadge startTime={s.start_time} endTime={s.end_time} onClick={onSeek} />
                  <p className="text-xs text-[#94A3B8] flex-1 leading-relaxed">{s.snippet}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Meta line */}
      <div className="flex items-center gap-3 text-[10px] text-[#475569] font-mono pt-1 border-t border-[#2A2A32]">
        <span className="flex items-center gap-1">
          <Zap size={10} />
          {processingTimeMs ? `${(processingTimeMs / 1000).toFixed(1)}s` : "—"}
        </span>
        {confidence != null && (
          <span>confidence {Math.round(confidence * 100)}%</span>
        )}
        {retrievedChunks?.length > 0 && (
          <span>{retrievedChunks.length} chunks retrieved</span>
        )}
      </div>
    </div>
  );
}
