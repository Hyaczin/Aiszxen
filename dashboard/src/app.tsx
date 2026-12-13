import { lazy, Suspense } from "react";
import { Loading, PageBoundary, PageHead } from "./components/page";
import { Shell } from "./components/shell";
import { Engagement } from "./pages/engagement";
import { Overview } from "./pages/overview";
import { Link, parse, paths, usePathname, type Route } from "./router";

const TargetArea = lazy(() => import("./pages/target-area"));
const Jobs = lazy(() => import("./pages/jobs"));
const Job = lazy(() => import("./pages/job"));

function Page({ route }: { route: Route }) {
  switch (route.page) {
    case "overview":
      return <Overview />;
    case "engagement":
      return <Engagement key={route.slug} slug={route.slug} />;
    case "jobs":
      return <Suspense fallback={<Loading what="the page" />}><Jobs key={route.slug} slug={route.slug} /></Suspense>;
    case "job":
      return <Suspense fallback={<Loading what="the page" />}><Job key={route.job} slug={route.slug} id={route.job} /></Suspense>;
    case "unknown":
      return (
        <PageHead title="Page not found">
          <p>This address does not belong to any page. <Link href={paths.overview()}>Go to Overview</Link></p>
        </PageHead>
      );
    default:
      return (
        <Suspense fallback={<Loading what="the page" />}>
          <TargetArea key={`${route.slug}/${route.target}`} page={route.page} slug={route.slug} target={route.target} />
        </Suspense>
      );
  }
}

export function App() {
  const route = parse(usePathname());
  return <Shell route={route}><PageBoundary><Page route={route} /></PageBoundary></Shell>;
}
