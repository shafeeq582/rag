import { useState, useEffect, useRef } from "react";
import { Film, Plus, Trash2, CheckCircle, Loader2, AlertCircle, Clock } from "lucide-react";
import { listVideos, deleteVideo, getVideoDetail } from "./services/api";
import { useVideoUpload } from "./hooks/useVideoUpload";
import VideoUploader from "./components/VideoUploader";
import VideoPlayer from "./components/VideoPlayer";
import ChatInterface from "./components/ChatInterface";
import SummaryPanel from "./components/SummaryPanel";
import TimelineSearch from "./components/TimelineSearch";

const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

const STATUS_ICON = {
  completed: <CheckCircle size={12} className="text-green-400" />,
  processing: <Loader2 size={12} className="text-indigo-400 animate-spin" />,
  uploaded:   <Loader2 size={12} className="text-indigo-400 animate-spin" />,
  failed:     <AlertCircle size={12} className="text-red-400" />,
};

const TABS = ["Ask", "Summary", "Timeline"];

export default function App() {
  const [videos, setVideos] = useState([]);
  const [activeVideoId, setActiveVideoId] = useState(null);
  const [activeVideo, setActiveVideo] = useState(null);
  const [activeTab, setActiveTab] = useState("Ask");
  const [seekTo, setSeekTo] = useState(null);
  const [showUploader, setShowUploader] = useState(false);

  const upload = useVideoUpload();

  // Load video list on mount
  useEffect(() => {
    fetchVideos();
    const interval = setInterval(fetchVideos, 5000);
    return () => clearInterval(interval);
  }, []);

  // Load active video detail when selection changes
  useEffect(() => {
    if (activeVideoId) {
      getVideoDetail(activeVideoId)
        .then(({ data }) => setActiveVideo(data))
        .catch(() => {});
    }
  }, [activeVideoId]);

  // Auto-select newly uploaded video when it completes
  useEffect(() => {
    if (upload.videoId && upload.processingStatus === "completed") {
      setActiveVideoId(upload.videoId);
      setShowUploader(false);
      fetchVideos();
    }
  }, [upload.videoId, upload.processingStatus]);

  const fetchVideos = async () => {
    try {
      const { data } = await listVideos();
      setVideos(data);
    } catch { /* ignore */ }
  };

  const handleDelete = async (id, e) => {
    e.stopPropagation();
    if (!confirm("Delete this video and all its data?")) return;
    await deleteVideo(id);
    if (activeVideoId === id) { setActiveVideoId(null); setActiveVideo(null); }
    fetchVideos();
  };

  const videoSrc = activeVideo
    ? `${API}/uploads/${activeVideoId}/${encodeURIComponent(activeVideo.original_name)}`
    : null;

  const handleSeek = (seconds) => {
    setSeekTo(seconds);
    setTimeout(() => setSeekTo(null), 100);
  };

  return (
    <div className="flex h-screen bg-[#0F0F11] text-[#F1F5F9] overflow-hidden">

      {/* ── LEFT PANEL — Video Library ── */}
      <div className="w-64 flex-shrink-0 border-r border-[#2A2A32] flex flex-col">
        <div className="p-4 border-b border-[#2A2A32]">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-sm">VideoRAG</span>
            <button
              onClick={() => { setShowUploader(true); setActiveVideoId(null); upload.reset(); }}
              className="w-7 h-7 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30
                         border border-indigo-500/40 flex items-center justify-center transition-colors"
            >
              <Plus size={14} className="text-indigo-400" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {videos.length === 0 && (
            <div className="text-center py-8 text-xs text-[#475569]">
              No videos yet.<br />Click + to upload one.
            </div>
          )}
          {videos.map((v) => (
            <div
              key={v.id}
              onClick={() => { setActiveVideoId(v.id); setShowUploader(false); }}
              className={`group flex items-center gap-2 p-2.5 rounded-lg cursor-pointer
                          transition-all text-sm
                          ${activeVideoId === v.id
                            ? "bg-indigo-500/15 border border-indigo-500/40"
                            : "hover:bg-[#1A1A1F] border border-transparent"}`}
            >
              <div className="flex-shrink-0">{STATUS_ICON[v.status] || <Film size={12} className="text-[#475569]" />}</div>
              <div className="flex-1 min-w-0">
                <p className="truncate text-xs font-medium">{v.original_name}</p>
                <p className="text-[10px] text-[#475569] font-mono">
                  {v.status === "completed" && v.duration_seconds
                    ? formatDur(v.duration_seconds)
                    : v.status}
                </p>
              </div>
              <button
                onClick={(e) => handleDelete(v.id, e)}
                className="opacity-0 group-hover:opacity-100 transition-opacity
                           text-[#475569] hover:text-red-400"
              >
                <Trash2 size={12} />
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* ── CENTER PANEL — Main Content ── */}
      <div className="flex-1 flex flex-col min-w-0">
        {showUploader || !activeVideoId ? (
          <div className="flex-1 flex items-center justify-center p-8">
            <div className="w-full max-w-lg space-y-4">
              {showUploader || videos.length === 0 ? (
                <>
                  <VideoUploader
                    onUpload={upload.upload}
                    uploadProgress={upload.uploadProgress}
                    processingStatus={upload.processingStatus}
                    processingPercent={upload.processingPercent}
                    processingStage={upload.processingStage}
                    error={upload.error}
                    isUploading={upload.isUploading}
                  />
                  {upload.processingStatus === "completed" && (
                    <button
                      onClick={() => { setActiveVideoId(upload.videoId); setShowUploader(false); }}
                      className="w-full py-2.5 rounded-xl bg-indigo-500 hover:bg-indigo-400
                                 text-white text-sm font-medium transition-colors"
                    >
                      Start exploring →
                    </button>
                  )}
                </>
              ) : (
                <div className="text-center text-[#475569]">
                  <Film size={48} className="mx-auto mb-4 text-[#2A2A32]" />
                  <p>Select a video from the library</p>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="flex-1 flex flex-col min-h-0 p-4 gap-4">
            {/* Video player */}
            <div className="flex-shrink-0">
              <VideoPlayer videoSrc={videoSrc} seekTo={seekTo} />
            </div>

            {/* Tabs */}
            <div className="flex-1 panel flex flex-col min-h-0">
              <div className="flex border-b border-[#2A2A32] flex-shrink-0">
                {TABS.map((tab) => (
                  <button
                    key={tab}
                    onClick={() => setActiveTab(tab)}
                    className={`px-5 py-2.5 text-sm font-medium transition-colors
                      ${activeTab === tab
                        ? "text-indigo-300 border-b-2 border-indigo-500"
                        : "text-[#475569] hover:text-[#94A3B8]"}`}
                  >
                    {tab}
                  </button>
                ))}
              </div>
              <div className="flex-1 min-h-0">
                {activeTab === "Ask" && <ChatInterface videoId={activeVideoId} onSeek={handleSeek} />}
                {activeTab === "Summary" && <SummaryPanel videoId={activeVideoId} />}
                {activeTab === "Timeline" && <TimelineSearch videoId={activeVideoId} onSeek={handleSeek} />}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* ── RIGHT PANEL — Stats ── */}
      {activeVideo && activeVideoId && (
        <div className="w-56 flex-shrink-0 border-l border-[#2A2A32] p-4 space-y-4 overflow-y-auto">
          <h3 className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider">Video Info</h3>
          <div className="space-y-3 text-xs">
            <Stat label="Status" value={activeVideo.status} accent={activeVideo.status === "completed"} />
            {activeVideo.duration_seconds && (
              <Stat label="Duration" value={formatDur(activeVideo.duration_seconds)} mono />
            )}
            {activeVideo.file_size_bytes && (
              <Stat label="Size" value={`${(activeVideo.file_size_bytes / (1024*1024)).toFixed(1)} MB`} mono />
            )}
            {activeVideo.total_chunks > 0 && (
              <>
                <Stat label="Total Chunks" value={activeVideo.total_chunks} mono />
                <Stat label="Transcript" value={activeVideo.transcript_chunks} mono />
                <Stat label="Visual" value={activeVideo.visual_chunks} mono />
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, mono, accent }) {
  return (
    <div>
      <p className="text-[#475569]">{label}</p>
      <p className={`font-medium mt-0.5 ${mono ? "font-mono" : ""} ${accent ? "text-green-400" : "text-[#F1F5F9]"}`}>
        {value}
      </p>
    </div>
  );
}

function formatDur(s) {
  const t = Math.floor(s);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const sec = t % 60;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${sec}s`;
  return `${sec}s`;
}
