import { QueryCache, QueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { errorMessage } from "./utils";

/**
 * The application's QueryClient, and where a failed request is announced.
 *
 * A query is announced once, here, after react-query has finished retrying.
 * apiFetch used to toast inside the request, so every attempt toasted: each
 * query retries twice, so one failure raised three identical toasts, and the
 * dashboard's two queries raised six while the backend was down. The same
 * message from queries failing together is now one toast, keyed by its text.
 *
 * Mutations are not announced here. Both pages that mutate report their own
 * errors — the recommender inline, the API-keys page in its own toast — and
 * with apiFetch toasting as well, each failure was reported twice. So was the
 * admin page's pipeline trigger, which calls apiFetch directly.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        const message = errorMessage(error, "Request failed");
        toast.error(message, { id: message });
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 5 * 60 * 1000,
        retry: 2,
        refetchOnWindowFocus: false,
      },
    },
  });
}
