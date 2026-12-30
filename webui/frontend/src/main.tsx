import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import ErrorBoundary from "./components/ErrorBoundary";
import { ApiError } from "./api/client";
import { installStaleChunkReloadHandler } from "./shared/staleChunkReload";
import "./styles/index.css";

// 将 #/ 形式的链接转换为路径路由：/advanced/history#/advanced/transfer -> /advanced/transfer
const hashRoute = window.location.hash;
if (hashRoute.startsWith("#/")) {
  window.history.replaceState(null, "", hashRoute.slice(1));
}

installStaleChunkReloadHandler();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failureCount, error) => {
        if (
          error instanceof ApiError &&
          error.status >= 400 &&
          error.status < 500
        ) {
          return false;
        }
        return failureCount < 1;
      },
      refetchOnWindowFocus: false,
      staleTime: 15_000,
    },
  },
});

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </ErrorBoundary>
  </React.StrictMode>,
);
