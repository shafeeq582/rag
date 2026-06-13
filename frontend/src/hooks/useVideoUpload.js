import { useState, useRef, useCallback } from "react";
import { uploadVideo, getVideoStatus } from "../services/api";

export function useVideoUpload() {
  const [file, setFile] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [processingStatus, setProcessingStatus] = useState(null);
  const [processingPercent, setProcessingPercent] = useState(0);
  const [processingStage, setProcessingStage] = useState("");
  const [videoId, setVideoId] = useState(null);
  const [error, setError] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const pollRef = useRef(null);

  const stopPolling = () => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  };

  const startPolling = useCallback((id) => {
    stopPolling();
    pollRef.current = setInterval(async () => {
      try {
        const { data } = await getVideoStatus(id);
        setProcessingStatus(data.status);
        setProcessingPercent(data.percent || 0);
        setProcessingStage(data.stage || "");
        if (data.error_message) setError(data.error_message);
        if (data.status === "completed" || data.status === "failed") {
          stopPolling();
        }
      } catch {
        // network hiccup — keep polling
      }
    }, 2000);
  }, []);

  const upload = useCallback(async (selectedFile) => {
    setError(null);
    setFile(selectedFile);
    setUploadProgress(0);
    setProcessingStatus("uploading");
    setIsUploading(true);

    const ALLOWED = ["video/mp4", "video/avi", "video/x-matroska", "video/quicktime", "video/webm"];
    if (!ALLOWED.includes(selectedFile.type) && !selectedFile.name.match(/\.(mp4|avi|mkv|mov|webm)$/i)) {
      setError("Unsupported file type. Please upload mp4, avi, mkv, or mov.");
      setIsUploading(false);
      return;
    }

    try {
      const { data } = await uploadVideo(selectedFile, setUploadProgress);
      setVideoId(data.id);
      setProcessingStatus(data.status);
      setIsUploading(false);
      startPolling(data.id);
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || "Upload failed.";
      setError(msg);
      setProcessingStatus("failed");
      setIsUploading(false);
    }
  }, [startPolling]);

  const reset = useCallback(() => {
    stopPolling();
    setFile(null);
    setUploadProgress(0);
    setProcessingStatus(null);
    setProcessingPercent(0);
    setProcessingStage("");
    setVideoId(null);
    setError(null);
    setIsUploading(false);
  }, []);

  return {
    upload, reset, file,
    uploadProgress, isUploading,
    processingStatus, processingPercent, processingStage,
    videoId, error,
  };
}
