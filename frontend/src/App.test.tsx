import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { ApiError } from "./api";
import { WidgetPage } from "./components/WidgetPage";
import { chatResponse, fail, installFetchStub, ok, PROFILE, standardRoutes } from "./test/fixtures";
import type { ChatResponse } from "./types";

function routeChatByMessage(): (url: string, init: RequestInit) => Response {
  return (_url, init) => {
    const body = JSON.parse(String(init.body ?? "{}")) as { message?: string };
    const message = body.message ?? "";
    if (/history|recent/i.test(message)) {
      return ok({
        ...chatResponse(),
        intent: "LEAVE_HISTORY",
        message: "Your latest leave requests",
        widget_type: "LEAVE_HISTORY",
        widget_payload: {
          items: [
            { leave_type_code: "ANNUAL", leave_type_name: "Annual Leave", start_date: "2026-11-16", end_date: "2026-11-20", days: 5, status: "APPROVED" },
          ],
        },
      } satisfies ChatResponse);
    }
    if (/casual leave policy/i.test(message)) {
      return ok({ ...chatResponse(), intent: "LEAVE_POLICY", message: "Casual leave: up to 8 days.", widget_type: "NONE", widget_payload: null });
    }
    return ok(chatResponse());
  };
}

beforeEach(() => {
  localStorage.clear();
});

async function signOutViaUserMenu(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: /user menu/i }));
  // In jsdom the menu's opening spring never advances (no frame clock), so
  // items stay visibility-hidden; query them hidden:true (click still fires).
  const item = await screen.findByRole("menuitem", { name: /sign out/i, hidden: true });
  await user.click(item);
}

describe("authentication flow", () => {
  it("shows the login screen when unauthenticated", async () => {
    installFetchStub({
      "/auth/me": () => fail(401, "Not authenticated"),
      "/auth/login": () => ok(PROFILE),
      "/chat": routeChatByMessage(),
    });
    render(<App />);
    expect(await screen.findByRole("heading", { name: /sign in to the employee portal/i })).toBeInTheDocument();
  });

  it("shows invalid-credentials feedback on failed login", async () => {
    installFetchStub({
      "/auth/me": () => fail(401, "Not authenticated"),
      "/auth/login": () => fail(401, "Invalid credentials"),
    });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: /sign in/i });
    await user.type(screen.getByLabelText(/email/i), "priya.sharma@acme.example");
    await user.type(screen.getByLabelText(/^password$/i), "wrong-password");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/invalid email or password/i);
  });

  it("restores the session on startup and lands on Home", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    render(<App />);
    expect(await screen.findByRole("button", { name: /HR Assistant chat/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /HR Assistant chat/i })).toBeInTheDocument();
    // Home data comes from chat API widgets (balance + history).
    expect(await screen.findByTestId("total-remaining")).toHaveTextContent("9");
  });

  it("logs out back to the login screen", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("button", { name: /HR Assistant chat/i });
    await signOutViaUserMenu(user);
    expect(await screen.findByRole("heading", { name: /sign in to the employee portal/i })).toBeInTheDocument();
  });
});

describe("user menu positioning", () => {
  it("opens a width-constrained menu centred under its trigger", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    render(<App />);
    const trigger = await screen.findByRole("button", { name: /user menu/i });
    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const menu = await screen.findByRole("menu", { hidden: true });
    expect(menu.className).toContain("w-[min(15rem,calc(100vw-2rem))]");
    expect(menu.className).toContain("max-w-[calc(100vw-2rem)]");
  });
});

describe("HR Assistant chat", () => {
  async function openAssistant(user: ReturnType<typeof userEvent.setup>) {
    render(<App />);
    await screen.findByRole("button", { name: /HR Assistant chat/i });
    await user.click(screen.getByRole("button", { name: /HR Assistant chat/i }));
    return screen.getByLabelText(/message the hr assistant/i);
  }

  it("submits a typed message and renders the balance widget from the payload", async () => {
    const routes = standardRoutes(routeChatByMessage());
    const fetchMock = installFetchStub(routes);
    const user = userEvent.setup();
    const input = await openAssistant(user);
    await user.type(input, "What is my sick leave balance?");
    await user.keyboard("{Enter}");
    // Home (behind the bubble panel) also shows a Sick Leave balance row.
    await waitFor(() => expect(screen.getAllByTestId("remaining-SICK").length).toBeGreaterThan(0));
    expect(screen.getAllByTestId("remaining-SICK")[0]).toHaveTextContent("9");
    const chatInit = fetchMock.mock.calls.map((c) => c[1] as RequestInit).find((i) => String(i?.body ?? "").includes("sick leave balance"));
    expect(chatInit).toBeTruthy();
  });

  it("quick-action chip sends exactly its label through the same chat flow", async () => {
    const fetchMock = installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    await openAssistant(user);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "My leave history" }));
    await waitFor(() => expect(screen.getAllByText("Annual Leave").length).toBeGreaterThan(0));
    const bodies = fetchMock.mock.calls
      .map((c) => c[1] as RequestInit | undefined)
      .filter((i) => i?.body && String(i.body).includes("leave history"))
      .map((i) => JSON.parse(String(i?.body)) as { message: string });
    expect(bodies.some((b) => b.message === "My leave history")).toBe(true);
  });

  it("slides the hover pill across quick actions on hover", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    await openAssistant(user);
    const pill = screen.getByTestId("hover-pill");
    expect(pill.style.opacity).toBe("0");
    const chip = within(screen.getByRole("dialog")).getByRole("button", { name: "My leave history" });
    await user.hover(chip);
    await waitFor(() => expect(pill.style.opacity).toBe("1"));
    await user.unhover(chip);
    await waitFor(() => expect(pill.style.opacity).toBe("0"));
  });

  it("shows a retryable error for malformed widget payloads (no invented widget)", async () => {
    const byMessage = routeChatByMessage();
    installFetchStub(
      standardRoutes((url, init) => {
        const body = JSON.parse(String(init.body ?? "{}")) as { message?: string };
        return body.message === "balance please"
          ? ok({ ...chatResponse(), widget_payload: { full_name: 42 } })
          : byMessage(url, init);
      }),
    );
    const user = userEvent.setup();
    const input = await openAssistant(user);
    await user.type(input, "balance please");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
    expect(screen.queryByTestId("widget-error")).not.toBeInTheDocument();
  });

  it("shows rate-limit feedback on 429", async () => {
    const byMessage = routeChatByMessage();
    installFetchStub(
      standardRoutes((url, init) => {
        const body = JSON.parse(String(init.body ?? "{}")) as { message?: string };
        return body.message === "hello" ? fail(429, "Too many requests") : byMessage(url, init);
      }),
    );
    const user = userEvent.setup();
    const input = await openAssistant(user);
    await user.type(input, "hello");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(/too quickly|wait a moment/i);
  });

  it("redirects to login when the session expires mid-chat (401)", async () => {
    const byMessage = routeChatByMessage();
    installFetchStub(
      standardRoutes((url, init) => {
        const body = JSON.parse(String(init.body ?? "{}")) as { message?: string };
        // Home loads fine; the session expires only on the typed chat request.
        return body.message === "Show my profile" ? fail(401, "Not authenticated") : byMessage(url, init);
      }),
    );
    const user = userEvent.setup();
    const input = await openAssistant(user);
    await user.type(input, "Show my profile");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("heading", { name: /sign in to the employee portal/i })).toBeInTheDocument();
  });
});

describe("persistent assistant bubble", () => {
  it("keeps the conversation when navigating away and back", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("button", { name: /HR Assistant chat/i });

    // Open via the floating bubble (visible on Home), ask something.
    await user.click(screen.getByRole("button", { name: /HR Assistant chat/i }));
    const input = await screen.findByLabelText(/message the hr assistant/i);
    await user.type(input, "Show my profile");
    await user.keyboard("{Enter}");
    await waitFor(() => expect(screen.getAllByText("Show my profile").length).toBeGreaterThan(1));

    // Close the bubble, navigate to Leave Balance, reopen — history intact.
    await user.click(screen.getByRole("button", { name: /close assistant/i }));
    await user.click(screen.getByRole("radio", { name: /^Leave Balance$/ }));
    await user.click(screen.getByRole("button", { name: /HR Assistant chat/i }));
    expect(screen.getByRole("dialog")).not.toHaveClass("invisible");
    expect(screen.getAllByText("Show my profile").length).toBeGreaterThan(1);
  });

  it("data pages reuse the cached balance response instead of refiring chat", async () => {
    const fetchMock = installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    render(<App />);
    await screen.findByTestId("total-remaining"); // Home balance loaded (1 call)

    await user.click(screen.getByRole("radio", { name: /^Leave Balance$/ }));
    // The Leave Balance page heading appears once the page mounts.
    await waitFor(() => expect(screen.getAllByRole("heading", { name: "Leave Balance" }).length).toBe(1));
    await waitFor(() => expect(screen.getAllByTestId("remaining-SICK").length).toBeGreaterThan(0));

    const balanceCalls = fetchMock.mock.calls.filter((c) =>
      String((c[1] as RequestInit | undefined)?.body ?? "").includes("What is my leave balance?"),
    );
    expect(balanceCalls).toHaveLength(1);
  });

  it("data pages show specific rate-limit feedback instead of a generic error", async () => {
    const ask = vi.fn(async () => {
      throw new ApiError(429, "Too many requests");
    });
    render(
      <WidgetPage
        title="Leave Balance"
        description="test"
        message="What is my leave balance?"
        expectedWidget="LEAVE_BALANCE"
        ask={ask}
        onUnauthorized={() => {}}
      />,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(/too quickly/i);
  });
});

describe("account switching and cache invalidation", () => {
  const SNEHA_PROFILE = { ...PROFILE, employee_code: "ACM-004", full_name: "Sneha Iyer" };

  it("clears cached data on logout so another account never sees it", async () => {
    let current = PROFILE;
    installFetchStub({
      "/auth/me": () => fail(401, "Not authenticated"),
      "/auth/login": (_url, init) => {
        const body = JSON.parse(String(init.body ?? "{}")) as { email?: string };
        current = String(body.email ?? "").startsWith("sneha") ? SNEHA_PROFILE : PROFILE;
        return ok(current);
      },
      "/auth/logout": () => new Response(null, { status: 204 }),
      "/chat": (_url, init) => {
        const body = JSON.parse(String(init.body ?? "{}")) as { message?: string };
        if (/history/i.test(String(body.message))) {
          return ok({
            ...chatResponse(),
            intent: "LEAVE_HISTORY",
            widget_type: "LEAVE_HISTORY",
            widget_payload: { items: [] },
          });
        }
        if (current.employee_code === "ACM-004") {
          return ok({
            ...chatResponse(),
            widget_payload: {
              leave_year: 2026,
              record_count: 1,
              total_remaining_days: 0,
              items: [
                { leave_type_code: "ANNUAL", leave_type_name: "Annual Leave", leave_year: 2026, annual_quota_days: 20, used_days: 20, remaining_days: 0 },
              ],
            },
          });
        }
        return ok(chatResponse());
      },
    });
    const user = userEvent.setup();
    render(<App />);

    // Sign in as Priya (balance: Sick 9 remaining), then sign out.
    await screen.findByRole("heading", { name: /sign in to the employee portal/i });
    await user.type(screen.getByLabelText(/email/i), "priya.sharma@acme.example");
    await user.type(screen.getByLabelText(/^password$/i), "demo-password-2026");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByTestId("total-remaining")).toHaveTextContent("9");

    await signOutViaUserMenu(user);
    await screen.findByRole("heading", { name: /sign in to the employee portal/i });

    // Sign in as Sneha — her balance page must show HER data, not Priya's cache.
    await user.type(screen.getByLabelText(/email/i), "sneha.iyer@acme.example");
    await user.type(screen.getByLabelText(/^password$/i), "demo-password-2026");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByTestId("total-remaining")).toHaveTextContent("0");

    await user.click(screen.getByRole("radio", { name: /^Leave Balance$/ }));
    expect(await screen.findByTestId("remaining-ANNUAL")).toHaveTextContent("0");
    expect(screen.queryAllByTestId("remaining-SICK")).toHaveLength(0);
  });

  it("renders script-like user text inertly (no element injection)", async () => {
    const byMessage = routeChatByMessage();
    installFetchStub(
      standardRoutes((url, init) => {
        const body = JSON.parse(String(init.body ?? "{}")) as { message?: string };
        if (String(body.message).includes("<script>")) {
          return ok({ ...chatResponse(), success: false, intent: "UNKNOWN", widget_type: "NONE", widget_payload: null });
        }
        return byMessage(url, init);
      }),
    );
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("button", { name: /HR Assistant chat/i });
    await user.click(screen.getByRole("button", { name: /HR Assistant chat/i }));
    const input = await screen.findByLabelText(/message the hr assistant/i);
    await user.type(input, "<script>alert(1)</script>");
    await user.keyboard("{Enter}");
    await waitFor(() => expect(screen.getAllByText(/<script>alert\(1\)<\/script>/).length).toBeGreaterThan(0));
    expect(document.body.querySelector("script")).toBeNull();
  });
});

describe("navbar tab hover preview", () => {
  it("moves the selected tab on hover and restores it on leave", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("button", { name: /HR Assistant chat/i });

    const homeTab = screen.getByRole("radio", { name: /^Home$/ });
    const balanceTab = screen.getByRole("radio", { name: /^Leave Balance$/ });
    expect(homeTab).toHaveAttribute("aria-checked", "true");

    await user.hover(balanceTab);
    await waitFor(() => expect(balanceTab).toHaveAttribute("aria-checked", "true"));

    await user.unhover(balanceTab);
    await waitFor(() => expect(homeTab).toHaveAttribute("aria-checked", "true"));
  });
});

describe("responsive navigation", () => {
  it("opens the mobile navigation drawer from the header button", async () => {
    installFetchStub(standardRoutes(routeChatByMessage()));
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("button", { name: /HR Assistant chat/i });
    await user.click(screen.getByRole("button", { name: /open navigation/i }));
    expect(screen.getByTestId("mobile-nav")).toBeInTheDocument();
    expect(screen.getByTestId("mobile-nav").className).toContain("w-[min(15rem,calc(100vw-2rem))]");
    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /close navigation/i }).length).toBeGreaterThan(0),
    );
  });
});
