import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

// A workbook's profile in the Profile tab, DRIVN-60 AC-11 and AC-14 (DRIVN-68).

const workspace = {
  location: "/home/me/DrivnX/default",
  name: "Sales",
  ai_mode: "off",
  setup_complete: true,
};

const sales = {
  id: "x1",
  kind: "xlsx",
  name: "sales.xlsx",
  path: "/data/sales.xlsx",
  size_bytes: 9_100_000,
  modified_at: "2026-11-20T10:00:00+00:00",
  available: true,
  sheets: [
    { id: "s1", name: "Orders", hidden: false, chosen: true },
    { id: "s2", name: "Customers", hidden: false, chosen: true },
  ],
};

const completed = {
  id: "run-1",
  source_id: "x1",
  mode: "fast",
  status: "completed",
  started_at: "2026-12-01T10:00:00+00:00",
  ended_at: "2026-12-01T10:00:07+00:00",
  current_settings: true,
  failure: null,
  object_names: ["Orders", "Customers"],
};

function sheet(name: string, method: string) {
  return {
    object: name,
    schema: null,
    name,
    method,
    stopped_at_time_limit: false,
    patterns_from: null,
    out_of_date: false,
  };
}

function metric(object: string, column: string | null, name: string, value: unknown, scope: string) {
  return { object, column, metric: name, value, scope, precision: "exact" };
}

let fileChanged: boolean;
let currentSettings: boolean;
let findings: unknown[];
const fetchMock = vi.fn();

beforeEach(() => {
  fileChanged = false;
  currentSettings = true;
  findings = [];
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url: string) => {
    if (url === "/api/workspace") {
      return Response.json(workspace);
    }
    if (url === "/api/sources") {
      return Response.json([sales]);
    }
    if (url === "/api/profile-runs") {
      return Response.json([{ ...completed, current_settings: currentSettings }]);
    }
    if (url.startsWith("/api/findings?")) {
      return Response.json(findings);
    }
    if (url.includes("/values?")) {
      return Response.json({
        profile_run_id: "run-1",
        column: "amount",
        scope: "sample",
        object: "Orders",
        kind: null,
        method: "first_rows",
        rows_read: 100_000,
        computed_at: "2026-12-01T10:01:00+00:00",
        minimum: { value: "0.0", cut: false },
        maximum: { value: "249.75", cut: false },
        frequent: [],
        histogram: null,
        mean: null,
        median: null,
        standard_deviation: null,
      });
    }
    if (url === "/api/profile-runs/run-1") {
      return Response.json({
        ...completed,
        current_settings: currentSettings,
        file_changed: fileChanged,
        objects: [sheet("Orders", "first_rows"), sheet("Customers", "whole")],
        metrics: [
          metric("Orders", null, "rows_read", 100_000, "sample"),
          metric("Orders", "amount", "missing_count", 0, "sample"),
          metric("Orders", "amount", "not_fitting_count", 1, "sample"),
          metric("Customers", null, "rows_read", 900, "full"),
          metric("Customers", "name", "missing_count", 0, "full"),
          metric("Customers", "name", "not_fitting_count", 0, "full"),
        ],
      });
    }
    return Response.json([]);
  });
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <App signedIn />
    </QueryClientProvider>,
  );
}

async function profilePanel() {
  return screen.findByRole("tabpanel", { name: "Profile" });
}

test("a workbook's run shows each sheet's results, each labelled as its first rows, not random", async () => {
  // DRIVN-60/AC-11: "`Orders`' first 100,000 rows and then all 900 of `Customers`, each labelled 'first rows, not
  // random'".
  renderApp();
  const panel = await profilePanel();

  const orders = await within(panel).findByRole("table", { name: "Orders: the first 100,000 rows, not random" });
  const customers = within(panel).getByRole("table", { name: "Customers: the first 900 rows, not random" });

  // DRIVN-60/AC-04 and AC-14: a sheet's column counts values that don't fit its type, as a CSV's does.
  expect(within(orders).getByRole("columnheader", { name: "Not fitting" })).toBeInTheDocument();
  const amount = within(orders).getByRole("row", { name: /amount/ });
  expect(within(amount).getAllByRole("cell").map((cell) => cell.textContent)).toContain("1");
  expect(within(customers).getByRole("row", { name: /name/ })).toBeInTheDocument();
});

test("a sheet's values are asked for by its name, and say which rows they're from", async () => {
  // DRIVN-60/AC-14: "values on request are computed now from the run's own rows (the sheet's first rows …)".
  renderApp();
  const panel = await profilePanel();
  await within(panel).findByRole("table", { name: "Orders: the first 100,000 rows, not random" });

  await userEvent.click(within(panel).getByRole("button", { name: "Show values of amount in Orders" }));

  expect(await within(panel).findByText(/from the first 100,000 rows, not random, and not saved/)).toBeInTheDocument();
  const asked = fetchMock.mock.calls.map(([url]) => String(url)).find((url) => url.includes("/values?"));
  expect(new URL(asked ?? "", "http://drivnx").searchParams.toString()).toBe("column=amount&object=Orders");
});

test("a workbook's run says when the workbook has changed since, or its settings aren't current", async () => {
  // DRIVN-60/AC-14: "When the file's size or modified time has changed since the run, then the Profile tab says
  // 'This file has changed since this profile ran, so these results may be out of date.'"
  fileChanged = true;
  renderApp();
  const panel = await profilePanel();

  expect(
    await within(panel).findByText("This file has changed since this profile ran, so these results may be out of date."),
  ).toBeInTheDocument();
});

test("a finding from a sheet's first rows says which sheet and which rows", async () => {
  // DRIVN-60/AC-14: "the CSV profile's findings … apply", each saying what it was observed in.
  findings = [
    {
      id: "finding-1",
      profile_run_id: "run-1",
      object: "Orders",
      kind: "possible_identifier",
      interpretation: "Saved interpretation",
      why_it_matters: "Saved reason",
      recommended_action: "Saved action",
      state: "inferred",
      evidence: [
        metric("Orders", "amount", "distinct_count", 99_500, "sample"),
        metric("Orders", "amount", "distinct_percent", 99.5, "sample"),
      ],
    },
  ];
  renderApp();
  const panel = await screen.findByRole("complementary", { name: "Intelligence & Review" });

  const shown = await within(within(panel).getByRole("region", { name: "Findings" })).findByRole("article");

  expect(within(shown).getByText(/^Observed/).textContent).toBe(
    "Observed in Orders: amount has 99,500 distinct values (99.5%) in the first 100,000 rows, not random.",
  );
});
