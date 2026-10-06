import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Key,
  Plus,
  Trash2,
  Copy,
  Check,
  Loader2,
  AlertCircle,
} from "lucide-react";
import toast from "react-hot-toast";
import { auth } from "@/lib/api";
import type { ApiKey, ApiKeyCreated } from "@/types/auth";
import { errorMessage } from "@/lib/utils";

export default function ApiKeys() {
  const queryClient = useQueryClient();
  const [showNewKey, setShowNewKey] = useState<ApiKeyCreated | null>(null);
  const [newKeyName, setNewKeyName] = useState("");
  const [copied, setCopied] = useState(false);

  const { data: keys, isLoading } = useQuery({
    queryKey: ["api-keys"],
    queryFn: () => auth.listApiKeys(),
  });

  const createMutation = useMutation({
    mutationFn: (name: string) => auth.createApiKey(name),
    onSuccess: (key) => {
      setShowNewKey(key);
      setNewKeyName("");
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
    onError: (err: unknown) => toast.error(errorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: (keyId: string) => auth.deleteApiKey(keyId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
      toast.success("API key deleted");
    },
    onError: (err: unknown) => toast.error(errorMessage(err)),
  });

  const copyToClipboard = async (text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-white">API Keys</h1>
          <p className="text-surface-400 text-sm mt-1">
            Manage API keys for programmatic access
          </p>
        </div>
        <button
          onClick={() => document.getElementById("new-key-input")?.focus()}
          className="flex items-center gap-2 px-4 py-2 bg-brand-600 hover:bg-brand-500 text-white rounded-lg text-sm font-medium transition-colors"
        >
          <Plus className="w-4 h-4" />
          New Key
        </button>
      </div>

      {showNewKey && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-brand-900/30 border border-brand-700/50 rounded-xl p-4 mb-6"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-brand-400 mt-0.5 flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-brand-300 mb-1">
                Key created — copy it now. You won't see it again.
              </p>
              <div className="flex items-center gap-2">
                <code className="flex-1 bg-surface-900 text-surface-200 px-3 py-2 rounded text-sm font-mono truncate">
                  {showNewKey.raw_key}
                </code>
                <button
                  onClick={() => copyToClipboard(showNewKey.raw_key)}
                  className="p-2 bg-surface-800 hover:bg-surface-700 rounded-lg transition-colors"
                >
                  {copied ? (
                    <Check className="w-4 h-4 text-green-400" />
                  ) : (
                    <Copy className="w-4 h-4 text-surface-400" />
                  )}
                </button>
              </div>
            </div>
            <button
              onClick={() => setShowNewKey(null)}
              className="text-surface-400 hover:text-surface-300"
            >
              &times;
            </button>
          </div>
        </motion.div>
      )}

      <div className="bg-surface-900 rounded-xl border border-surface-700/50 p-4">
        <div className="flex items-center gap-3 mb-4">
          <input
            id="new-key-input"
            type="text"
            value={newKeyName}
            onChange={(e) => setNewKeyName(e.target.value)}
            placeholder="e.g. Development, CI/CD"
            className="flex-1 bg-surface-800 border border-surface-700 rounded-lg px-4 py-2 text-sm text-white placeholder-surface-500 focus:outline-none focus:ring-2 focus:ring-brand-500/50 focus:border-brand-500"
            onKeyDown={(e) => {
              if (e.key === "Enter" && newKeyName.trim()) {
                createMutation.mutate(newKeyName.trim());
              }
            }}
          />
          <button
            onClick={() => newKeyName.trim() && createMutation.mutate(newKeyName.trim())}
            disabled={!newKeyName.trim() || createMutation.isPending}
            className="px-4 py-2 bg-brand-600 hover:bg-brand-500 disabled:opacity-50 text-white rounded-lg text-sm font-medium transition-colors flex items-center gap-2"
          >
            {createMutation.isPending ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Plus className="w-4 h-4" />
            )}
            Create
          </button>
        </div>

        {isLoading ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="w-6 h-6 animate-spin text-surface-400" />
          </div>
        ) : keys && keys.length > 0 ? (
          <div className="space-y-2">
            {keys.map((key: ApiKey) => (
              <div
                key={key.id}
                className="flex items-center justify-between px-4 py-3 bg-surface-800/50 rounded-lg border border-surface-700/30"
              >
                <div className="flex items-center gap-3">
                  <Key className="w-4 h-4 text-surface-400" />
                  <div>
                    <p className="text-sm font-medium text-surface-200">
                      {key.name}
                    </p>
                    <p className="text-xs text-surface-500 font-mono">
                      {key.key_prefix}...
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => deleteMutation.mutate(key.id)}
                  disabled={deleteMutation.isPending}
                  className="p-2 text-surface-400 hover:text-red-400 hover:bg-red-400/10 rounded-lg transition-colors"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <div className="text-center py-8 text-surface-500 text-sm">
            No API keys yet. Create one above.
          </div>
        )}
      </div>
    </div>
  );
}
