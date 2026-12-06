import { useCallback, useLayoutEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type FocusEvent as ReactFocusEvent } from "react";

export interface HoverPillRect {
  x: number;
  y: number;
  w: number;
  h: number;
  visible: boolean;
}

/**
 * Travelling highlight pill for a row/grid of momentary actions (quick
 * actions): pointing at (or focusing) an item slides a glass pill behind it
 * with a spring; leaving fades it in place. Items opt in with
 * `data-action="<key>"` inside the container returned by `containerRef`.
 */
export function useHoverPill<T extends string>() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [hovered, setHovered] = useState<T | null>(null);
  const [rect, setRect] = useState<HoverPillRect | null>(null);

  const measure = useCallback(() => {
    if (!hovered) {
      setRect((prev) => (prev && prev.visible ? { ...prev, visible: false } : prev));
      return;
    }
    const el = containerRef.current?.querySelector<HTMLElement>(`[data-action="${hovered}"]`);
    if (!el) {
      setRect((prev) => (prev && prev.visible ? { ...prev, visible: false } : prev));
      return;
    }
    const next: HoverPillRect = { x: el.offsetLeft, y: el.offsetTop, w: el.offsetWidth, h: el.offsetHeight, visible: true };
    setRect((prev) =>
      prev && prev.x === next.x && prev.y === next.y && prev.w === next.w && prev.h === next.h && prev.visible === next.visible
        ? prev
        : next,
    );
  }, [hovered]);

  useLayoutEffect(() => {
    measure();
  }, [measure]);

  useLayoutEffect(() => {
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [measure]);

  const resolve = (target: EventTarget | null): T | undefined => {
    const el = (target as Element | null)?.closest?.<HTMLElement>("[data-action]");
    return el?.dataset.action as T | undefined;
  };

  const handlePointerOver = (e: ReactPointerEvent) => {
    const next = resolve(e.target);
    if (next) setHovered((prev) => (prev === next ? prev : next));
  };

  const handleFocus = (e: ReactFocusEvent) => {
    const next = resolve(e.target);
    if (next) setHovered((prev) => (prev === next ? prev : next));
  };

  const handlePointerLeave = () => setHovered(null);

  const pillStyle = rect
    ? {
        transform: `translate(${rect.x}px, ${rect.y}px)`,
        width: rect.w,
        height: rect.h,
        opacity: rect.visible ? 1 : 0,
      }
    : { opacity: 0 };

  return { containerRef, hovered, pillStyle, handlePointerOver, handleFocus, handlePointerLeave };
}
