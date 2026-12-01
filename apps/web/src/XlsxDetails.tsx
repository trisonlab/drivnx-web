import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useId, useState } from "react";
import { ConnectionRefusedError, chooseSheets, type Source, type XlsxSource } from "./api";
import { SOURCES_QUERY } from "./DataExplorer";
import { SheetDetails } from "./SheetDetails";
import { fileSize } from "./sourceFormat";

function failureMessage(error: Error): string {
  return error instanceof ConnectionRefusedError
    ? error.message
    : "DrivnX couldn't save this selection. Start DrivnX again.";
}

/** A workbook and its worksheets in workbook order, the chosen ones ticked (DRIVN-60 AC-01, AC-02). */
export function XlsxDetails({ source }: { source: XlsxSource }) {
  const headingId = useId();
  const queryClient = useQueryClient();
  // By name, as a sheet whose settings are saved gets a new id (DRIVN-67). A workbook's sheet names are unique.
  const [chosen, setChosen] = useState(() => new Set(source.sheets.filter((sheet) => sheet.chosen).map(({ name }) => name)));
  const [openedName, setOpenedName] = useState<string | null>(null);
  const opened = source.sheets.find((sheet) => sheet.name === openedName);
  const save = useMutation({
    // In workbook order, which is the order the user sees.
    mutationFn: () => chooseSheets(source.id, source.sheets.filter(({ name }) => chosen.has(name)).map(({ id }) => id)),
    onSuccess: (saved: XlsxSource) => {
      queryClient.setQueryData<Source[]>(SOURCES_QUERY, (sources) =>
        sources?.map((each) => (each.id === saved.id ? saved : each)),
      );
    },
  });

  function choose(name: string, checked: boolean) {
    const next = new Set(chosen);
    if (checked) {
      next.add(name);
    } else {
      next.delete(name);
    }
    setChosen(next);
    save.reset();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <section className="source-details" aria-labelledby={headingId}>
      <h2 id={headingId}>{source.name}</h2>
      {!source.available && (
        <p role="status">
          DrivnX can't find this file. It may have moved or been deleted. What is shown here is from
          when it was connected.
        </p>
      )}
      <dl className="source-facts">
        <dt>Path</dt>
        <dd>{source.path}</dd>
        <dt>Size</dt>
        <dd>{fileSize(source.size_bytes)}</dd>
        <dt>Modified</dt>
        <dd>{new Date(source.modified_at).toLocaleString()}</dd>
      </dl>
      <form aria-label="Choose what to profile" onSubmit={submit}>
        <h3>Sheets</h3>
        <ul className="object-list">
          {source.sheets.map((sheet) => (
            <li key={sheet.id}>
              <input
                type="checkbox"
                aria-label={`Choose ${sheet.name}`}
                checked={chosen.has(sheet.name)}
                onChange={(event) => choose(sheet.name, event.target.checked)}
              />{" "}
              <button type="button" className="object-name" onClick={() => setOpenedName(sheet.name)}>
                {sheet.name}
              </button>
              {sheet.hidden && <span className="unavailable"> · Hidden</span>}
            </li>
          ))}
        </ul>
        {save.isError && <p role="alert">{failureMessage(save.error)}</p>}
        {save.isSuccess && <p role="status">Selection saved.</p>}
        <button type="submit" disabled={save.isPending}>
          Save selection
        </button>
      </form>
      {opened && <SheetDetails key={opened.name} sourceId={source.id} sheetId={opened.id} name={opened.name} />}
    </section>
  );
}
