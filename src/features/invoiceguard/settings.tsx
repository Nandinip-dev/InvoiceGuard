import { useState, type ReactNode } from "react";
import { Bell, Check, Clock3, Settings2, ShieldCheck, Sparkles, Users } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { FilterSelect, PageHeading } from "./shared";
import { useInvoiceGuard } from "./store";
const sections = [
  { name: "Reminders", icon: Bell },
  { name: "Approvals", icon: Users },
  { name: "AI generation", icon: Sparkles },
  { name: "Schedule", icon: Clock3 },
  { name: "Security", icon: ShieldCheck },
];
function SettingRow({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="setting-row">
      <div>
        <h3>{title}</h3>
        <p>{description}</p>
      </div>
      {children}
    </div>
  );
}
export function SettingsPage() {
  const { data, saveSettings, identity } = useInvoiceGuard();
  const [settings, setSettings] = useState(data.settings);
  const [section, setSection] = useState("Reminders");
  if (identity) {
    return (
      <>
        <PageHeading title="Settings" subtitle="Workspace access and review policy" />
        <section className="panel settings-section">
          <SettingRow title="Account" description={identity.email}>
            <span className="text-sm capitalize">{identity.role}</span>
          </SettingRow>
          <SettingRow title="Workspace" description={identity.workspace}>
            <span className="text-sm">{identity.workspaceName}</span>
          </SettingRow>
          <SettingRow
            title="Human review"
            description="Reviewers and administrators can edit and review pending drafts."
          >
            <span className="text-sm">Required</span>
          </SettingRow>
          <SettingRow
            title="Session lifetime"
            description="Sign in again when your session expires."
          >
            <span className="text-sm">{settings.sessionTimeout}</span>
          </SettingRow>
        </section>
      </>
    );
  }
  const save = () => {
    if (
      !Number.isInteger(settings.reminderDays) ||
      settings.reminderDays < 1 ||
      settings.reminderDays > 90
    ) {
      toast.error("Reminder delay must be a whole number between 1 and 90 days.");
      return;
    }
    saveSettings(settings);
    toast.success("Demo settings saved for this session. No automation was started.");
  };
  return (
    <>
      <PageHeading title="Settings" subtitle="Make InvoiceGuard work the way your team does.">
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            setSettings(data.settings);
            toast.info("Unsaved changes discarded.");
          }}
        >
          Discard changes
        </Button>
        <Button size="sm" onClick={save}>
          <Check />
          Save changes
        </Button>
      </PageHeading>
      <div className="settings-layout">
        <nav className="settings-nav" aria-label="Settings categories">
          {sections.map((s) => (
            <Button
              key={s.name}
              variant="ghost"
              className={`settings-nav-item ${section === s.name ? "selected" : ""}`}
              onClick={() => setSection(s.name)}
            >
              <s.icon size={15} />
              {s.name}
            </Button>
          ))}
        </nav>
        <section className="panel settings-section">
          <h2 className="text-base font-semibold">
            {section === "Reminders"
              ? "Reminder configuration"
              : section === "Approvals"
                ? "Approval permissions"
                : section === "AI generation"
                  ? "AI generation settings"
                  : section === "Schedule"
                    ? "Automation schedule"
                    : "Security settings"}
          </h2>
          <p className="mt-2 text-xs text-muted-foreground">
            Demo preferences · Changes apply to this session only
          </p>
          {section === "Reminders" && (
            <>
              <SettingRow
                title="Automatic reminders"
                description="Prepare reminders when an invoice becomes overdue."
              >
                <Switch
                  aria-label="Automatic reminders"
                  checked={settings.automaticReminders}
                  onCheckedChange={(v) => setSettings({ ...settings, automaticReminders: v })}
                />
              </SettingRow>
              <SettingRow
                title="First reminder delay"
                description="Days after the due date before preparing the first reminder."
              >
                <div className="flex items-center gap-2">
                  <Input
                    type="number"
                    min={1}
                    max={90}
                    aria-label="First reminder delay"
                    value={settings.reminderDays}
                    onChange={(e) =>
                      setSettings({ ...settings, reminderDays: Number(e.target.value) })
                    }
                    className="w-20"
                  />
                  <span className="text-xs text-muted-foreground">days</span>
                </div>
              </SettingRow>
              <SettingRow
                title="Telegram notifications"
                description="Notify your team when new reminders are ready for review."
              >
                <Switch
                  aria-label="Telegram notifications"
                  checked={settings.notifyTelegram}
                  onCheckedChange={(v) => setSettings({ ...settings, notifyTelegram: v })}
                />
              </SettingRow>
            </>
          )}
          {section === "Approvals" && (
            <>
              <SettingRow
                title="Human approval required"
                description="Every reminder must be reviewed before delivery. This safeguard is always enabled."
              >
                <Switch aria-label="Human approval required" checked={true} disabled />
              </SettingRow>
              <SettingRow
                title="Authorized reviewer"
                description="The demonstration workspace has one authorized reviewer."
              >
                <span className="text-xs font-medium">Alex Morgan · Admin</span>
              </SettingRow>
              <SettingRow
                title="Email delivery"
                description="No email is sent when approving a demonstration draft."
              >
                <span className="rounded-md bg-muted px-3 py-1.5 text-xs text-muted-foreground">
                  Disabled in demo
                </span>
              </SettingRow>
            </>
          )}
          {section === "AI generation" && (
            <>
              <SettingRow
                title="AI model"
                description="Select the model your backend will use to prepare reminders."
              >
                <FilterSelect
                  value={settings.model}
                  onChange={(v) => setSettings({ ...settings, model: v })}
                  options={["Gemini 3.5 Flash Lite", "Gemini 2.5 Flash", "Gemini 2.5 Pro"]}
                  label="AI model"
                  className="setting-input"
                />
              </SettingRow>
              <SettingRow
                title="Email tone"
                description="The voice used in payment reminder drafts."
              >
                <FilterSelect
                  value={settings.tone}
                  onChange={(v) => setSettings({ ...settings, tone: v })}
                  options={["Professional & friendly", "Formal", "Concise"]}
                  label="Email tone"
                  className="setting-input"
                />
              </SettingRow>
              <SettingRow
                title="Generation service"
                description="Live AI generation is not enabled in this workspace."
              >
                <span className="text-xs text-muted-foreground">Not connected</span>
              </SettingRow>
            </>
          )}
          {section === "Schedule" && (
            <>
              <SettingRow
                title="Daily run time"
                description="When your backend should check for overdue invoices."
              >
                <Input
                  type="time"
                  aria-label="Daily run time"
                  value={settings.schedule}
                  onChange={(e) => setSettings({ ...settings, schedule: e.target.value })}
                  className="setting-input"
                />
              </SettingRow>
              <SettingRow
                title="Time zone"
                description="The time zone for the daily automation schedule."
              >
                <FilterSelect
                  value={settings.timezone}
                  onChange={(v) => setSettings({ ...settings, timezone: v })}
                  options={["UTC", "America/New_York", "Europe/London", "Asia/Kolkata"]}
                  label="Time zone"
                  className="setting-input"
                />
              </SettingRow>
              <SettingRow
                title="Automation status"
                description="Schedules are stored as demo preferences; no jobs are running."
              >
                <span className="text-xs text-muted-foreground">Inactive · demo mode</span>
              </SettingRow>
            </>
          )}
          {section === "Security" && (
            <>
              <SettingRow
                title="Session timeout"
                description="Preferred inactivity timeout for future authenticated sessions."
              >
                <FilterSelect
                  value={settings.sessionTimeout}
                  onChange={(v) => setSettings({ ...settings, sessionTimeout: v })}
                  options={["15 minutes", "30 minutes", "1 hour"]}
                  label="Session timeout"
                  className="setting-input"
                />
              </SettingRow>
              <SettingRow
                title="Credential storage"
                description="Integration credentials must be kept on your backend, never in the browser."
              >
                <ShieldCheck size={19} className="text-success" />
              </SettingRow>
              <SettingRow
                title="Authentication"
                description="Real sign-in and permission enforcement require a connected backend."
              >
                <span className="text-xs text-muted-foreground">Not configured</span>
              </SettingRow>
            </>
          )}
        </section>
      </div>
    </>
  );
}
