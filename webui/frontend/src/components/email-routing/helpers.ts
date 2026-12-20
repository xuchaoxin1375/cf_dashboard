export function sameEmail(left: string, right: string): boolean {
  return left.trim().toLowerCase() === right.trim().toLowerCase();
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
