import type { PointerEvent as ReactPointerEvent } from "react";
import { describe, expect, it } from "vitest";
import { liquidPointerLeave, liquidPointerMove } from "./utils";

function fakeElement() {
  const props = new Map<string, string>();
  const el = {
    style: {
      setProperty: (key: string, value: string) => {
        props.set(key, value);
      },
    },
    getBoundingClientRect: () => ({ width: 200, height: 100, left: 10, top: 20 }),
  };
  return { el, props };
}

describe("liquid pointer tracking", () => {
  it("sets specular position CSS variables from the pointer", () => {
    const { el, props } = fakeElement();
    const event = { currentTarget: el, clientX: 110, clientY: 70 } as unknown as ReactPointerEvent<HTMLElement>;
    liquidPointerMove(event);
    expect(props.get("--mx")).toBe("50.0%");
    expect(props.get("--my")).toBe("50.0%");
    expect(props.get("--specular")).toBe("1");

    liquidPointerLeave(event);
    expect(props.get("--specular")).toBe("0");
  });

  it("is a no-op for zero-sized elements", () => {
    const props = new Map<string, string>();
    const el = {
      style: { setProperty: (k: string, v: string) => props.set(k, v) },
      getBoundingClientRect: () => ({ width: 0, height: 0, left: 0, top: 0 }),
    };
    const event = { currentTarget: el, clientX: 5, clientY: 5 } as unknown as ReactPointerEvent<HTMLElement>;
    liquidPointerMove(event);
    expect(props.size).toBe(0);
  });
});
