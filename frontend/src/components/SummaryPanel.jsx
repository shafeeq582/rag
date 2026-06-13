import { useState } from "react";
import { Sparkles, Copy, Check, Loader2 } from "lucide-react";
import { summarizeVideo } from "../services/api";

export default function SummaryPanel({ videoId }) {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);

  const generate = async () => {
    setLoading(true);
    setError(null);
    try {
      const { data } = await summarizeVideo(videoId);
      setSummary(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Summary generation failed.");
    } finally {
      setLoading(false);
    }
  };

  const copyToClipboard = () => {
    if (!summary) return;
    const text = [
      summary.title,
      "",
      "Topics: " + summary.main_topics.join(", "),
      "",
      "Key Points:",
      ...summary.key_points.map((p) => `• ${p}`),
      "",
      summary.conclusion,
    ].join("\n");
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (!summary && !loading) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-4 p-8">
        <Sparkles size={32} className="text-[#2A2A32]" />
        <p className="text-sm text-[#475569] text-center">
          Generate an AI summary with key topics and insights
        </p>
        <button
          onClick={generate}
          className="px-5 py-2.5 rounded-xl bg-indigo-500 hover:bg-indigo-400
                     text-white text-sm font-medium transition-colors"
        >
          Summarize Video
        </button>
        {error && <p className="text-sm text-red-400 text-center">{error}</p>}
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3">
        <Loader2 size={24} className="animate-spin text-indigo-400" />
        <p className="text-sm text-[#94A3B8]">Generating summary…</p>
        <p className="text-xs text-[#475569]">This may take 30–60 seconds</p>
      </div>
    );
  }

  return (
    <div className="overflow-y-auto h-full p-4 space-y-5">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-lg font-semibold text-[#F1F5F9] leading-snug">
          {summary.title}
        </h2>
        <button
          onClick={copyToClipboard}
          className="flex items-center gap-1.5 text-xs text-[#94A3B8]
                     hover:text-indigo-300 transition-colors flex-shrink-0"
        >
          {copied ? <Check size={13} /> : <Copy size={13} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>

      {summary.total_duration && (
        <p className="text-xs text-[#475569] font-mono">{summary.total_duration}</p>
      )}

      {summary.main_topics?.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider">
            Main Topics
          </h3>
          <div className="flex flex-wrap gap-2">
            {summary.main_topics.map((t, i) => (
              <span key={i} className="px-2.5 py-1 rounded-full text-xs
                                       bg-indigo-500/15 border border-indigo-500/30
                                       text-indigo-300">
                {t}
              </span>
            ))}
          </div>
        </div>
      )}

      {summary.key_points?.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider">
            Key Points
          </h3>
          <ol className="space-y-2">
            {summary.key_points.map((p, i) => (
              <li key={i} className="flex gap-3 text-sm text-[#F1F5F9]">
                <span className="font-mono text-xs text-indigo-400 mt-0.5 flex-shrink-0">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span className="leading-relaxed">{p}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      {summary.conclusion && (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider">
            Conclusion
          </h3>
          <blockquote className="pl-3 border-l-2 border-indigo-500/40 text-sm
                                  text-[#94A3B8] leading-relaxed italic">
            {summary.conclusion}
          </blockquote>
        </div>
      )}

      <button
        onClick={generate}
        className="text-xs text-[#475569] hover:text-[#94A3B8] transition-colors"
      >
        Regenerate
      </button>
    </div>
  );
}
