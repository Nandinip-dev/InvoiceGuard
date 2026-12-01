import { useEffect, useState, type ReactNode } from "react";
import { Link, useRouterState } from "@tanstack/react-router";
import { toast } from "sonner";
import {
  LayoutDashboard,
  FileText,
  Sparkles,
  CircleCheck,
  Mail,
  ClipboardList,
  Plug,
  Settings,
  ShieldCheck,
  Building2,
  ChevronsUpDown,
  ChevronRight,
  Search,
  Bell,
  PanelLeft,
  HelpCircle,
  ArrowUpRight,
  CircleDot,
  X,
  LogOut,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useInvoiceGuard } from "./store";
import { invoiceMoney } from "./logic";
const mainNavigation = [
  { label: "Overview", path: "/", icon: LayoutDashboard },
  { label: "Invoices", path: "/invoices", icon: FileText },
  { label: "AI Reminders", path: "/reminders", icon: Sparkles },
  { label: "Approvals", path: "/approvals", icon: CircleCheck },
  { label: "Email History", path: "/email-history", icon: Mail },
  { label: "Audit Logs", path: "/audit-logs", icon: ClipboardList },
] as const;
const secondaryNavigation = [
  { label: "Integrations", path: "/integrations", icon: Plug },
  { label: "Settings", path: "/settings", icon: Settings },
] as const;
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const { data, identity, signOut, capabilities } = useInvoiceGuard();
  const initials = identity
    ? identity.name
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((word) => word[0])
        .join("")
        .toUpperCase()
    : "AM";
  const [signingOut, setSigningOut] = useState(false);
  const pending = data.drafts.filter((d) => d.status === "Pending").length;
  const label =
    [...mainNavigation, ...secondaryNavigation].find((n) => n.path === pathname)?.label ||
    "Overview";
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key === "k") {
        event.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const toggleSidebar = () => {
    if (window.innerWidth < 768) setMobileOpen((v) => !v);
    else setCollapsed((v) => !v);
  };
  return (
    <div
      className={`app-shell ${collapsed ? "is-collapsed" : ""} ${mobileOpen ? "mobile-open" : ""}`}
    >
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      {mobileOpen && (
        <div className="mobile-backdrop" onClick={() => setMobileOpen(false)} aria-hidden="true" />
      )}
      <aside className="app-sidebar" aria-label="Main navigation">
        <Link to="/" className="brand">
          <ShieldCheck className="brand-mark" strokeWidth={2.2} />
          <span className="collapsible-label">
            InvoiceGuard<span className="text-primary">.</span>
          </span>
        </Link>
        <div className="workspace">
          <span className="workspace-icon">
            <Building2 size={16} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold">{identity?.workspaceName ?? "Acme Workspace"}</p>
            <p className="mt-1 text-[10px] text-muted-foreground">Finance team</p>
          </div>
          <ChevronsUpDown size={13} className="text-muted-foreground" />
        </div>
        <p className="nav-section-label">Workspace</p>
        <nav className="sidebar-nav">
          {mainNavigation.map((n) => (
            <Link
              key={n.path}
              to={n.path}
              className={`nav-link ${pathname === n.path ? "active" : ""}`}
              title={n.label}
              aria-current={pathname === n.path ? "page" : undefined}
            >
              <n.icon strokeWidth={1.7} />
              <span className="collapsible-label">{n.label}</span>
              {n.path === "/approvals" && pending > 0 && (
                <span className="nav-badge">{pending}</span>
              )}
            </Link>
          ))}
        </nav>
        <div className="sidebar-divider" />
        <p className="nav-section-label">Manage</p>
        <nav className="sidebar-nav">
          {secondaryNavigation.map((n) => (
            <Link
              key={n.path}
              to={n.path}
              className={`nav-link ${pathname === n.path ? "active" : ""}`}
              title={n.label}
              aria-current={pathname === n.path ? "page" : undefined}
            >
              <n.icon strokeWidth={1.7} />
              <span className="collapsible-label">{n.label}</span>
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          {!identity && (
            <div className="demo-note">
              <strong>
                <CircleDot size={13} className="text-primary" />
                Demo workspace
              </strong>
              Sample data. No emails will be sent.
              <Button
                variant="link"
                className="flex h-auto justify-start p-0 pt-2 text-[11px]"
                onClick={() => setHelpOpen(true)}
              >
                About this workspace
                <ArrowUpRight size={12} />
              </Button>
            </div>
          )}
          <div className="sidebar-user">
            <span className="avatar">{initials}</span>
            <div className="collapsible-label flex-1">
              <p className="text-xs font-semibold">{identity?.name ?? "Alex Morgan"}</p>
              <p className="mt-1 text-[10px] text-muted-foreground capitalize">
                {identity?.role ?? "Demo user"}
              </p>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="collapsible-label h-6 w-6 text-muted-foreground"
              onClick={() => setHelpOpen(true)}
              aria-label="Workspace information"
              title="Workspace information"
            >
              <HelpCircle size={15} />
            </Button>
          </div>
        </div>
      </aside>
      <div className="app-main">
        <header className="app-topbar">
          <div className="breadcrumb">
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7 text-muted-foreground"
              onClick={toggleSidebar}
              aria-label="Toggle sidebar"
              title="Toggle sidebar"
            >
              <PanelLeft size={17} />
            </Button>
            <span className="breadcrumb-workspace">Workspace</span>
            <ChevronRight className="breadcrumb-workspace" size={12} />
            <span className="font-medium text-foreground">{label}</span>
          </div>
          <div className="topbar-actions">
            <Button
              variant="ghost"
              onClick={() => setSearchOpen(true)}
              className="global-search h-8 px-1"
            >
              <Search size={15} />
              <span className="search-label">Search anything...</span>
              <kbd>⌘ K</kbd>
            </Button>
            <div className="topbar-separator" />
            <span className="hidden items-center gap-1.5 text-[10px] text-muted-foreground sm:flex">
              <span className="health-dot" />
              {identity ? "Connected" : "Demo mode"}
            </span>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setNotificationsOpen(true)}
              className="notification-button h-8 w-8 text-muted-foreground"
              title="Notifications"
              aria-label="Notifications"
            >
              <Bell size={17} />
              {pending > 0 && <span className="notification-dot" />}
            </Button>
            {signOut ? (
              <Button
                variant="ghost"
                size="icon"
                aria-label="Sign out"
                title="Sign out"
                disabled={signingOut}
                onClick={async () => {
                  setSigningOut(true);
                  try {
                    await signOut();
                  } catch {
                    toast.error("Sign-out failed. Please try again.");
                    setSigningOut(false);
                  }
                }}
              >
                <LogOut size={16} />
              </Button>
            ) : (
              <span className="avatar h-7 w-7 text-[9px]">{initials}</span>
            )}
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="page-content" key={pathname}>
          {children}
          <footer className="page-footer">
            <span>© 2026 InvoiceGuard. All rights reserved.</span>
            <span className="flex items-center gap-1.5">
              <ShieldCheck size={11} />
              Human-approved. Always.
            </span>
          </footer>
        </main>
      </div>
      <Dialog open={searchOpen} onOpenChange={setSearchOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Search workspace</DialogTitle>
            <DialogDescription>Find invoices, customers, or a page.</DialogDescription>
          </DialogHeader>
          <Input
            aria-label="Search workspace"
            autoFocus
            placeholder="Search..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="max-h-80 space-y-1 overflow-auto">
            {[...mainNavigation, ...secondaryNavigation]
              .filter((n) => n.label.toLowerCase().includes(search.toLowerCase()))
              .map((n) => (
                <Button key={n.path} asChild variant="ghost" className="w-full justify-start">
                  <Link to={n.path} onClick={() => setSearchOpen(false)}>
                    <n.icon />
                    {n.label}
                    <ChevronRight className="ml-auto" />
                  </Link>
                </Button>
              ))}
            {data.invoices
              .filter(
                (i) =>
                  search &&
                  `${i.customer} ${i.id} ${i.reference ?? ""}`
                    .toLowerCase()
                    .includes(search.toLowerCase()),
              )
              .map((i) => (
                <Button
                  key={i.id}
                  asChild
                  variant="ghost"
                  className="h-auto w-full justify-start py-3"
                >
                  <Link to="/invoices" search={{ q: i.id }} onClick={() => setSearchOpen(false)}>
                    <FileText />
                    <span className="text-left">
                      {i.customer}
                      <span className="block text-[10px] text-muted-foreground">
                        {i.reference ?? i.id} · {invoiceMoney(i)}
                      </span>
                    </span>
                  </Link>
                </Button>
              ))}
          </div>
        </DialogContent>
      </Dialog>
      <Dialog open={notificationsOpen} onOpenChange={setNotificationsOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Notifications</DialogTitle>
            <DialogDescription>
              {identity ? "Pending reviews in your workspace" : "Your workspace updates · demo"}
            </DialogDescription>
          </DialogHeader>
          <div className="flex items-start gap-3 rounded-md border p-4">
            <span className="activity-icon tone-amber">
              <CircleCheck size={16} />
            </span>
            <div>
              <p className="text-sm font-medium">
                {pending} {pending === 1 ? "reminder" : "reminders"} awaiting approval
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                {pending > 0
                  ? "Review the drafts before they’re ready for delivery."
                  : "You’re all caught up."}
              </p>
              <Button asChild variant="link" className="h-auto p-0 pt-3 text-xs">
                <Link to="/approvals" onClick={() => setNotificationsOpen(false)}>
                  Review approvals
                  <ArrowUpRight />
                </Link>
              </Button>
            </div>
          </div>
          {!identity && (
            <p className="text-xs text-muted-foreground">
              No live notifications. Integrations are not connected.
            </p>
          )}
        </DialogContent>
      </Dialog>
      <Dialog open={helpOpen} onOpenChange={setHelpOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{identity?.workspaceName ?? "InvoiceGuard demo workspace"}</DialogTitle>
            <DialogDescription>
              {identity
                ? `${identity.name} · ${identity.role}`
                : "Acme Workspace · Alex Morgan, demo user"}
            </DialogDescription>
          </DialogHeader>
          <p className="text-sm leading-7 text-muted-foreground">
            {identity
              ? `InvoiceGuard stores edits and review decisions in your workspace. ${
                  capabilities?.email === "real"
                    ? "Approving a draft emails the customer after you confirm."
                    : capabilities?.email === "test"
                      ? "Approved drafts go to a test inbox, not to customers."
                      : "Approving a draft does not send email."
                }`
              : "Invoices, reminder drafts, and historical activity are sample records. Demo edits reset when you reload. Approving a draft does not send email."}
          </p>
          <Button asChild>
            <Link to="/integrations" onClick={() => setHelpOpen(false)}>
              <Plug />
              View integrations
            </Link>
          </Button>
        </DialogContent>
      </Dialog>
    </div>
  );
}
