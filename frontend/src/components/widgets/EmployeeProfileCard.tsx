import { BadgeCheck, Briefcase, CalendarDays, MapPin, UserRound, Users } from "lucide-react";
import { GlassCard } from "../liquid-glass/glass-card";
import type { EmployeeProfileDTO } from "../../types";
import { formatDate, initials } from "../../utils";

function Row({
  icon,
  label,
  children,
}: {
  icon: React.ReactNode;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3 py-3">
      <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent" aria-hidden="true">
        {icon}
      </span>
      <div className="min-w-0">
        <dt className="text-[11px] font-semibold tracking-wider text-muted uppercase">{label}</dt>
        <dd className="truncate text-sm font-medium text-ink">{children}</dd>
      </div>
    </div>
  );
}

export function EmployeeProfileCard({ profile }: { profile: EmployeeProfileDTO }) {
  return (
    <GlassCard role="region" aria-label="Employee profile" className="overflow-hidden">
      <div className="flex items-center gap-4 border-b border-border px-5 py-5">
        <span
          aria-hidden="true"
          className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-accent text-base font-semibold text-accent-ink"
        >
          {initials(profile.full_name)}
        </span>
        <div className="min-w-0">
          <h3 className="truncate text-base font-semibold text-ink">{profile.full_name}</h3>
          <p className="truncate text-sm text-ink-soft">{profile.designation}</p>
        </div>
        <span className="tabular ml-auto hidden rounded-full border border-border bg-paper px-2.5 py-1 font-mono text-xs text-muted sm:inline-flex">
          {profile.employee_code}
        </span>
      </div>
      <dl className="grid grid-cols-1 gap-x-6 px-5 sm:grid-cols-2 [&>*]:border-b [&>*]:border-border/60 [&>*:nth-last-child(-n+2)]:border-b-0">
        <Row icon={<BadgeCheck size={16} />} label="Employee ID">
          <span className="tabular font-mono text-[13px]">{profile.employee_code}</span>
        </Row>
        <Row icon={<Briefcase size={16} />} label="Department">
          {profile.department}
        </Row>
        <Row icon={<Users size={16} />} label="Manager">
          {profile.manager_name ?? "No manager recorded"}
        </Row>
        <Row icon={<CalendarDays size={16} />} label="Joining date">
          {formatDate(profile.joining_date)}
        </Row>
        <Row icon={<MapPin size={16} />} label="Work location">
          {profile.work_location}
        </Row>
        <Row icon={<UserRound size={16} />} label="Designation">
          {profile.designation}
        </Row>
      </dl>
    </GlassCard>
  );
}
