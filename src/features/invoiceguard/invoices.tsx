import { useEffect, useState } from "react";
import { Filter, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { CreateDraftsButton, SyncInvoicesButton } from "./integration-actions";
import { useInvoiceGuard } from "./store";
import { currencyNote, currencyOf, filterInvoices, totalMoney } from "./logic";
import {
  ExportButton,
  FilterSelect,
  InvoiceTable,
  PageHeading,
  SearchInput,
  exportCsv,
} from "./shared";
export function InvoicesPage({
  initialSearch = "",
  initialStatus = "All statuses",
}: {
  initialSearch?: string;
  initialStatus?: string;
}) {
  const { data, identity } = useInvoiceGuard();
  const [search, setSearch] = useState(initialSearch);
  const [status, setStatus] = useState(initialStatus);
  const [customer, setCustomer] = useState("All customers");
  const [advanced, setAdvanced] = useState(false);
  const [minAmount, setMinAmount] = useState("");
  const [dueBefore, setDueBefore] = useState("");
  useEffect(() => {
    setSearch(initialSearch);
    setStatus(initialStatus);
  }, [initialSearch, initialStatus]);
  const invoices = filterInvoices(data.invoices, {
    search,
    status,
    customer,
    minAmount,
    dueBefore,
  });
  return (
    <>
      <PageHeading
        title="Invoices"
        subtitle="Every invoice, one place. Stay ahead of outstanding payments."
      >
        <ExportButton
          onClick={() =>
            exportCsv(
              invoices.map((i) => ({
                Invoice: i.reference ?? i.id,
                Customer: i.customer,
                Amount: i.amount,
                Currency: currencyOf(i),
                Status: i.status,
                "Due date": i.dueDate,
                "Days overdue": i.daysOverdue,
              })),
              "invoiceguard-invoices.csv",
            )
          }
        />
        <SyncInvoicesButton />
        <CreateDraftsButton label="Create reminders" />
      </PageHeading>
      <div className="mb-5 flex flex-wrap gap-6 text-xs">
        <span>
          <span className="text-muted-foreground">Total invoices</span>{" "}
          <strong className="ml-2">{data.invoices.length}</strong>
        </span>
        <span>
          <span className="text-muted-foreground">Outstanding</span>{" "}
          <strong className="ml-2">
            {totalMoney(
              data.invoices.filter((i) => i.status === "Overdue" || i.status === "Due soon"),
              data.invoices[0] && currencyOf(data.invoices[0]),
            )}
          </strong>
        </span>
        <span>
          <span className="text-muted-foreground">Overdue</span>{" "}
          <strong className="ml-2 text-destructive">
            {data.invoices.filter((i) => i.status === "Overdue").length}
          </strong>
        </span>
      </div>
      <section className="panel">
        <div className="filter-bar">
          <SearchInput value={search} onChange={setSearch} />
          <FilterSelect
            value={status}
            onChange={setStatus}
            options={["All statuses", "Overdue", "Due soon", "Paid", "Unavailable"]}
            label="Invoice status"
          />
          <FilterSelect
            value={customer}
            onChange={setCustomer}
            options={["All customers", ...new Set(data.invoices.map((i) => i.customer))]}
            label="Customer"
            className="filter-select"
          />
          <Button
            variant="outline"
            size="sm"
            aria-expanded={advanced}
            onClick={() => setAdvanced((v) => !v)}
          >
            <Filter />
            Filters
            {(minAmount || dueBefore) && <span className="h-1.5 w-1.5 rounded-full bg-primary" />}
          </Button>
        </div>
        {advanced && (
          <div className="filter-bar">
            <label className="text-xs text-muted-foreground">
              Minimum amount
              <Input
                type="number"
                min="0"
                aria-label="Minimum amount"
                placeholder="0"
                value={minAmount}
                onChange={(e) => setMinAmount(e.target.value)}
                className="mt-1 w-36"
              />
            </label>
            <label className="text-xs text-muted-foreground">
              Due on or before
              <Input
                type="date"
                aria-label="Due on or before"
                value={dueBefore}
                onChange={(e) => setDueBefore(e.target.value)}
                className="mt-1 w-44"
              />
            </label>
            <Button
              variant="ghost"
              size="sm"
              className="mt-4"
              onClick={() => {
                setSearch("");
                setStatus("All statuses");
                setCustomer("All customers");
                setMinAmount("");
                setDueBefore("");
              }}
            >
              <X />
              Clear filters
            </Button>
          </div>
        )}
        <InvoiceTable invoices={invoices} />
        <div className="table-footer">
          <span>
            {invoices.length} of {data.invoices.length} invoices
          </span>
          <span>
            {currencyNote(data.invoices)}
            {!identity && " · Demo records"}
          </span>
        </div>
      </section>
    </>
  );
}
