export type AiMode = "off" | "external" | "local";

export type Workspace = {
  location: string;
  name: string | null;
  ai_mode: AiMode;
  setup_complete: boolean;
};

const WORKSPACE_PATH = "/api/workspace";

export class InvalidInputError extends Error {}

async function workspaceFrom(response: Response): Promise<Workspace> {
  if (response.status === 422) {
    throw new InvalidInputError();
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export async function getWorkspace(): Promise<Workspace> {
  return workspaceFrom(await fetch(WORKSPACE_PATH));
}

export async function saveWorkspace(settings: { name: string; ai_mode: AiMode }): Promise<Workspace> {
  return workspaceFrom(
    await fetch(WORKSPACE_PATH, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    }),
  );
}

export type Column = {
  name: string;
  physical_type: string;
  normalised_type: string;
};

export type CsvSource = {
  id: string;
  kind: "csv";
  name: string;
  path: string;
  delimiter: string;
  encoding: string;
  has_header: boolean;
  skip_lines: number | null;
  size_bytes: number;
  modified_at: string;
  available: boolean;
  columns: Column[];
};

// What a Parquet file's metadata says, never a statistic's minimum or maximum (DRIVN-61).
export type ParquetSource = {
  id: string;
  kind: "parquet";
  name: string;
  path: string;
  size_bytes: number;
  modified_at: string;
  available: boolean;
  row_count: number;
  row_group_count: number;
  created_by: string | null;
  columns: Column[];
};

// A workbook's worksheets in workbook order; a chart sheet holds no cells, so it isn't one (DRIVN-66).
export type Sheet = {
  id: string;
  name: string;
  hidden: boolean;
  chosen: boolean;
};

export type XlsxSource = {
  id: string;
  kind: "xlsx";
  name: string;
  path: string;
  size_bytes: number;
  modified_at: string;
  available: boolean;
  sheets: Sheet[];
};

export type TlsMode = "prefer" | "require" | "verify-full";

// How long a password is kept, which the screen tells the user (DRIVN-45 AC-04, AC-05).
export const UNTIL_STOP = "until_stop";
export const CREDENTIAL_STORE = "credential_store";

export type PostgresSource = {
  id: string;
  kind: "postgres";
  // The database's name.
  name: string;
  host: string;
  port: number;
  database: string;
  user: string;
  tls_mode: TlsMode;
  ca_path: string | null;
  // In the OS credential store, or until DrivnX stops where there is none.
  password_kept: typeof UNTIL_STOP | typeof CREDENTIAL_STORE;
  // After a restart, until the user gives the password again.
  password_needed: boolean;
  // What the server said, once connected since DrivnX started.
  server_version: string | null;
  encrypted: boolean | null;
};

export type Source = CsvSource | ParquetSource | XlsxSource | PostgresSource;

const SOURCES_PATH = "/api/sources";

export async function getSources(): Promise<Source[]> {
  const response = await fetch(SOURCES_PATH);
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** The server refused this path, and may say why in words written for the user. */
export class RefusedPathError extends Error {
  readonly reason: string | null;

  constructor(reason: string | null) {
    super(reason ?? "Refused");
    this.reason = reason;
  }
}

export async function connectSource(path: string): Promise<CsvSource | ParquetSource> {
  const response = await fetch(SOURCES_PATH, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path }),
  });
  if (response.status === 422) {
    const { detail } = await response.json();
    throw new RefusedPathError(typeof detail === "string" ? detail : null);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** Each detail of a PostgreSQL connection, never a connection string (DRIVN-45 AC-01). */
export type ConnectionChoice = {
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
  tls_mode: TlsMode;
  // Only with verify-full.
  ca_path?: string;
};

export type ServerFacts = { server_version: string; encrypted: boolean };

/** DrivnX couldn't connect, and the message says why in words written for the user. */
export class ConnectionRefusedError extends Error {}

const FIELD_LABELS: Record<string, string> = {
  "body.host": "Host",
  "body.port": "Port",
  "body.database": "Database",
  "body.user": "User",
  "body.password": "Password", // pragma: allowlist secret, ai-skills: allow (a field's label)
  "body.tls_mode": "TLS mode",
  "body.ca_path": "CA certificate file",
};

/** The server's reason, or the fields its validation refused, named as the form names them. */
function refusal(detail: string | { field: string }[]): string {
  if (typeof detail === "string") {
    return detail;
  }
  const labels = [...new Set(detail.map(({ field }) => FIELD_LABELS[field]).filter(Boolean))];
  return labels.length > 0
    ? `Check these fields: ${labels.join(", ")}.`
    : "DrivnX couldn't use these details. Check them and try again.";
}

async function connectedFrom<T>(response: Response): Promise<T> {
  // 409: the connection is saved already with other settings, which can't be changed yet.
  if (response.status === 422 || response.status === 409) {
    const { detail } = await response.json();
    throw new ConnectionRefusedError(refusal(detail));
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export async function testConnection(choice: ConnectionChoice): Promise<ServerFacts> {
  const response = await fetch(`${SOURCES_PATH}/postgres/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(choice),
  });
  return connectedFrom(response);
}

export async function saveConnection(choice: ConnectionChoice): Promise<PostgresSource> {
  const response = await fetch(`${SOURCES_PATH}/postgres`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(choice),
  });
  return connectedFrom(response);
}

/** After a restart: the server must take the password before DrivnX keeps it. */
export async function givePassword(sourceId: string, password: string): Promise<PostgresSource> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  return connectedFrom(response);
}

/** On opening a source whose password DrivnX has, from the credential store after a restart: the
 * server's version and encryption. A refusal says why (DRIVN-45 AC-04, AC-06). */
export async function connectStored(sourceId: string): Promise<PostgresSource> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/connect`, { method: "POST" });
  return connectedFrom(response);
}

export type ObjectKind = "table" | "partitioned_table" | "view" | "materialized_view";

/** A table or view as the last listing found it (DRIVN-45 AC-08). */
export type DatabaseObject = {
  id: string;
  name: string;
  kind: ObjectKind;
  // The server's estimate, null where it has none: a view, or never analysed.
  estimated_rows: number | null;
  readable: boolean;
  // False for a materialized view never refreshed, which can't be read.
  populated: boolean;
  chosen: boolean;
};

export type ObjectsList = {
  // Null until the database's objects are first listed.
  discovered_at: string | null;
  schemas: { name: string; objects: DatabaseObject[] }[];
};

export async function getObjects(sourceId: string): Promise<ObjectsList> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/objects`);
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** List the database again, as it is now (AC-08, AC-13). A failure says why. */
export async function refreshObjects(sourceId: string): Promise<ObjectsList> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/discover`, { method: "POST" });
  return connectedFrom(response);
}

export type ObjectColumn = {
  name: string;
  physical_type: string;
  normalised_type: string;
  allows_nulls: boolean;
};

export type DeclaredKey = {
  kind: "primary_key" | "unique" | "foreign_key";
  name: string;
  // In the key's order.
  columns: string[];
  // What a foreign key references, by name.
  references: { schema: string; object: string; columns: string[] } | null;
};

export type ObjectDetail = DatabaseObject & { schema: string; columns: ObjectColumn[]; keys: DeclaredKey[] };

export const NO_LONGER_LISTED = "This object is no longer listed. Refresh the list.";

/** The object is no longer listed: a refresh replaced or dropped it. */
export class ObjectGoneError extends Error {}

/** An object's columns and declared keys, as the last listing found them (AC-09). */
export async function getObject(sourceId: string, objectId: string): Promise<ObjectDetail> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/objects/${objectId}`);
  if (response.status === 404) {
    throw new ObjectGoneError("Gone");
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** Choose exactly these objects to profile (AC-11). A refusal says why. */
export async function saveSelection(sourceId: string, objectIds: string[]): Promise<ObjectsList> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/selection`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ object_ids: objectIds }),
  });
  return connectedFrom(response);
}

/** Choose exactly these sheets of a workbook to preview and profile (DRIVN-60 AC-02). A refusal says why. */
export async function chooseSheets(sourceId: string, sheetIds: string[]): Promise<XlsxSource> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/sheets`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sheet_ids: sheetIds }),
  });
  return connectedFrom(response);
}

// A chosen sheet's range and header, the user's or found by DrivnX, and its typed columns (DRIVN-67).
export type SheetDetail = Sheet & {
  range: string;
  range_corrected: boolean;
  has_header: boolean;
  // A column of more than one kind of cell has the physical type "mixed".
  columns: Column[];
};

/** A chosen sheet's details. A refusal, such as a sheet that isn't chosen, says why (DRIVN-60 AC-02). */
export async function getSheet(sourceId: string, sheetId: string): Promise<SheetDetail> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/sheets/${sheetId}`);
  if (response.status === 404 || response.status === 409) {
    const { detail } = await response.json();
    throw new FileUnreadableError(detail);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export type Cell = { value: string | null; cut: boolean };

export type RowsPage = {
  columns: Cell[];
  rows: Cell[][];
  offset: number;
  has_next: boolean;
  skipped_lines: number;
};

/** The file can't answer right now. The message is written for the user. */
export class FileUnreadableError extends Error {}

export async function getRows(sourceId: string, offset: number): Promise<RowsPage> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/rows?offset=${offset}`);
  if (response.status === 409) {
    const { detail } = await response.json();
    throw new FileUnreadableError(detail);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** A page of a chosen database object's rows, read from the database (DRIVN-45 AC-12). A failure says why. */
export async function getObjectRows(sourceId: string, objectId: string, offset: number): Promise<RowsPage> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/objects/${objectId}/rows?offset=${offset}`);
  if (response.status === 404) {
    throw new ObjectGoneError(NO_LONGER_LISTED);
  }
  // The password is needed or refused, or the object changed since it was listed: the server says.
  return connectedFrom(response);
}

/** A page of a chosen sheet's rows, read from the file and never saved (DRIVN-60 AC-10). A refusal says why. */
export async function getSheetRows(sourceId: string, sheetId: string, offset: number): Promise<RowsPage> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/sheets/${sheetId}/rows?offset=${offset}`);
  if (response.status === 404 || response.status === 409) {
    const { detail } = await response.json();
    throw new FileUnreadableError(detail);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** The range entered isn't one (DRIVN-60 AC-03). The message is written for the user. */
export class RangeRefusedError extends FileUnreadableError {}

/** Correct a chosen sheet's range and header. It's saved as a new sheet, whose details come back with its new id
 * (DRIVN-60 AC-03). A refusal says why. */
export async function saveSheetSettings(
  sourceId: string,
  sheetId: string,
  settings: { range: string; has_header: boolean },
): Promise<SheetDetail> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/sheets/${sheetId}/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
  if (response.status === 422) {
    const { detail } = await response.json();
    throw new RangeRefusedError(typeof detail === "string" ? detail : "DrivnX couldn't save these settings.");
  }
  if (response.status === 404 || response.status === 409) {
    const { detail } = await response.json();
    throw new FileUnreadableError(detail);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export type SourceSettingsChoice = {
  has_header: boolean;
  delimiter: string;
  encoding: string;
  skip_lines: number | null;
};

export async function saveSourceSettings(sourceId: string, settings: SourceSettingsChoice): Promise<CsvSource> {
  const response = await fetch(`${SOURCES_PATH}/${sourceId}/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
  if (response.status === 409 || response.status === 422 || response.status === 503) {
    const { detail } = await response.json();
    throw new FileUnreadableError(typeof detail === "string" ? detail : "DrivnX couldn't save these settings.");
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export type ProfileRun = {
  id: string;
  source_id: string;
  mode: "fast" | "full";
  status: "running" | "completed" | "cancelled" | "failed" | "interrupted";
  started_at: string;
  ended_at: string | null;
  current_settings: boolean;
  // Why it failed, when DrivnX knows. Not kept across a restart.
  failure: string | null;
  // The object a database's running run is reading, as `schema.object` (DRIVN-45 AC-17).
  current_object?: string | null;
  // Whether a database run's role could only read its objects (DRIVN-45 AC-16); null for a
  // file's run.
  read_only?: boolean | null;
  // A database run's objects as `schema.object`, in the order it read them (DRIVN-45 AC-31);
  // null for a file's run.
  object_names?: string[] | null;
};

export type MaskedPattern = { pattern: string; count: number; cut: boolean };

export type Metric = {
  // A database run's object, as `schema.object`; null for a file's run.
  object?: string | null;
  column: string | null;
  metric: string;
  value: number | MaskedPattern[];
  scope: "full" | "sample" | "metadata";
  precision: "exact" | "approximate";
};

export type ProfileRunDetail = ProfileRun & {
  metrics: Metric[];
  // Whether the file's size or modified time differs from the run's now (AC-37), or `null` when
  // the file can't be looked at.
  file_changed: boolean | null;
  // A database run's objects, or a workbook run's sheets, each with how its rows were read
  // (DRIVN-45 AC-18, DRIVN-60 AC-11).
  objects?: {
    object: string;
    // Its schema and name apart, which its values are asked for by (DRIVN-56). A sheet has no
    // schema (DRIVN-68).
    schema: string | null;
    name: string;
    method: "page_sample" | "whole" | "first_rows" | "view_first_rows" | "full";
    // A full profile stopped reading it at its time limit, so it has no results (DRIVN-45 AC-20).
    stopped_at_time_limit?: boolean;
    // On a full profile, how its fast reading read the rows its masked patterns are from.
    patterns_from?: { method: "page_sample" | "whole" | "first_rows" | "view_first_rows"; rows: number } | null;
    // A refresh has since found it gone, or with other columns, so its results are out of date
    // (DRIVN-45 AC-32).
    out_of_date?: boolean;
  }[];
};

const PROFILE_RUNS_PATH = "/api/profile-runs";

export async function getProfileRuns(): Promise<ProfileRun[]> {
  const response = await fetch(PROFILE_RUNS_PATH);
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export async function getProfileRun(runId: string): Promise<ProfileRunDetail> {
  const response = await fetch(`${PROFILE_RUNS_PATH}/${runId}`);
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export type ColumnValues = {
  profile_run_id: string;
  column: string;
  // The part of the file or the object read, as a metric's scope says it.
  scope: "full" | "sample";
  // A database run's object, its kind, and how its rows were read (DRIVN-56).
  object?: string;
  kind?: string;
  method?: NonNullable<ProfileRunDetail["objects"]>[number]["method"];
  rows_read: number;
  computed_at: string;
  minimum: Cell | null;
  maximum: Cell | null;
  frequent: { value: Cell; count: number }[];
  // Values above `low` up to `high`. The first bucket holds the minimum too.
  histogram: { low: Cell; high: Cell; count: number }[] | null;
  mean: Cell | null;
  median: Cell | null;
  standard_deviation: Cell | null;
  // The most frequent values that don't fit the column's type, or null where the run counts none, as for a typed
  // file or a database (DRIVN-74 AC-16).
  not_fitting: { value: Cell; count: number }[] | null;
};

/** Computed now from the file, or a database run's object `of`, and never saved (ADR 0004).
 * `confirmed` is the extra confirmation a possibly-sensitive column needs (AC-29). */
export async function getColumnValues(
  runId: string,
  column: string,
  confirmed: boolean,
  of?: { schema: string | null; name: string },
): Promise<ColumnValues> {
  const params = new URLSearchParams({
    column,
    ...(of?.schema && { schema: of.schema }),
    ...(of && { object: of.name }),
    ...(confirmed && { confirmed: "true" }),
  });
  const response = await fetch(`${PROFILE_RUNS_PATH}/${runId}/values?${params}`);
  // A database that couldn't be read is a 422, with the connector's reason (DRIVN-56).
  if (response.status === 404 || response.status === 409 || response.status === 422) {
    const { detail } = await response.json();
    throw new FileUnreadableError(detail);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** The server wouldn't start this run. The message is written for the user. */
export class RunRefusedError extends Error {}

/** What the role a database is profiled with could change in the chosen objects, as `schema.object`
 * (DRIVN-45 AC-16). DrivnX itself only reads. */
export type WriteAccess = {
  role: string;
  superuser: boolean;
  objects: { object: string; privileges: string[] }[];
  chosen: string[];
};

/** The run starts only once the user confirms this write access. */
export class WriteAccessError extends RunRefusedError {
  constructor(
    message: string,
    readonly writeAccess: WriteAccess,
  ) {
    super(message);
  }
}

export type Finding = {
  id: string;
  profile_run_id: string;
  kind: string;
  interpretation: string;
  why_it_matters: string;
  recommended_action: string;
  state: "inferred";
  // A database run's finding is of one object, as `schema.object`; null for a file's run.
  object?: string | null;
  // The observations it cites, with the column's current name.
  evidence: Metric[];
};

export async function getFindings(runId: string): Promise<Finding[]> {
  const response = await fetch(`/api/findings?profile_run_id=${encodeURIComponent(runId)}`);
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

export async function cancelProfile(runId: string): Promise<ProfileRun> {
  const response = await fetch(`${PROFILE_RUNS_PATH}/${runId}/cancel`, { method: "POST" });
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}

/** `writeAccess` is what a refusal showed the user, who confirmed it (DRIVN-45 AC-16). */
export async function startProfile(
  sourceId: string,
  mode: ProfileRun["mode"],
  writeAccess?: WriteAccess,
  // A database's full profile: each object's limit (DRIVN-45 AC-20).
  timeLimitMinutes?: number,
): Promise<ProfileRun> {
  const response = await fetch(PROFILE_RUNS_PATH, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source_id: sourceId,
      mode,
      ...(writeAccess && { write_access: writeAccess }),
      ...(timeLimitMinutes !== undefined && { time_limit_minutes: timeLimitMinutes }),
    }),
  });
  if (response.status === 409 || response.status === 503) {
    const { detail } = await response.json();
    // A database whose role could change the chosen objects, which the user confirms (AC-16).
    if (typeof detail === "object" && detail.write_access) {
      throw new WriteAccessError(detail.message, detail.write_access);
    }
    throw new RunRefusedError(detail);
  }
  if (!response.ok) {
    throw new Error(`The server answered ${response.status}`);
  }
  return response.json();
}
