import { useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDownLeft,
  ArrowUpRight,
  CalendarDays,
  ChevronDown,
  CircleCheck,
  CircleDollarSign,
  Clock3,
  FileWarning,
  Mail,
  MoreHorizontal,
  Sparkles,
  Zap,
  RefreshCw,
  ArrowRight,
  Plug,
  Info,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useInvoiceGuard } from "./store";
import { ExportButton, FilterSelect, InvoiceTable, PageHeading, exportCsv } from "./shared";
import {
  barWidth,
  currencyNote,
  currencyOf,
  customerCount,
  mixedCurrencies,
  money,
  sentCount,
  timestampLabel,
  totalMoney,
} from "./logic";
const chartData = [
  { month: "Jun", current: 82000, previous: 64000 },
  { month: "Jul", current: 101000, previous: 76000 },
  { month: "Aug", current: 94000, previous: 73000 },
  { month: "Sep", current: 121000, previous: 92000 },
  { month: "Oct", current: 108000, previous: 87000 },
  { month: "Nov", current: 124580, previous: 102000 },
];
const monthData = [
  { month: "Nov 1", current: 146000, previous: 119000 },
  { month: "Nov 7", current: 130000, previous: 104000 },
  { month: "Nov 14", current: 141000, previous: 110000 },
  { month: "Nov 21", current: 132000, previous: 97000 },
  { month: "Nov 30", current: 124580, previous: 102000 },
];
export function OverviewPage() {
  const { data, identity, capabilities } = useInvoiceGuard();
  const [period, setPeriod] = useState("Last 6 months");
  const outstanding = data.invoices.filter(
    (i) => i.status === "Overdue" || i.status === "Due soon",
  );
  const overdue = data.invoices.filter((i) => i.status === "Overdue");
  const pending = data.drafts.filter((d) => d.status === "Pending").length;
  const firstInvoice = overdue[0] ?? outstanding[0] ?? data.invoices[0];
  const mainCurrency = firstInvoice ? currencyOf(firstInvoice) : "USD";
  const metrics = [
    {
      label: "Total Outstanding",
      value: totalMoney(outstanding, mainCurrency),
      icon: CircleDollarSign,
      tone: "blue",
      change: "12.8%",
      direction: "down",
      note: "vs. last month",
    },
    {
      label: "Overdue Invoices",
      value: String(overdue.length).padStart(2, "0"),
      icon: FileWarning,
      tone: "rose",
      change: "4 fewer",
      direction: "down",
      note: "vs. last month",
    },
    {
      label: "Pending Approvals",
      value: String(pending).padStart(2, "0"),
      icon: Clock3,
      tone: "amber",
      change: "Needs review",
      direction: "pending",
      note: "reminder drafts",
    },
    {
      label: "Reminders Sent",
      value: identity ? String(sentCount(data.emails)) : "248",
      icon: Mail,
      tone: "teal",
      change: "18.6%",
      direction: "up",
      note: "vs. last month",
    },
  ];
  const aged = (from: number, to: number) =>
    overdue.filter((i) => i.daysOverdue > from && i.daysOverdue <= to);
  const aging = [
    { label: "1–30 days", invoices: aged(-Infinity, 30), color: "var(--chart-blue)" },
    { label: "31–60 days", invoices: aged(30, 60), color: "var(--chart-teal)" },
    { label: "61–90 days", invoices: aged(60, 90), color: "var(--chart-amber)" },
    { label: "90+ days", invoices: aged(90, Infinity), color: "var(--chart-coral)" },
  ];
  // Amounts in different currencies cannot share a scale.
  const mixed = mixedCurrencies(outstanding);
  const sum = (invoices: typeof overdue) => invoices.reduce((total, i) => total + i.amount, 0);
  const barShare = (invoices: typeof overdue) =>
    mixed ? barWidth(invoices.length, overdue.length) : barWidth(sum(invoices), sum(outstanding));
  return (
    <>
      <PageHeading
        title="Overview"
        subtitle={
          identity
            ? `Receivables for ${identity.workspaceName}`
            : "Welcome back, Alex. Here’s your receivables at a glance."
        }
      >
        {!identity && (
          <Button
            variant="outline"
            size="sm"
            className="heading-date"
            onClick={() =>
              setPeriod((p) => (p === "Last 6 months" ? "This month" : "Last 6 months"))
            }
          >
            <CalendarDays />
            Nov 1 – Nov 30, 2026
            <ChevronDown />
          </Button>
        )}
        <ExportButton
          label="Export report"
          onClick={() =>
            exportCsv(
              data.invoices.map((i) => ({
                Invoice: i.reference ?? i.id,
                Customer: i.customer,
                Amount: i.amount,
                Currency: currencyOf(i),
                Status: i.status,
                "Due date": i.dueDate,
              })),
              "invoiceguard-report.csv",
            )
          }
        />
      </PageHeading>
      <div className="automation-band">
        <div className="flex min-w-0 items-center gap-3">
          <span className="automation-icon">
            <Sparkles size={18} />
          </span>
          <div>
            <p className="automation-title">
              {identity ? "Payment reminder reviews" : "Less chasing. More cash flow."}
            </p>
            <p className="automation-copy">
              <strong className="font-medium text-primary">{pending} payment reminders</strong>{" "}
              awaiting review.
            </p>
          </div>
        </div>
        <Button asChild variant="link" size="sm" className="shrink-0 text-[11px]">
          <Link to="/approvals">
            Review drafts
            <ArrowRight size={13} />
          </Link>
        </Button>
      </div>
      <div className="kpi-grid">
        {metrics.map((m) => (
          <div className="kpi-card" key={m.label}>
            <div className="kpi-title">
              <span>{m.label}</span>
              <span className={`kpi-icon tone-${m.tone}`}>
                <m.icon size={16} strokeWidth={1.6} />
              </span>
            </div>
            <p className="kpi-value">{m.value}</p>
            {(!identity || m.direction === "pending") && (
              <div className="kpi-footer">
                <span
                  className={`kpi-change ${m.direction === "pending" ? "text-warning" : "text-success"}`}
                >
                  {m.direction === "down" ? (
                    <ArrowDownLeft size={11} />
                  ) : m.direction === "up" ? (
                    <ArrowUpRight size={11} />
                  ) : (
                    <span className="h-1 w-1 rounded-full bg-warning" />
                  )}
                  {m.change}
                </span>
                <span>{m.note}</span>
              </div>
            )}
          </div>
        ))}
      </div>
      <div className={identity ? "dashboard-charts connected-charts" : "dashboard-charts"}>
        {!identity && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2 className="panel-title">Outstanding invoices</h2>
                <p className="panel-subtitle">Your outstanding balance over time</p>
              </div>
              <FilterSelect
                value={period}
                onChange={setPeriod}
                options={["Last 6 months", "This month"]}
                label="Chart period"
                className="h-7 w-[116px] text-[10px]"
              />
            </div>
            <div className="chart-summary">
              <strong>{totalMoney(outstanding, mainCurrency)}</strong>
              <span className="flex items-center gap-1 text-[10px] font-medium text-success">
                <ArrowDownLeft size={12} />
                12.8% <span className="font-normal text-muted-foreground">vs. last month</span>
              </span>
            </div>
            <div className="chart-legend">
              <span>
                <i className="legend-dot bg-primary" />
                Outstanding
              </span>
              <span>
                <i className="legend-dot bg-muted-foreground/40" />
                Previous period
              </span>
            </div>
            <div className="chart-frame">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={period === "This month" ? monthData : chartData}
                  margin={{ top: 15, right: 9, bottom: 0, left: 0 }}
                >
                  <defs>
                    <linearGradient id="invoice-area" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.16} />
                      <stop offset="100%" stopColor="var(--primary)" stopOpacity={0.01} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4" />
                  <XAxis dataKey="month" axisLine={false} tickLine={false} dy={8} tickMargin={3} />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    width={56}
                    domain={[0, 160000]}
                    ticks={[0, 40000, 80000, 120000, 160000]}
                    tickFormatter={(n) => (n === 0 ? "$0" : `$${n / 1000}k`)}
                  />
                  <Tooltip
                    content={({ active, payload, label }) =>
                      active && payload?.length ? (
                        <div className="chart-tooltip">
                          <strong>{label}</strong>
                          {payload.map((p) => (
                            <p key={String(p.dataKey)}>
                              {p.dataKey === "current" ? "Outstanding" : "Previous period"}:{" "}
                              {money(Number(p.value))}
                            </p>
                          ))}
                        </div>
                      ) : null
                    }
                  />
                  <Line
                    isAnimationActive={false}
                    dataKey="previous"
                    type="monotone"
                    stroke="var(--muted-foreground)"
                    strokeOpacity={0.35}
                    strokeDasharray="4 5"
                    dot={false}
                    strokeWidth={1.7}
                  />
                  <Area
                    isAnimationActive={false}
                    type="monotone"
                    dataKey="current"
                    stroke="var(--primary)"
                    strokeWidth={2.4}
                    fill="url(#invoice-area)"
                    activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </section>
        )}
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Invoice aging</h2>
              <p className="panel-subtitle">Outstanding by overdue period</p>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6 text-muted-foreground"
              title="View aging invoices"
              aria-label="View aging invoices"
              asChild
            >
              <Link to="/invoices" search={{ status: "Overdue" }}>
                <ArrowUpRight />
              </Link>
            </Button>
          </div>
          <div className="aging-content">
            {aging.map((a) => (
              <div className="aging-row" key={a.label}>
                <div className="aging-label">
                  <span>{a.label}</span>
                  <strong className="font-medium tabular-nums">
                    {totalMoney(a.invoices, mainCurrency)}
                  </strong>
                </div>
                <div className="aging-track">
                  <svg
                    viewBox="0 0 100 8"
                    preserveAspectRatio="none"
                    aria-label={`${a.label}: ${totalMoney(a.invoices, mainCurrency)}`}
                  >
                    <rect width={barShare(a.invoices)} height={8} rx={1} fill={a.color} />
                  </svg>
                </div>
              </div>
            ))}
            <p className="aging-footer">
              <Info size={11} />
              {overdue.length} overdue {overdue.length === 1 ? "invoice" : "invoices"} across{" "}
              {customerCount(overdue)} {customerCount(overdue) === 1 ? "customer" : "customers"}
              {mixed && ". Bars compare invoice counts."}
            </p>
          </div>
        </section>
      </div>
      <div className="dashboard-bottom">
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">
                Recent overdue invoices<span className="tab-count">{overdue.length}</span>
              </h2>
              <p className="panel-subtitle">Keep an eye on payments that need attention</p>
            </div>
            <Button asChild variant="link" className="h-auto p-0 text-[10px]">
              <Link to="/invoices" search={{ status: "Overdue" }}>
                View all
                <ArrowRight size={12} />
              </Link>
            </Button>
          </div>
          <InvoiceTable invoices={overdue.slice(0, 5)} compact />
          <div className="table-footer">
            <span>
              Showing {Math.min(5, overdue.length)} of {overdue.length} overdue invoices
            </span>
            <span>{currencyNote(overdue.length ? overdue : data.invoices)}</span>
          </div>
        </section>
        <section className="panel">
          <div className="panel-header">
            <h2 className="panel-title">{identity ? "Workspace activity" : "Agent activity"}</h2>
            {!identity && (
              <span className="flex items-center gap-1.5 text-[9px] text-muted-foreground">
                <span className="health-dot" />
                Demo
              </span>
            )}
          </div>
          <div className="activity-list">
            {data.audit.length === 0 && (
              <p className="p-4 text-xs text-muted-foreground">No workspace activity yet.</p>
            )}
            {data.audit.slice(0, 4).map((a, index) => {
              const Icon = [Sparkles, CircleCheck, Mail, RefreshCw][index] || Sparkles;
              return (
                <div className="activity-item" key={a.id}>
                  <span
                    className={`activity-icon tone-${["blue", "teal", "violet", "blue"][index]}`}
                  >
                    <Icon size={13} strokeWidth={1.8} />
                  </span>
                  <div>
                    <p>{a.action}</p>
                    <p className="text-[10px] text-muted-foreground">{a.resource}</p>
                    <time dateTime={a.timestamp}>{timestampLabel(a.timestamp)} UTC</time>
                  </div>
                </div>
              );
            })}
          </div>
          <div className="table-footer">
            <Button asChild variant="link" className="h-auto p-0 text-[10px]">
              <Link to="/audit-logs">
                View all activity
                <ArrowRight size={12} />
              </Link>
            </Button>
            <span>
              <Zap size={11} className="text-primary" />
            </span>
          </div>
        </section>
      </div>
      <div className="health-band">
        <div className="health-title">
          <Plug size={14} className="text-muted-foreground" />
          Integration health
        </div>
        <div className="health-items">
          {["Odoo ERP", "Google Gemini", "Telegram Bot", "Mailpit"].map((name) => (
            <span className="health-item" key={name}>
              <span className="health-dot" />
              {name}
              <span className="text-[9px]">
                {(name === "Odoo ERP" && capabilities?.odoo) ||
                (name === "Google Gemini" && capabilities?.drafting)
                  ? "Configured"
                  : "Not configured"}
              </span>
            </span>
          ))}
        </div>
        <Button
          asChild
          variant="ghost"
          size="icon"
          className="h-5 w-5 text-muted-foreground"
          title="View integrations"
          aria-label="View integrations"
        >
          <Link to="/integrations">
            <ArrowUpRight size={14} />
          </Link>
        </Button>
      </div>
    </>
  );
}
