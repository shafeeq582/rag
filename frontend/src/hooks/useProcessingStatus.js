import { useState, useEffect, useRef } from "react";
import { getVideoStatus } from "../services/api";

export function useProcessingStatus(videoId, enabled = true) {
  const [status, setStatus] = useState(null);
  const [percent, setPercent] = useState(0);
  const [stage, setStage] = useState("");
  const [error, setError] = useState(null);
  const pollRef = useRef(null);

  useEffect(() => {
    if (!videoId || !enabled) return;

    const poll = async () => {
      try {
        const { data } = await getVideoStatus(videoId);
        setStatus(data.status);
        setPercent(data.percent || 0);
        setStage(data.stage || "");
        if (data.error_message) setError(data.error_message);
        if (data.status === "completed" || data.status === "failed") {
          clearInterval(pollRef.current);
        }
      } catch { /* keep polling */ }
    };

    poll();
    pollRef.current = setInterval(poll, 2000);
    return () => clearInterval(pollRef.current);
  }, [videoId, enabled]);

  return { status, percent, stage, error };
}
