import { useState, useCallback } from "react";
import { queryVideo } from "../services/api";

export function useChat(videoId) {
  const [messages, setMessages] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  const sendMessage = useCallback(async (question, topK = 5) => {
    if (!question.trim() || isLoading) return;
    setError(null);

    const userMsg = { role: "user", content: question, id: Date.now() };
    setMessages((prev) => [...prev, userMsg]);
    setIsLoading(true);

    try {
      const { data } = await queryVideo(videoId, {
        question,
        session_id: sessionId,
        top_k: topK,
      });
      setSessionId(data.session_id);
      const assistantMsg = {
        role: "assistant",
        content: data.answer,
        sources: data.sources || [],
        retrievedChunks: data.retrieved_chunks || [],
        processingTimeMs: data.processing_time_ms,
        confidence: data.confidence,
        id: Date.now() + 1,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      const msg = err.response?.data?.detail || "Query failed. Is the backend running?";
      setError(msg);
      setMessages((prev) => prev.filter((m) => m.id !== userMsg.id));
    } finally {
      setIsLoading(false);
    }
  }, [videoId, sessionId, isLoading]);

  const clearChat = useCallback(() => {
    setMessages([]);
    setSessionId(null);
    setError(null);
  }, []);

  return { messages, sendMessage, clearChat, isLoading, error, sessionId };
}
