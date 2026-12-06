import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { LeaveBalanceDTO, LeaveHistoryDTO } from "../../types";
import { PROFILE } from "../../test/fixtures";
import { EmployeeProfileCard } from "./EmployeeProfileCard";
import { LeaveBalanceWidget } from "./LeaveBalanceWidget";
import { LeaveHistoryWidget } from "./LeaveHistoryWidget";
import { WidgetRenderer } from "./WidgetRenderer";

describe("EmployeeProfileCard", () => {
  it("renders every profile field from the payload", () => {
    render(<EmployeeProfileCard profile={PROFILE} />);
    expect(screen.getByText("Priya Sharma")).toBeInTheDocument();
    expect(screen.getAllByText("ACM-002").length).toBeGreaterThan(0);
    expect(screen.getByText("Engineering")).toBeInTheDocument();
    expect(screen.getByText("Aarav Mehta")).toBeInTheDocument();
    expect(screen.getByText("11 Jan 2021")).toBeInTheDocument();
    expect(screen.getByText("Bengaluru")).toBeInTheDocument();
  });

  it("handles a missing manager", () => {
    render(<EmployeeProfileCard profile={{ ...PROFILE, manager_name: null }} />);
    expect(screen.getByText("No manager recorded")).toBeInTheDocument();
  });
});

const BALANCE: LeaveBalanceDTO = {
  leave_year: 2026,
  record_count: 2,
  total_remaining_days: 9,
  items: [
    { leave_type_code: "SICK", leave_type_name: "Sick Leave", leave_year: 2026, annual_quota_days: 12, used_days: 3, remaining_days: 9 },
    { leave_type_code: "ANNUAL", leave_type_name: "Annual Leave", leave_year: 2026, annual_quota_days: 20, used_days: 20, remaining_days: 0 },
  ],
};

describe("LeaveBalanceWidget", () => {
  it("renders quota, used, remaining and total with numbers visible", () => {
    render(<LeaveBalanceWidget balance={BALANCE} />);
    expect(screen.getByText("Sick Leave")).toBeInTheDocument();
    expect(screen.getByTestId("remaining-SICK")).toHaveTextContent("9");
    expect(screen.getByText("3 used of 12 days")).toBeInTheDocument();
    expect(screen.getByTestId("total-remaining")).toHaveTextContent("9");
  });

  it("renders a genuine zero balance as zero (not missing)", () => {
    render(<LeaveBalanceWidget balance={BALANCE} />);
    expect(screen.getByTestId("remaining-ANNUAL")).toHaveTextContent("0");
    expect(screen.getByText("none left")).toBeInTheDocument();
  });

  it("renders the no-records state distinctly", () => {
    render(<LeaveBalanceWidget balance={{ leave_year: 2026, items: [], total_remaining_days: 0, record_count: 0 }} />);
    expect(screen.getByText(/No leave balance records/)).toBeInTheDocument();
  });
});

const HISTORY: LeaveHistoryDTO = {
  items: [
    { leave_type_code: "ANNUAL", leave_type_name: "Annual Leave", start_date: "2026-11-16", end_date: "2026-11-20", days: 5, status: "APPROVED" },
    { leave_type_code: "ANNUAL", leave_type_name: "Annual Leave", start_date: "2026-12-21", end_date: "2026-12-23", days: 3, status: "PENDING" },
    { leave_type_code: "CASUAL", leave_type_name: "Casual Leave", start_date: "2026-09-04", end_date: "2026-09-04", days: 1, status: "REJECTED" },
    { leave_type_code: "SICK", leave_type_name: "Sick Leave", start_date: "2026-02-11", end_date: "2026-02-12", days: 2, status: "CANCELLED" },
  ],
};

describe("LeaveHistoryWidget", () => {
  it("renders rows with dates, days, and distinct status indicators", () => {
    render(<LeaveHistoryWidget history={HISTORY} />);
    expect(screen.getByText(/16 Nov 2026/)).toBeInTheDocument();
    expect(screen.getByTestId("status-APPROVED")).toHaveTextContent("Approved");
    expect(screen.getByTestId("status-PENDING")).toHaveTextContent("Pending");
    expect(screen.getByTestId("status-REJECTED")).toHaveTextContent("Rejected");
    expect(screen.getByTestId("status-CANCELLED")).toHaveTextContent("Cancelled");
  });

  it("renders empty history gracefully", () => {
    render(<LeaveHistoryWidget history={{ items: [] }} />);
    expect(screen.getByText("You have no recorded leave requests.")).toBeInTheDocument();
  });
});

describe("WidgetRenderer", () => {
  it("renders nothing for NONE and a safe fallback for mismatched payloads", () => {
    const { rerender } = render(<WidgetRenderer widgetType="NONE" payload={null} />);
    expect(screen.queryByTestId("widget-error")).not.toBeInTheDocument();
    rerender(<WidgetRenderer widgetType="PROFILE" payload={BALANCE} />);
    expect(screen.getByTestId("widget-error")).toBeInTheDocument();
  });
});
