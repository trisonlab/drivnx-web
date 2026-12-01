import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useId, useState } from "react";
import {
  type Column,
  FileUnreadableError,
  getSheet,
  getSheetRows,
  RangeRefusedError,
  type SheetDetail,
  type Source,
  saveSheetSettings,
} from "./api";
import { SOURCES_QUERY } from "./DataExplorer";
import { Preview } from "./Preview";

/** The query for a sheet's details. */
export const sheetQuery = (sourceId: string, sheetId: string) => ["sheet", sourceId, sheetId];

type Changes = { range?: string; hasHeader?: boolean };

function failureMessage(error: Error): string {
  return error instanceof FileUnreadableError ? error.message : "DrivnX couldn't open this sheet. Start DrivnX again.";
}

function saveFailure(error: Error): string {
  return error instanceof FileUnreadableError
    ? error.message
    : "DrivnX couldn't save these settings. Start DrivnX again.";
}

function cellKind(column: Column): string {
  return column.physical_type === "mixed" ? "Mixed values, read as text" : column.physical_type;
}

/** A chosen sheet's typed columns (DRIVN-60 AC-04), its range and header (AC-03) and its rows (AC-10). */
export function SheetDetails({ sourceId, sheetId, name }: { sourceId: string; sheetId: string; name: string }) {
  const headingId = useId();
  const columnsId = useId();
  const id = useId();
  const queryClient = useQueryClient();
  // Only what the user has changed, so everything else follows the sheet after a save.
  const [changes, setChanges] = useState<Changes>({});
  const found = useQuery({ queryKey: sheetQuery(sourceId, sheetId), queryFn: () => getSheet(sourceId, sheetId) });
  const save = useMutation({
    mutationFn: (settings: { range: string; has_header: boolean }) => saveSheetSettings(sourceId, sheetId, settings),
    onSuccess: (saved: SheetDetail) => {
      setChanges({});
      // Saved as a new sheet: its details are these, and the workbook lists it under its new id.
      queryClient.setQueryData(sheetQuery(sourceId, saved.id), saved);
      queryClient.setQueryData<Source[]>(SOURCES_QUERY, (sources) =>
        sources?.map((source) =>
          source.id === sourceId && source.kind === "xlsx"
            ? {
                ...source,
                sheets: source.sheets.map((sheet) => (sheet.name === saved.name ? { ...sheet, id: saved.id } : sheet)),
              }
            : source,
        ),
      );
    },
  });

  const data = found.isError ? undefined : found.data;
  const range = changes.range ?? data?.range ?? "";
  const hasHeader = changes.hasHeader ?? data?.has_header ?? false;
  const rangeIsAutomatic = changes.range === undefined && data?.range_corrected === false;
  const rangeRefused = save.error instanceof RangeRefusedError;

  function change(next: Changes) {
    save.reset();
    setChanges({ ...changes, ...next });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ range, has_header: hasHeader });
  }

  return (
    <section aria-labelledby={headingId}>
      <h3 id={headingId}>{name}</h3>
      {found.isError && <p role="alert">{failureMessage(found.error)}</p>}
      {data && (
        <>
          <form onSubmit={submit} noValidate>
            <label htmlFor={`${id}-range`}>Range</label>
            <input
              id={`${id}-range`}
              type="text"
              value={range}
              aria-invalid={rangeRefused}
              aria-describedby={[
                `${id}-hint`,
                rangeIsAutomatic ? `${id}-automatic` : "",
                rangeRefused ? `${id}-failure` : "",
              ]
                .filter(Boolean)
                .join(" ")}
              onChange={(event) => change({ range: event.target.value })}
            />
            <p id={`${id}-hint`}>From its top-left cell to its bottom-right cell, like B3:F200.</p>
            {rangeIsAutomatic && <p id={`${id}-automatic`}>Worked out automatically</p>}
            <label className="settings-check">
              <input
                type="checkbox"
                checked={hasHeader}
                onChange={(event) => change({ hasHeader: event.target.checked })}
              />
              The first row holds column names
            </label>
            <button type="submit" disabled={save.isPending}>
              Save settings
            </button>
            {save.isError && (
              <p id={`${id}-failure`} role="alert">
                {saveFailure(save.error)}
              </p>
            )}
            {save.isSuccess && <p role="status">Settings saved. The columns and preview now use them.</p>}
          </form>
          <h4 id={columnsId}>Columns</h4>
          <div className="table-scroll">
            <table className="column-table" aria-labelledby={columnsId}>
              <thead>
                <tr>
                  <th scope="col">Column</th>
                  <th scope="col">Excel cells</th>
                  <th scope="col">Type</th>
                </tr>
              </thead>
              <tbody>
                {data.columns.map((column, index) => (
                  <tr key={index}>
                    <td>{column.name}</td>
                    <td>{cellKind(column)}</td>
                    <td>{column.normalised_type}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Preview sourceId={sourceId} objectId={sheetId} load={(offset) => getSheetRows(sourceId, sheetId, offset)} />
        </>
      )}
    </section>
  );
}
