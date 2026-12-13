import { api, useResource } from "../api";
import { ScopeState } from "../components/marks";
import { AsOf, Loaded, PageHead } from "../components/page";
import { time } from "../format";
import { reportChecked } from "../report";
import { paths } from "../router";
import type { Report } from "../types";
import { Evidence } from "./evidence";
import { Results } from "./results";
import { Target } from "./target";

const titles = { target: "", results: "Results", evidence: "Evidence" };

/** Target, Results and Evidence read one copy of the report, so they always agree with each other. */
export default function TargetArea({ page, slug, target }: { page: "target" | "results" | "evidence"; slug: string; target: string }) {
  const resource = useResource<Report>(api.report(slug, target));
  const report = resource.data;
  const trail = [
    { href: paths.overview(), label: "Engagements" },
    { href: paths.engagement(slug), label: report?.engagement?.name || slug },
    ...(page === "target" ? [] : [{ href: paths.target(slug, target), label: target }]),
  ];
  return (
    <>
      <PageHead key={page} title={titles[page] || target} mono={page === "target"} trail={trail}>
        {report && <p className="lead"><ScopeState scope={report.scope?.state} checked={reportChecked(report)} /></p>}
        <AsOf resource={resource} />
        {report?.meta?.generated_at && <p className="note">Report generated {time(report.meta.generated_at)}. Masked by the redactor.</p>}
      </PageHead>
      <Loaded resource={resource} what="the report" notFound="This target is not in the engagement.">
        {(data) =>
          page === "target" ? <Target report={data} slug={slug} target={target} />
            : page === "results" ? <Results report={data} slug={slug} target={target} />
            : <Evidence report={data} slug={slug} target={target} />}
      </Loaded>
    </>
  );
}
