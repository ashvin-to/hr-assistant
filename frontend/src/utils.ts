import type { PointerEvent as ReactPointerEvent } from "react";

/**
 * Liquid Glass specular tracking: records the pointer position on the
 * element as CSS variables consumed by the .liquid-glass::before sheen.
 */
export function liquidPointerMove(event: ReactPointerEvent<HTMLElement>): void {
  const rect = event.currentTarget.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0) return;
  const x = ((event.clientX - rect.left) / rect.width) * 100;
  const y = ((event.clientY - rect.top) / rect.height) * 100;
  event.currentTarget.style.setProperty("--mx", `${x.toFixed(1)}%`);
  event.currentTarget.style.setProperty("--my", `${y.toFixed(1)}%`);
  event.currentTarget.style.setProperty("--specular", "1");
}

export function liquidPointerLeave(event: ReactPointerEvent<HTMLElement>): void {
  event.currentTarget.style.setProperty("--specular", "0");
}

/**
 * Force every liquid-glass surface to re-measure/repaint its backdrop
 * snapshot (the library's own `glass-measure` host event). Call after
 * changes the surfaces cannot observe themselves — menus opening/closing,
 * theme toggles, route changes — or their cached backdrop keeps showing
 * captured colours/text from the previous scene for a moment.
 */
export function refreshGlassSurfaces(): void {
  document
    .querySelectorAll("[data-glass-host]")
    .forEach((el) => el.dispatchEvent(new Event("glass-measure")));
}

export function formatDate(isoDate: string): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return isoDate;
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function initials(fullName: string): string {
  return fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function greeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function percentUsed(used: number, quota: number): number {
  if (quota <= 0) return 0;
  return Math.min(100, Math.max(0, Math.round((used / quota) * 100)));
}
