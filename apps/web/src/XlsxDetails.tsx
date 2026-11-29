import { useId } from "react";
import type { XlsxSource } from "./api";
import { fileSize } from "./sourceFormat";

/** A workbook and its worksheets in workbook order, the chosen ones ticked (DRIVN-60 AC-01). */
export function XlsxDetails({ source }: { source: XlsxSource }) {
  const headingId = useId();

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
      <h3>Sheets</h3>
      <ul className="object-list">
        {source.sheets.map((sheet) => (
          <li key={sheet.id}>
            {/* Read-only until choosing is saved (AC-02). */}
            <input type="checkbox" aria-label={`Choose ${sheet.name}`} checked={sheet.chosen} readOnly />{" "}
            {sheet.name}
            {sheet.hidden && <span className="unavailable"> · Hidden</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
