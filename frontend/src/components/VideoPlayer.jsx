import { useRef, useState, useEffect } from "react";
import ReactPlayer from "react-player";
import { Clock } from "lucide-react";

export default function VideoPlayer({ videoSrc, seekTo }) {
  const playerRef = useRef(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  useEffect(() => {
    if (seekTo != null && playerRef.current) {
      playerRef.current.seekTo(seekTo, "seconds");
    }
  }, [seekTo]);

  const fmt = (s) => {
    const t = Math.floor(s || 0);
    const h = Math.floor(t / 3600);
    const m = Math.floor((t % 3600) / 60);
    const sec = t % 60;
    if (h > 0) return `${h}:${String(m).padStart(2,"0")}:${String(sec).padStart(2,"0")}`;
    return `${String(m).padStart(2,"0")}:${String(sec).padStart(2,"0")}`;
  };

  if (!videoSrc) return null;

  return (
    <div className="panel overflow-hidden">
      <div className="relative bg-black aspect-video">
        <ReactPlayer
          ref={playerRef}
          url={videoSrc}
          controls
          width="100%"
          height="100%"
          onProgress={({ playedSeconds }) => setCurrentTime(playedSeconds)}
          onDuration={setDuration}
          style={{ position: "absolute", top: 0, left: 0 }}
        />
      </div>
      <div className="px-3 py-2 flex items-center gap-2 text-xs text-[#94A3B8] border-t border-[#2A2A32]">
        <Clock size={12} />
        <span className="font-mono">{fmt(currentTime)} / {fmt(duration)}</span>
      </div>
    </div>
  );
}
