import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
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

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url: string) => {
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
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <App signedIn />
    </QueryClientProvider>,
  );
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
