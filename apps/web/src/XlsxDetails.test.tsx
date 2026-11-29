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

// DRIVN-60's `sales.xlsx`, as the API sends it once connected (DRIVN-66). Its chart sheet
// `Trend` holds no cells, so the API doesn't list it.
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
    { id: "s2", name: "Customers", hidden: true, chosen: false },
  ],
};

// A second workbook, so the details have another one to show.
const budget = {
  ...sales,
  id: "x2",
  name: "budget.xlsx",
  path: "/data/budget.xlsx",
  sheets: [{ id: "b1", name: "Plan", hidden: false, chosen: true }],
};

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    if (init?.method === "PUT" && url === "/api/sources/x1/sheets") {
      const { sheet_ids } = JSON.parse(String(init.body)) as { sheet_ids: string[] };
      return Response.json({
        ...sales,
        sheets: sales.sheets.map((sheet) => ({ ...sheet, chosen: sheet_ids.includes(sheet.id) })),
      });
    }
    if (url === "/api/workspace") {
      return Response.json(workspace);
    }
    if (url === "/api/sources") {
      return Response.json([sales]);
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

function puts(url: string): unknown[] {
  return fetchMock.mock.calls
    .filter(([called, init]) => called === url && init?.method === "PUT")
    .map(([, init]) => JSON.parse(String(init.body)));
}

test("the Data Explorer lists a workbook's sheets in workbook order, hidden ones marked", async () => {
  // DRIVN-60/AC-01
  renderApp();

  const explorer = await screen.findByRole("navigation", { name: "Data Explorer" });
  const workbook = (await within(explorer).findByRole("button", { name: "sales.xlsx" })).closest("li");
  expect(workbook).not.toBeNull();
  const sheets = within(workbook as HTMLElement).getAllByRole("listitem");
  expect(sheets.map((sheet) => sheet.textContent)).toEqual(["Orders", "Customers (hidden)"]);
});

test("a workbook's details tick the chosen sheets, and only Orders starts chosen", async () => {
  // DRIVN-60/AC-01
  renderApp();

  const details = await screen.findByRole("region", { name: "sales.xlsx" });
  expect(within(details).getByText("/data/sales.xlsx")).toBeInTheDocument();
  expect(within(details).getByRole("checkbox", { name: "Choose Orders" })).toBeChecked();
  expect(within(details).getByRole("checkbox", { name: "Choose Customers" })).not.toBeChecked();
  const sheets = within(details).getAllByRole("listitem");
  expect(sheets.map((sheet) => sheet.textContent?.trim())).toEqual(["Orders", "Customers · Hidden"]);
  // A CSV's read settings mean nothing for a workbook.
  expect(details).not.toHaveTextContent(/delimiter|encoding/i);
});

test("choosing a hidden sheet too and saving keeps both chosen", async () => {
  // DRIVN-60/AC-02
  const user = renderApp();
  const details = await screen.findByRole("region", { name: "sales.xlsx" });

  await user.click(within(details).getByRole("checkbox", { name: "Choose Customers" }));
  await user.click(within(details).getByRole("button", { name: "Save selection" }));

  expect(await within(details).findByRole("status")).toHaveTextContent("Selection saved.");
  expect(puts("/api/sources/x1/sheets")).toEqual([{ sheet_ids: ["s1", "s2"] }]);
  expect(within(details).getByRole("checkbox", { name: "Choose Orders" })).toBeChecked();
  expect(within(details).getByRole("checkbox", { name: "Choose Customers" })).toBeChecked();
});

test("a selection the server refuses says why", async () => {
  // DRIVN-60/AC-02: a sheet listed before the workbook changed may no longer be one of its sheets.
  const listed = fetchMock.getMockImplementation();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) =>
    init?.method === "PUT"
      ? Response.json({ detail: "Some of these aren't sheets of this workbook." }, { status: 422 })
      : listed?.(url, init),
  );
  const user = renderApp();
  const details = await screen.findByRole("region", { name: "sales.xlsx" });

  await user.click(within(details).getByRole("button", { name: "Save selection" }));

  expect(await within(details).findByRole("alert")).toHaveTextContent("Some of these aren't sheets of this workbook.");
  expect(within(details).queryByRole("status")).not.toBeInTheDocument();
});

test("each workbook's details show its own saved choice", async () => {
  // DRIVN-60/AC-02
  const listed = fetchMock.getMockImplementation();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) =>
    url === "/api/sources" ? Response.json([sales, budget]) : listed?.(url, init),
  );
  const user = renderApp();
  const explorer = await screen.findByRole("navigation", { name: "Data Explorer" });
  const details = await screen.findByRole("region", { name: "sales.xlsx" });
  await user.click(within(details).getByRole("checkbox", { name: "Choose Customers" }));
  await user.click(within(details).getByRole("button", { name: "Save selection" }));
  await within(details).findByRole("status");

  await user.click(within(explorer).getByRole("button", { name: "budget.xlsx" }));

  const other = await screen.findByRole("region", { name: "budget.xlsx" });
  expect(within(other).getByRole("checkbox", { name: "Choose Plan" })).toBeChecked();

  await user.click(within(explorer).getByRole("button", { name: "sales.xlsx" }));

  const again = await screen.findByRole("region", { name: "sales.xlsx" });
  expect(within(again).getByRole("checkbox", { name: "Choose Customers" })).toBeChecked();
});
