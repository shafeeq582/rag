import { useRef, useState } from "react";
import { Upload, Film, X } from "lucide-react";
import ProcessingStatus from "./ProcessingStatus";

export default function VideoUploader({ onUpload, uploadProgress, processingStatus,
  processingPercent, processingStage, error, isUploading, onRetry }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);

  const handleFile = (file) => {
    if (!file) return;
    setSelectedFile(file);
    onUpload(file);
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    handleFile(e.dataTransfer.files[0]);
  };

  const isProcessing = ["uploading", "uploaded", "processing"].includes(processingStatus);
  const isDone = processingStatus === "completed";

  if (isProcessing || isDone || processingStatus === "failed") {
    return (
      <div className="panel p-6 space-y-5 w-full max-w-lg mx-auto">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Film size={18} className="text-indigo-400" />
            <div>
              <p className="text-sm font-medium text-[#F1F5F9] truncate max-w-[240px]">
                {selectedFile?.name || "Video"}
              </p>
              {selectedFile && (
                <p className="text-xs text-[#94A3B8]">
                  {(selectedFile.size / (1024 * 1024)).toFixed(1)} MB
                </p>
              )}
            </div>
          </div>
        </div>

        {isUploading && (
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs text-[#94A3B8]">
              <span>Uploading...</span>
              <span className="font-mono">{uploadProgress}%</span>
            </div>
            <div className="h-1.5 bg-[#2A2A32] rounded-full overflow-hidden">
              <div
                className="h-full bg-indigo-500 rounded-full transition-all duration-300"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          </div>
        )}

        {!isUploading && (
          <ProcessingStatus
            status={processingStatus}
            percent={processingPercent}
            stage={processingStage}
            error={error}
            onRetry={onRetry}
          />
        )}
      </div>
    );
  }

  return (
    <div
      className={`panel p-8 w-full max-w-lg mx-auto transition-all duration-200
        ${dragging ? "border-indigo-500 glow-indigo" : "border-[#2A2A32]"}
        cursor-pointer hover:border-indigo-500/50`}
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".mp4,.avi,.mkv,.mov,.webm"
        className="hidden"
        onChange={(e) => handleFile(e.target.files[0])}
      />
      <div className="flex flex-col items-center gap-4 text-center">
        <div className={`w-16 h-16 rounded-2xl flex items-center justify-center
          bg-indigo-500/10 border border-indigo-500/30 transition-all duration-200
          ${dragging ? "glow-indigo bg-indigo-500/20" : ""}`}>
          <Upload size={28} className="text-indigo-400" />
        </div>
        <div>
          <p className="text-[#F1F5F9] font-medium">Drop your video here</p>
          <p className="text-sm text-[#94A3B8] mt-1">or click to browse</p>
        </div>
        <p className="text-xs text-[#475569]">MP4, AVI, MKV, MOV — up to 500 MB</p>
      </div>
      {error && (
        <p className="mt-4 text-sm text-red-400 text-center">{error}</p>
      )}
    </div>
  );
}
