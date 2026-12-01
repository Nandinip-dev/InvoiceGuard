import { useState } from "react";
import {
  Check,
  CheckCheck,
  Clock3,
  Pencil,
  Sparkles,
  X,
  Mail,
  ShieldCheck,
  ArrowRight,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { CreateDraftsButton } from "./integration-actions";
import { reviewConflict } from "@/services/invoiceguard.connected";
import { useInvoiceGuard } from "./store";
import { Company, EmptyState, PageHeading, StatusBadge } from "./shared";
import { invoiceLabel, invoiceMoney, timestampLabel } from "./logic";
import type { Draft } from "./types";
export function RemindersPage({ approval = false }: { approval?: boolean }) {
  const { data, review, editDraft, identity, capabilities } = useInvoiceGuard();
  const emailMode = identity ? capabilities?.email : undefined;
  const canReview = identity?.role !== "viewer";
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState("Pending");
  const [selected, setSelected] = useState<Draft | null>(null);
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [rejectId, setRejectId] = useState<string | null>(null);
  // A snapshot: exactly what the reviewer saw is what gets sent.
  const [confirming, setConfirming] = useState<Draft | null>(null);
  const openDraft = (draft: Draft, edit = false) => {
    setSelected(draft);
    setSubject(draft.subject);
    setBody(draft.body);
    setEditing(edit);
  };
  const currentDraft = selected ? data.drafts.find((d) => d.id === selected.id) : undefined;
  const currentInvoice = data.invoices.find((i) => i.id === currentDraft?.invoiceId);
  const visible = data.drafts.filter((d) => tab === "All drafts" || d.status === tab);
  const approve = (draft: Draft) => {
    if (!emailMode) return void doReview(draft, "Approved");
    setSelected(null);
    setConfirming(draft);
  };
  const doReview = async (draft: Draft, status: "Approved" | "Rejected") => {
    if (saving) return;
    setSaving(true);
    try {
      const sent = await review(draft, status);
      if (status === "Rejected") toast.success("Draft rejected.");
      else if (sent === "Sent") toast.success("Approved. The mail server accepted the email.");
      else if (sent === "Captured")
        toast.success("Approved. Captured in the test inbox; the customer did not receive it.");
      else if (sent)
        toast.error("Approved, but the email was not confirmed as sent. Check Email History.");
      else toast.success("Draft approved. No email was sent.");
      setSelected(null);
      setRejectId(null);
      setConfirming(null);
    } catch (error) {
      toast.error(
        reviewConflict(error)
          ? "Nothing was sent by this action. The draft was already reviewed or edited, its invoice changed or is no longer overdue, or the customer has no email address."
          : emailMode && status === "Approved"
            ? "The result could not be confirmed. Check Email History before trying again."
            : "The review could not be completed. Check the draft’s current status.",
      );
      setConfirming(null);
    } finally {
      setSaving(false);
    }
  };
  return (
    <>
      <PageHeading
        title={approval ? "Approval Center" : "AI Reminders"}
        subtitle={
          approval
            ? "Your final check before a reminder reaches a customer."
            : "Thoughtful payment reminders, prepared for your review."
        }
      >
        {!approval && <CreateDraftsButton label="Create drafts" />}
      </PageHeading>
      <div className="info-band">
        <ShieldCheck size={18} className="mt-0.5 shrink-0" />
        <div>
          <strong className="font-semibold">You’re always in control.</strong>
          <span className="ml-1">
            {canReview
              ? emailMode === "real"
                ? "Every reminder needs human approval. Approving emails the customer after you confirm."
                : emailMode === "test"
                  ? "Every reminder needs human approval. Approved emails go to the test inbox."
                  : "Every reminder needs human approval. Recording an approval does not send email."
              : "Your viewer role lets you read drafts. Ask a workspace administrator for review access."}
          </span>
        </div>
      </div>
      <div className="view-tabs">
        {["Pending", "Approved", "Rejected", ...(!approval ? ["All drafts"] : [])].map((t) => (
          <Button
            key={t}
            variant="ghost"
            className={`view-tab ${tab === t ? "selected" : ""}`}
            onClick={() => setTab(t)}
          >
            {t === "Pending" ? "Needs review" : t}
            <span className="tab-count">
              {data.drafts.filter((d) => t === "All drafts" || d.status === t).length}
            </span>
          </Button>
        ))}
      </div>
      {!visible.length ? (
        <section className="panel">
          <EmptyState
            title={tab === "Pending" ? "All caught up" : "No drafts here yet"}
            description={
              tab === "Pending"
                ? "There are no reminders waiting for your review."
                : "Drafts will appear here after you review them."
            }
          />
        </section>
      ) : (
        <div className="draft-grid">
          {visible.map((d) => {
            const invoice = data.invoices.find((i) => i.id === d.invoiceId);
            if (!invoice) return null;
            return (
              <article className="panel draft-card" key={d.id}>
                <div className="draft-card-header">
                  <Company invoice={invoice} email />
                  <StatusBadge status={d.status} />
                </div>
                <div className="draft-meta">
                  <div>
                    <span>Invoice</span>
                    <strong className="font-medium text-primary">
                      {invoice.reference ?? invoice.id}
                    </strong>
                  </div>
                  <div>
                    <span>Outstanding</span>
                    <strong className="font-medium">{invoiceMoney(invoice)}</strong>
                  </div>
                  <div>
                    <span>Overdue</span>
                    <strong className="font-medium text-destructive">
                      {invoice.daysOverdue} days
                    </strong>
                  </div>
                </div>
                <h3 className="draft-subject">{d.subject}</h3>
                <p className="draft-excerpt">{d.body}</p>
                <p className="mt-4 flex items-center gap-1.5 text-[10px] text-muted-foreground">
                  <Sparkles size={11} className="text-primary" />
                  {identity ? "Draft created" : "Sample AI draft"} · {timestampLabel(d.generatedAt)}{" "}
                  UTC
                </p>
                {d.reviewer && (
                  <p className="mt-2 text-[10px] text-muted-foreground">
                    {d.status} by {d.reviewer} · {timestampLabel(d.reviewedAt || d.generatedAt)} UTC
                  </p>
                )}
                <div className="draft-actions">
                  <Button
                    variant="ghost"
                    size="sm"
                    className="px-0 text-xs text-muted-foreground"
                    onClick={() => openDraft(d)}
                  >
                    <Mail size={13} />
                    View draft
                    <ArrowRight size={12} />
                  </Button>
                  <div className="flex gap-2">
                    {d.status === "Pending" && canReview && (
                      <>
                        <Button
                          variant="outline"
                          size="icon"
                          className="h-8 w-8"
                          title="Edit draft"
                          aria-label={`Edit ${invoice.reference ?? invoice.id}`}
                          onClick={() => openDraft(d, true)}
                        >
                          <Pencil size={13} />
                        </Button>
                        {approval && (
                          <Button
                            variant="outline"
                            size="icon"
                            className="h-8 w-8 text-destructive"
                            title="Reject draft"
                            aria-label={`Reject ${invoice.reference ?? invoice.id}`}
                            onClick={() => setRejectId(d.id)}
                          >
                            <X size={14} />
                          </Button>
                        )}
                        <Button size="sm" disabled={saving} onClick={() => approve(d)}>
                          <Check size={13} />
                          {emailMode ? "Approve & send" : "Approve"}
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
      <Dialog open={!!selected} onOpenChange={(o) => !o && setSelected(null)}>
        <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editing ? "Edit reminder" : "Review reminder"}</DialogTitle>
            <DialogDescription>
              {currentInvoice?.customer} ·{" "}
              {currentDraft && invoiceLabel(data.invoices, currentDraft.invoiceId)}
            </DialogDescription>
          </DialogHeader>
          {currentDraft && currentInvoice && (
            <>
              <div className="flex items-center justify-between gap-3 text-xs">
                <span className="text-muted-foreground">To: {currentInvoice.email}</span>
                <StatusBadge status={currentDraft.status} />
              </div>
              <div>
                <label className="form-label" htmlFor="draft-subject">
                  Subject
                </label>
                {editing ? (
                  <Input
                    id="draft-subject"
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                  />
                ) : (
                  <p className="text-sm font-semibold">{currentDraft.subject}</p>
                )}
              </div>
              <div>
                <label className="form-label" htmlFor="draft-body">
                  Message
                </label>
                {editing ? (
                  <Textarea
                    id="draft-body"
                    rows={14}
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                    className="text-xs leading-7"
                  />
                ) : (
                  <div className="email-body rounded-md border bg-background p-5">
                    {currentDraft.body}
                  </div>
                )}
              </div>
              <p className="text-[10px] text-muted-foreground">
                {identity
                  ? emailMode === "real"
                    ? "You will confirm before this is emailed to the customer."
                    : emailMode === "test"
                      ? "Approving captures this in the test inbox. The customer will not receive it."
                      : "Approving records the decision. No email will be sent."
                  : "Demonstration draft. No email will be sent."}
              </p>
              <DialogFooter>
                {editing ? (
                  <>
                    <Button variant="outline" onClick={() => setEditing(false)}>
                      Cancel
                    </Button>
                    <Button
                      disabled={saving || !subject.trim() || !body.trim()}
                      onClick={async () => {
                        setSaving(true);
                        try {
                          await editDraft(currentDraft.id, subject, body);
                          setEditing(false);
                          toast.success(
                            identity
                              ? "Draft changes saved."
                              : "Draft changes saved for this session.",
                          );
                        } catch {
                          toast.error("The draft could not be saved. Check its current status.");
                        } finally {
                          setSaving(false);
                        }
                      }}
                    >
                      <Check />
                      Save changes
                    </Button>
                  </>
                ) : currentDraft.status === "Pending" && canReview ? (
                  <>
                    <Button variant="outline" onClick={() => setEditing(true)}>
                      <Pencil />
                      Edit draft
                    </Button>
                    <Button variant="outline" onClick={() => setRejectId(currentDraft.id)}>
                      <X />
                      Reject
                    </Button>
                    <Button disabled={saving} onClick={() => approve(currentDraft)}>
                      <Check />
                      {emailMode ? "Approve & send" : "Approve draft"}
                    </Button>
                  </>
                ) : (
                  <Button variant="outline" onClick={() => setSelected(null)}>
                    Close
                  </Button>
                )}
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
      <Dialog open={!!confirming} onOpenChange={(o) => !o && !saving && setConfirming(null)}>
        <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {emailMode === "real" ? "Email this to the customer?" : "Send to the test inbox?"}
            </DialogTitle>
            <DialogDescription>
              {emailMode === "real"
                ? "This sends a real email and cannot be undone."
                : "The message is captured for testing. The customer will not receive it."}
            </DialogDescription>
          </DialogHeader>
          {confirming && (
            <>
              <p className="text-xs">
                To:{" "}
                <strong className="break-all">
                  {data.invoices.find((i) => i.id === confirming.invoiceId)?.email ||
                    "No email address"}
                </strong>
              </p>
              <p className="text-sm font-semibold">{confirming.subject}</p>
              <div className="email-body rounded-md border bg-background p-5">
                {confirming.body}
              </div>
            </>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={saving} onClick={() => setConfirming(null)}>
              Cancel
            </Button>
            <Button
              disabled={saving}
              onClick={() => confirming && void doReview(confirming, "Approved")}
            >
              <Mail />
              {saving ? "Sending…" : emailMode === "real" ? "Send email" : "Send to test inbox"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={!!rejectId} onOpenChange={(o) => !o && setRejectId(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reject this reminder?</DialogTitle>
            <DialogDescription>
              The draft will move to Rejected and will not be sent.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRejectId(null)}>
              Keep draft
            </Button>
            <Button
              variant="destructive"
              disabled={saving}
              onClick={() => {
                const draft = data.drafts.find((d) => d.id === rejectId);
                if (draft) void doReview(draft, "Rejected");
              }}
            >
              <X />
              Reject draft
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
