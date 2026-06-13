import { useState } from "react";
import { Search, Clock, Loader2 } from "lucide-react";
import { timelineSearch } from "../services/api";
import TimestampBadge from "./TimestampBadge";

export default function TimelineSearch({ videoId, onSeek }) {
  const [keyword, setKeyword] = useState("");
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const search = async () => {
    if (!keyword.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const { data } = await timelineSearch(videoId, keyword.trim());
      setResults(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      {/* Search bar */}
      <div className="p-4 border-b border-[#2A2A32]">
        <div className="flex gap-2">
          <input
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && search()}
            placeholder="Search when a topic was discussed…"
            className="flex-1 bg-[#0F0F11] border border-[#2A2A32] rounded-xl px-4 py-2.5
                       text-sm text-[#F1F5F9] placeholder-[#475569]
                       focus:outline-none focus:border-indigo-500/60 transition-colors"
          />
          <button
            onClick={search}
            disabled={!keyword.trim() || loading}
            className="w-10 h-10 rounded-xl bg-indigo-500 hover:bg-indigo-400
                       disabled:bg-[#2A2A32] disabled:text-[#475569]
                       flex items-center justify-center transition-colors"
          >
            {loading ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />}
          </button>
        </div>
      </div>

      {/* Results */}
      <div className="flex-1 overflow-y-auto p-4">
        {!results && !loading && (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-center">
            <Clock size={28} className="text-[#2A2A32]" />
            <p className="text-sm text-[#475569]">
              Find every moment a topic was discussed
            </p>
          </div>
        )}

        {error && (
          <p className="text-sm text-red-400 text-center">{error}</p>
        )}

        {results && (
          <div className="space-y-1">
            <p className="text-xs text-[#475569] mb-3">
              {results.total_found === 0
                ? `No mentions of "${results.query}" found`
                : `${results.total_found} mention${results.total_found !== 1 ? "s" : ""} of "${results.query}"`}
            </p>

            {results.occurrences.map((o, i) => (
              <div
                key={i}
                className="flex gap-3 p-3 rounded-lg hover:bg-[#1A1A1F] cursor-pointer
                           border border-transparent hover:border-[#2A2A32] transition-all group"
                onClick={() => onSeek?.(o.timestamp_seconds)}
              >
                <div className="flex flex-col items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-indigo-500 group-hover:glow-indigo transition-all" />
                  {i < results.occurrences.length - 1 && (
                    <div className="w-px flex-1 bg-[#2A2A32] min-h-[20px]" />
                  )}
                </div>
                <div className="flex-1 pb-2">
                  <TimestampBadge startTime={o.timestamp_seconds} onClick={onSeek} />
                  <p className="mt-1.5 text-xs text-[#94A3B8] leading-relaxed line-clamp-2">
                    {o.context}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
