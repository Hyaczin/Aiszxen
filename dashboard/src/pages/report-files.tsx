import { api, useResource } from "../api";
import { Literal } from "../components/marks";
import { Loaded } from "../components/page";
import { Table } from "../components/table";
import { bytes, list } from "../format";
import type { ReportFiles as Data } from "../types";
import { When } from "./engagement";

/**
 * Where the command line writes the report files of this target. These are the masked reports, not raw files,
 * so their names may be shown (contract, "report/location"). Nothing is written or downloaded here.
 */
export function ReportFiles({ slug, target }: { slug: string; target: string }) {
  const resource = useResource<Data>(api.reportFiles(slug, target));
  return (
    <Loaded resource={resource} what="the place of the report files" notFound="The place of the report files was not found.">
      {({ directory, consolidated_enabled, exists, files, generate_hint }) => (
        <>
          <p>Reports are written on the command line, not here. This is where they go on the machine that runs the server.</p>
          <div className="exact"><Literal value={directory || "Folder not supplied"} /></div>
          {consolidated_enabled === false && <p className="notice">Writing to this folder is turned off in the server's settings, so it may stay empty or out of date.</p>}
          {exists === false ? <p className="empty">This folder does not exist yet.</p> : !files ? <p className="empty">The list of files was not supplied.</p>
            : !list(files).length ? <p className="empty">No report files yet.</p> : (
              <Table caption="Report files" columns={["File", "Format", "Size", "Written"].map((label) => ({ label }))}
                rows={list(files).map((f, i) => ({
                  key: String(i),
                  cells: [<Literal value={f.name} />, <Literal value={f.format} />, typeof f.size === "number" ? bytes(f.size) : "Not supplied", <When at={f.modified} />],
                }))} />
            )}
          {generate_hint && <><p>To write them, run this on the command line:</p><div className="exact"><Literal value={generate_hint} /></div></>}
        </>
      )}
    </Loaded>
  );
}
