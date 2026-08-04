import { useState, useRef, useEffect } from "react";
import { motion } from "framer-motion";
import {
  MessageSquare,
  Send,
  Building2,
  MapPin,
  TrendingUp,
  Shield,
  Home,
  Loader2,
  Sparkles,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  results?: AssistantResult[];
  classified_as?: string;
  generated_by?: string;
};

type AssistantResult = {
  id: string;
  source_type: string;
  source_id: string;
  content: string;
  similarity: number;
  metadata: Record<string, unknown>;
};

const SOURCE_ICONS: Record<string, typeof Building2> = {
  property: Home,
  suburb: Building2,
  amenity: MapPin,
  market: TrendingUp,
  crime: Shield,
  census: MapPin,
  explanation: Sparkles,
};

const SOURCE_COLORS: Record<string, string> = {
  property: "text-brand-300",
  suburb: "text-emerald-300",
  market: "text-amber-300",
  crime: "text-red-300",
  census: "text-violet-300",
  amenity: "text-cyan-300",
  explanation: "text-pink-300",
};

const SUGGESTIONS = [
  "What are the most affordable suburbs in Cape Town?",
  "Show me properties with high walk scores",
  "What is the current repo rate and how does it affect property prices?",
  "Which suburbs have the lowest crime rates?",
  "Compare properties with solar vs without solar",
  "Which Cape Town suburbs have the highest average income?",
];

export default function Assistant() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Hi! I'm your Property Intelligence Assistant. Ask me about Cape Town properties, suburbs, market trends, or crime statistics — I answer only from the platform's own data.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSubmit(query: string) {
    if (!query.trim() || loading) return;

    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: query,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const data = await apiFetch<{
        query: string;
        classified_as: string;
        summary: string;
        results: AssistantResult[];
        generated_by?: string;
      }>("/assistant/ask", {
        method: "POST",
        body: JSON.stringify({ query, top_k: 5 }),
      });

      const assistantMsg: Message = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: data.summary || "Here's what I found:",
        results: data.results,
        classified_as: data.classified_as,
        generated_by: data.generated_by,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content:
            "Sorry, I couldn't process that request. Please make sure the RAG index has been populated (Admin > trigger rag_indexing pipeline).",
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="h-full flex flex-col animate-fade-in">
      <div className="flex-shrink-0 mb-4">
        <h1 className="text-2xl font-bold text-white">AI Assistant</h1>
        <p className="text-surface-400 text-sm mt-1">
          Natural language queries about properties, suburbs, and market data
        </p>
      </div>

      <div className="flex-1 flex flex-col min-h-0">
        <div className="flex-1 overflow-y-auto space-y-4 pr-2 scrollbar-thin">
          {messages.map((msg) => (
            <motion.div
              key={msg.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[80%] ${
                  msg.role === "user"
                    ? "bg-brand-600/20 border border-brand-600/30"
                    : "glass-panel"
                } p-4 rounded-xl`}
              >
                {msg.role === "assistant" && msg.classified_as && (
                  <div className="flex items-center gap-2 mb-2">
                    <span className="text-[10px] font-mono uppercase tracking-wider text-surface-500 bg-surface-800 px-2 py-0.5 rounded">
                      {msg.classified_as}
                    </span>
                    {msg.generated_by && (
                      <span
                        className={`text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded flex items-center gap-1 ${
                          msg.generated_by === "template"
                            ? "text-surface-500 bg-surface-800"
                            : "text-brand-300 bg-brand-600/20"
                        }`}
                        title={
                          msg.generated_by === "template"
                            ? "Deterministic summary (no local LLM running)"
                            : `Grounded answer generated by ${msg.generated_by}`
                        }
                      >
                        <Sparkles className="w-2.5 h-2.5" />
                        {msg.generated_by === "template" ? "retrieval" : msg.generated_by}
                      </span>
                    )}
                  </div>
                )}
                <p className="text-sm text-surface-200 whitespace-pre-wrap">{msg.content}</p>

                {msg.results && msg.results.length > 0 && (
                  <div className="mt-3 space-y-2">
                    {msg.results.map((r) => {
                      const Icon = SOURCE_ICONS[r.source_type] || MessageSquare;
                      const color = SOURCE_COLORS[r.source_type] || "text-surface-400";
                      return (
                        <div
                          key={r.id}
                          className="flex items-start gap-3 p-2 rounded-lg bg-surface-800/50 border border-surface-700/30"
                        >
                          <div className="flex-shrink-0 mt-0.5">
                            <Icon className={`w-3.5 h-3.5 ${color}`} />
                          </div>
                          <div className="flex-1 min-w-0">
                            <p className="text-xs text-surface-300 leading-relaxed">{r.content}</p>
                            <div className="flex items-center gap-2 mt-1">
                              <span className="text-[10px] font-mono text-surface-500 bg-surface-800 px-1.5 py-0.5 rounded">
                                {r.source_type}
                              </span>
                              <span className="text-[10px] text-surface-500">
                                {(r.similarity * 100).toFixed(0)}% match
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </motion.div>
          ))}

          {loading && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="flex justify-start"
            >
              <div className="glass-panel p-4 rounded-xl">
                <div className="flex items-center gap-2">
                  <Loader2 className="w-4 h-4 text-brand-400 animate-spin" />
                  <span className="text-sm text-surface-400">Searching...</span>
                </div>
              </div>
            </motion.div>
          )}

          {messages.length === 1 && (
            <div className="mt-4">
              <p className="text-xs text-surface-500 mb-3">Try asking:</p>
              <div className="flex flex-wrap gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    onClick={() => handleSubmit(s)}
                    className="text-xs text-surface-400 bg-surface-800/50 border border-surface-700/30 hover:border-brand-600/40 hover:text-brand-300 px-3 py-1.5 rounded-lg transition-colors"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        <div className="flex-shrink-0 mt-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSubmit(input);
            }}
            className="flex items-center gap-3 glass-panel p-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about properties, suburbs, or market trends..."
              className="flex-1 bg-transparent text-sm text-surface-100 placeholder-surface-500 outline-none px-2"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="w-9 h-9 rounded-lg bg-brand-600 hover:bg-brand-500 disabled:bg-surface-700 disabled:text-surface-500 flex items-center justify-center transition-colors"
            >
              <Send className="w-4 h-4 text-white" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
