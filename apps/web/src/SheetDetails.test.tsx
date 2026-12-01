import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const workspace = {
  location: "/home/me/DrivnX/default",
  name: "Sales",
  ai_mode: "off",
  setup_complete: true,
};

// DRIVN-60's `sales.xlsx`, connected (DRIVN-66): `Orders` chosen, `Customers` not.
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
    { id: "s2", name: "Customers", hidden: false, chosen: false },
  ],
};

// AC-04's Amount column: 10, 12.5, n/a and 7, so its cells are of two kinds.
const orders = {
  id: "s1",
  name: "Orders",
  hidden: false,
  chosen: true,
  range: "A1:B5",
  range_corrected: false,
  has_header: true,
  columns: [
    { name: "id", physical_type: "number", normalised_type: "number" },
    { name: "Amount", physical_type: "mixed", normalised_type: "number" },
  ],
};

const cell = (value: string) => ({ value, cut: false });

const ordersPage = {
  columns: [cell("id"), cell("Amount")],
  rows: [
    [cell("1"), cell("10")],
    [cell("2"), cell("12.5")],
    [cell("3"), cell("n/a")],
    [cell("4"), cell("7")],
  ],
  offset: 0,
  has_next: false,
  skipped_lines: 0,
};

// AC-03's correction of Orders to B3:D6, saved as a new sheet.
const corrected = {
  ...orders,
  id: "s3",
  range: "B3:D6",
  range_corrected: true,
  columns: [
    { name: "region", physical_type: "string", normalised_type: "string" },
    { name: "month", physical_type: "string", normalised_type: "string" },
    { name: "total", physical_type: "number", normalised_type: "number" },
  ],
};

const correctedPage = {
  ...ordersPage,
  columns: [cell("region"), cell("month"), cell("total")],
  rows: [[cell("North"), cell("July"), cell("120")]],
};

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    if (init?.method === "PUT" && url === "/api/sources/x1/sheets") {
      const { sheet_ids } = JSON.parse(String(init.body)) as { sheet_ids: string[] };
      const sheets = [{ ...sales.sheets[0], id: "s3" }, sales.sheets[1]];
      return Response.json({ ...sales, sheets: sheets.map((each) => ({ ...each, chosen: sheet_ids.includes(each.id) })) });
    }
    if (init?.method === "PUT" && url === "/api/sources/x1/sheets/s1/settings") {
      return Response.json(corrected);
    }
    if (url === "/api/sources/x1/sheets/s3") {
      return Response.json(corrected);
    }
    if (url.startsWith("/api/sources/x1/sheets/s3/rows")) {
      return Response.json(correctedPage);
    }
    if (url === "/api/workspace") {
      return Response.json(workspace);
    }
    if (url === "/api/sources") {
      return Response.json([sales]);
    }
    if (url === "/api/sources/x1/sheets/s1") {
      return Response.json(orders);
    }
    if (url === "/api/sources/x1/sheets/s2") {
      return Response.json({ detail: "Choose this sheet to preview or profile it." }, { status: 409 });
    }
    if (url.startsWith("/api/sources/x1/sheets/s1/rows")) {
      return Response.json(ordersPage);
    }
    return Response.json([]);
  });
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function renderApp() {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <App signedIn />
    </QueryClientProvider>,
  );
  return user;
}

async function openSheet(name: string) {
  const user = renderApp();
  const workbook = await screen.findByRole("region", { name: "sales.xlsx" });
  await user.click(within(workbook).getByRole("button", { name }));
  return { user, sheet: await within(workbook).findByRole("region", { name }) };
}

function tableRows(table: HTMLElement): string[][] {
  return within(table)
    .getAllByRole("row")
    .map((row) => within(row).queryAllByRole("cell").map((shown) => shown.textContent ?? ""))
    .filter((cells) => cells.length > 0);
}

test("a chosen sheet's columns show their types, and a mixed column says it's read as text", async () => {
  // DRIVN-60/AC-04
  const { sheet } = await openSheet("Orders");

  const columns = await within(sheet).findByRole("table", { name: "Columns" });

  expect(tableRows(columns)).toEqual([
    ["id", "number", "number"],
    ["Amount", "Mixed values, read as text", "number"],
  ]);
});

test("a sheet that isn't chosen says to choose it first", async () => {
  // DRIVN-60/AC-02
  const { sheet } = await openSheet("Customers");

  expect(await within(sheet).findByRole("alert")).toHaveTextContent("Choose this sheet to preview or profile it.");
  expect(within(sheet).queryByRole("table")).not.toBeInTheDocument();
});

test("a chosen sheet's preview shows its rows below its header", async () => {
  // DRIVN-60/AC-10
  const { sheet } = await openSheet("Orders");

  const preview = await within(sheet).findByRole("region", { name: "Preview" });

  const table = await within(preview).findByRole("table");
  expect(within(table).getAllByRole("columnheader").map((header) => header.textContent)).toEqual(["id", "Amount"]);
  expect(tableRows(table)).toEqual([
    ["1", "10"],
    ["2", "12.5"],
    ["3", "n/a"],
    ["4", "7"],
  ]);
  expect(fetchMock).toHaveBeenCalledWith("/api/sources/x1/sheets/s1/rows?offset=0");
});

function puts(url: string): unknown[] {
  return fetchMock.mock.calls
    .filter(([called, init]) => called === url && init?.method === "PUT")
    .map(([, init]) => JSON.parse(String(init.body)));
}

test("a corrected range and header are saved, and the columns and preview then use them", async () => {
  // DRIVN-60/AC-03
  const { user, sheet } = await openSheet("Orders");
  const range = await within(sheet).findByRole("textbox", { name: "Range" });
  expect(range).toHaveValue("A1:B5");
  expect(within(sheet).getByRole("checkbox", { name: "The first row holds column names" })).toBeChecked();

  await user.clear(range);
  await user.type(range, "B3:D6");
  await user.click(within(sheet).getByRole("button", { name: "Save settings" }));

  expect(await within(sheet).findByText("Settings saved. The columns and preview now use them.")).toBeInTheDocument();
  expect(puts("/api/sources/x1/sheets/s1/settings")).toEqual([{ range: "B3:D6", has_header: true }]);
  const columns = within(sheet).getByRole("table", { name: "Columns" });
  expect(tableRows(columns).map(([name]) => name)).toEqual(["region", "month", "total"]);
  const preview = within(sheet).getByRole("region", { name: "Preview" });
  expect(tableRows(await within(preview).findByRole("table", { name: "Preview" }))).toEqual([["North", "July", "120"]]);
  expect(within(sheet).getByRole("textbox", { name: "Range" })).toHaveValue("B3:D6");
});

test("a range the server refuses says why, and the form keeps what was entered", async () => {
  // DRIVN-60/AC-03
  const listed = fetchMock.getMockImplementation();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) =>
    init?.method === "PUT"
      ? Response.json(
          { detail: "Enter a range like B3:F200, from its top-left cell to its bottom-right cell." },
          { status: 422 },
        )
      : listed?.(url, init),
  );
  const { user, sheet } = await openSheet("Orders");
  const range = await within(sheet).findByRole("textbox", { name: "Range" });

  await user.clear(range);
  await user.type(range, "F200:B3");
  await user.click(within(sheet).getByRole("checkbox", { name: "The first row holds column names" }));
  await user.click(within(sheet).getByRole("button", { name: "Save settings" }));

  expect(await within(sheet).findByRole("alert")).toHaveTextContent(
    "Enter a range like B3:F200, from its top-left cell to its bottom-right cell.",
  );
  expect(range).toHaveValue("F200:B3");
  expect(range).toHaveAttribute("aria-invalid", "true");
  expect(within(sheet).getByRole("checkbox", { name: "The first row holds column names" })).not.toBeChecked();
  expect(tableRows(within(sheet).getByRole("table", { name: "Columns" })).map(([name]) => name)).toEqual([
    "id",
    "Amount",
  ]);
});

test("a save refused while a profile runs says so, and doesn't mark the range wrong", async () => {
  // DRIVN-60/AC-27
  const listed = fetchMock.getMockImplementation();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) =>
    init?.method === "PUT"
      ? Response.json(
          { detail: "A profile is running. Wait for it to finish, then save these settings again." },
          { status: 409 },
        )
      : listed?.(url, init),
  );
  const { user, sheet } = await openSheet("Orders");
  const range = await within(sheet).findByRole("textbox", { name: "Range" });

  await user.clear(range);
  await user.type(range, "B3:D6");
  await user.click(within(sheet).getByRole("button", { name: "Save settings" }));

  expect(await within(sheet).findByRole("alert")).toHaveTextContent(
    "A profile is running. Wait for it to finish, then save these settings again.",
  );
  expect(range).toHaveValue("B3:D6");
  expect(range).toHaveAttribute("aria-invalid", "false");
});

test("a corrected sheet stays chosen, under its new id", async () => {
  // DRIVN-60/AC-02 and AC-03: a correction saves the sheet anew, with a new id.
  const { user, sheet } = await openSheet("Orders");
  const range = await within(sheet).findByRole("textbox", { name: "Range" });
  await user.clear(range);
  await user.type(range, "B3:D6");
  await user.click(within(sheet).getByRole("button", { name: "Save settings" }));
  await within(sheet).findByText("Settings saved. The columns and preview now use them.");
  const workbook = screen.getByRole("region", { name: "sales.xlsx" });

  expect(within(workbook).getByRole("checkbox", { name: "Choose Orders" })).toBeChecked();
  await user.click(within(workbook).getByRole("button", { name: "Save selection" }));

  expect(await within(workbook).findByText("Selection saved.")).toBeInTheDocument();
  expect(puts("/api/sources/x1/sheets")).toEqual([{ sheet_ids: ["s3"] }]);
});

test("the range says how to enter one, and that DrivnX found it until it's corrected", async () => {
  // DRIVN-60/AC-03
  const { user, sheet } = await openSheet("Orders");
  const range = await within(sheet).findByRole("textbox", { name: "Range" });
  expect(range).toHaveAccessibleDescription(
    "From its top-left cell to its bottom-right cell, like B3:F200. Worked out automatically",
  );

  await user.clear(range);
  await user.type(range, "B3:D6");
  await user.click(within(sheet).getByRole("button", { name: "Save settings" }));
  await within(sheet).findByText("Settings saved. The columns and preview now use them.");

  expect(within(sheet).getByRole("textbox", { name: "Range" })).toHaveAccessibleDescription(
    "From its top-left cell to its bottom-right cell, like B3:F200.",
  );
});
