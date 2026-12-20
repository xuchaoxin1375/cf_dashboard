export function formatElapsed(ms: number): string {
  if (!ms) return "0 秒";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} 秒` : `${ms} 毫秒`;
}
