import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
  timeout: 120000,
});

export const uploadVideo = (file, onProgress) => {
  const formData = new FormData();
  formData.append("file", file);
  return api.post("/api/videos/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    onUploadProgress: (e) => {
      if (onProgress && e.total) {
        onProgress(Math.round((e.loaded * 100) / e.total));
      }
    },
  });
};

export const getVideoStatus = (videoId) =>
  api.get(`/api/videos/${videoId}/status`);

export const getVideoDetail = (videoId) =>
  api.get(`/api/videos/${videoId}`);

export const listVideos = () => api.get("/api/videos/");

export const deleteVideo = (videoId) =>
  api.delete(`/api/videos/${videoId}`);

export const queryVideo = (videoId, payload) =>
  api.post(`/api/videos/${videoId}/query`, payload);

export const summarizeVideo = (videoId) =>
  api.post(`/api/videos/${videoId}/summarize`);

export const timelineSearch = (videoId, keyword) =>
  api.post(`/api/videos/${videoId}/timeline-search`, { keyword });

export default api;
