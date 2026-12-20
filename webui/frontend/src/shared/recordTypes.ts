export function recordTypeClass(type: string): string {
  const key = type.toLowerCase();
  if (key === "a") return "type-a";
  if (key === "aaaa") return "type-aaaa";
  if (key === "cname") return "type-cname";
  if (key === "txt") return "type-txt";
  if (key === "mx") return "type-mx";
  return "type-other";
}
