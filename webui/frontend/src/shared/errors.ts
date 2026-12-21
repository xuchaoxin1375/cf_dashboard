import { ApiError } from "../api/client";

/** 把请求异常转成面向用户的中文提示；ApiError 保留服务端返回的 detail。 */
export function apiErrorText(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof TypeError) {
    return "无法连接服务，请确认 WebUI 正在运行（可能已停止或重启）";
  }
  if (error instanceof DOMException && error.name === "AbortError") {
    return "请求已取消";
  }
  const message = error instanceof Error ? error.message : String(error);
  return /failed to fetch|networkerror|load failed/i.test(message)
    ? "无法连接服务，请确认 WebUI 正在运行（可能已停止或重启）"
    : message;
}
