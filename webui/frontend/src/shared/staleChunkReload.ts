const RELOAD_GUARD_KEY = "cf-webui-chunk-reload-at";
const RELOAD_COOLDOWN_MS = 15_000;
const STALE_CHUNK_ERROR_PATTERN =
  /Failed to fetch dynamically imported module|Failed to load module script|error loading dynamically imported module|Importing a module script failed|Loading chunk [\w-]+ failed|Unable to preload CSS/i;

/** 识别浏览器或 Vite 在异步 chunk 加载失败时抛出的错误。 */
export function isStaleChunkError(error: unknown): boolean {
  const message =
    error instanceof Error
      ? error.message
      : typeof error === "string"
        ? error
        : typeof error === "object" &&
            error !== null &&
            "message" in error &&
            typeof (error as { message?: unknown }).message === "string"
          ? (error as { message: string }).message
          : "";
  return STALE_CHUNK_ERROR_PATTERN.test(message);
}

function reloadOnceForStaleChunk(): boolean {
  const now = Date.now();
  try {
    const last = Number(window.sessionStorage.getItem(RELOAD_GUARD_KEY) ?? "0");
    if (Number.isFinite(last) && now - last < RELOAD_COOLDOWN_MS) {
      return false;
    }
    window.sessionStorage.setItem(RELOAD_GUARD_KEY, String(now));
  } catch {
    // 会话存储不可用时无法防止刷新循环，退回手动重载。
    return false;
  }
  window.location.reload();
  return true;
}

/** 仅在错误属于异步 chunk 加载失败时自动刷新一次；冷却期内或普通错误返回 false。 */
export function recoverFromStaleChunkError(error: unknown): boolean {
  if (!isStaleChunkError(error)) return false;
  return reloadOnceForStaleChunk();
}

/** 监听 Vite 预加载失败事件，覆盖未被错误边界直接包裹的懒加载资源。 */
export function installStaleChunkReloadHandler(): void {
  window.addEventListener("vite:preloadError", (event) => {
    if (reloadOnceForStaleChunk()) {
      event.preventDefault();
    }
  });
}
