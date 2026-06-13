import { useState, useRef, useEffect } from "react";
import { Send, Loader2, MessageSquare, RefreshCw } from "lucide-react";
import { useChat } from "../hooks/useChat";
import AnswerCard from "./AnswerCard";

export default function ChatInterface({ videoId, onSeek }) {
  const { messages, sendMessage, clearChat, isLoading, error } = useChat(videoId);
  const [input, setInput] = useState("");
  const bottomRef = useRef(null);
  const inputRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const handleSend = () => {
    if (!input.trim() || isLoading) return;
    sendMessage(input.trim());
    setInput("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "42px";
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const SUGGESTIONS = [
    "What is this video about?",
    "Summarize the key points",
    "What was discussed at 5 minutes?",
  ];

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-[#2A2A32] flex-shrink-0">
        <div className="flex items-center gap-2 text-sm text-[#94A3B8]">
          <MessageSquare size={14} />
          <span>
            {messages.length === 0
              ? "Ask anything about this video"
              : `${Math.floor(messages.length / 2)} question${messages.length > 2 ? "s" : ""}`}
          </span>
        </div>
        {messages.length > 0 && (
          <button
            onClick={clearChat}
            className="text-xs text-[#475569] hover:text-[#94A3B8] flex items-center gap-1 transition-colors"
          >
            <RefreshCw size={12} /> Clear
          </button>
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 min-h-0">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
            <MessageSquare size={32} className="text-[#2A2A32]" />
            <p className="text-sm text-[#475569]">Ask a question about the video content</p>
            <div className="flex flex-wrap gap-2 justify-center">
              {SUGGESTIONS.map((q) => (
                <button
                  key={q}
                  onClick={() => { setInput(q); inputRef.current?.focus(); }}
                  className="text-xs px-3 py-1.5 rounded-full border border-[#2A2A32]
                             text-[#94A3B8] hover:border-indigo-500/50 hover:text-indigo-300 transition-colors"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            {msg.role === "user" ? (
              <div className="max-w-[80%] px-4 py-2.5 rounded-2xl rounded-tr-sm
                              bg-indigo-500/20 border border-indigo-500/30 text-sm text-[#F1F5F9]">
                {msg.content}
              </div>
            ) : (
              <div className="max-w-[90%] w-full">
                <AnswerCard
                  answer={msg.content}
                  sources={msg.sources}
                  retrievedChunks={msg.retrievedChunks}
                  processingTimeMs={msg.processingTimeMs}
                  confidence={msg.confidence}
                  onSeek={onSeek}
                />
              </div>
            )}
          </div>
        ))}

        {isLoading && (
          <div className="flex justify-start">
            <div className="panel px-4 py-3 flex items-center gap-2">
              <Loader2 size={14} className="animate-spin text-indigo-400" />
              <span className="text-sm text-[#94A3B8]">Thinking…</span>
            </div>
          </div>
        )}

        {error && (
          <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-sm text-red-400">
            {error}
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="p-4 border-t border-[#2A2A32] flex-shrink-0">
        <div className="flex gap-2 items-end">
          <textarea
            ref={(el) => { inputRef.current = el; textareaRef.current = el; }}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = "42px";
              e.target.style.height = Math.min(e.target.scrollHeight, 128) + "px";
            }}
            onKeyDown={handleKeyDown}
            placeholder="Ask about the video… (Enter to send, Shift+Enter for newline)"
            rows={1}
            disabled={isLoading}
            className="flex-1 bg-[#0F0F11] border border-[#2A2A32] rounded-xl px-4 py-2.5
                       text-sm text-[#F1F5F9] placeholder-[#475569] resize-none
                       focus:outline-none focus:border-indigo-500/60 transition-colors"
            style={{ minHeight: "42px", maxHeight: "128px" }}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || isLoading}
            className="w-10 h-10 rounded-xl bg-indigo-500 hover:bg-indigo-400
                       disabled:bg-[#2A2A32] disabled:text-[#475569]
                       flex items-center justify-center transition-colors flex-shrink-0"
          >
            {isLoading ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
          </button>
        </div>
      </div>
    </div>
  );
}
