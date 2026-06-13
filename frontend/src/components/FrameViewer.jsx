import { useState } from "react";
import { X } from "lucide-react";

export default function FrameViewer({ framePath, timestamp, caption }) {
  const [expanded, setExpanded] = useState(false);
  const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
  const src = framePath?.startsWith("/") ? `${API}/frames${framePath}` : framePath;

  if (!framePath) return null;

  return (
    <>
      <button
        onClick={() => setExpanded(true)}
        className="relative overflow-hidden rounded-lg border border-[#2A2A32]
                   hover:border-indigo-500/50 transition-colors w-20 h-14 flex-shrink-0"
      >
        <img src={src} alt={caption || "Frame"} className="w-full h-full object-cover" />
        <div className="absolute inset-0 bg-black/40 opacity-0 hover:opacity-100
                        transition-opacity flex items-center justify-center">
          <span className="text-white text-xs">View</span>
        </div>
      </button>

      {expanded && (
        <div
          className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
          onClick={() => setExpanded(false)}
        >
          <div className="relative max-w-3xl w-full panel p-4">
            <button
              onClick={() => setExpanded(false)}
              className="absolute top-3 right-3 text-[#94A3B8] hover:text-white"
            >
              <X size={18} />
            </button>
            <img src={src} alt={caption} className="w-full rounded-lg" />
            {caption && <p className="mt-3 text-sm text-[#94A3B8]">{caption}</p>}
          </div>
        </div>
      )}
    </>
  );
}
