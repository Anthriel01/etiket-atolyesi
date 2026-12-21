import { Annotator } from "./Annotator";
import { ProjectList } from "./ProjectList";

export function ImagesPage({ projectId }: { projectId?: string }) {
  return projectId ? <Annotator key={projectId} projectId={projectId} /> : <ProjectList />;
}
