import { http, url } from "@/lib/api";
import type { Finding } from "@/ui/ScanDialog";
import type { Group, ImageInfo, ImageItem, Labels, Project } from "../model/types";

const root = "/images/projects";
const of = (id: string, tail: string) => `${root}/${encodeURIComponent(id)}/${tail}`;

export type ExportFormat = "yolo" | "coco";
export type SplitBy = "none" | "video" | "mixed";
export type ExportResult = { folder: string; images: number; val: number; notes: string[]; extra_bytes: number };
/** `made` is in seconds. `name` is empty for exports made before they had names. */
export type PastExport = { name: string; format: ExportFormat; folder: string; images: number; made: number };
export type Video = { video: string; images: number; usable: number };
export type Filled = { start: string; images: { name: string; revision: number }[]; objects: number; unmatched: number };

export const imagesApi = {
  projects: (s?: AbortSignal) => http.get<Project[]>(url(root), s),
  createProject: (path: string, label: string) => http.post<Project>(url(root), { path, label }),
  removeProject: (id: string) => http.del(url(`${root}/${encodeURIComponent(id)}`)),
  images: (id: string, s?: AbortSignal) => http.get<ImageItem[]>(url(of(id, "images")), s),
  groups: (id: string, s?: AbortSignal) => http.get<Group[]>(url(of(id, "groups")), s),
  saveGroups: (id: string, groups: Group[]) => http.put<Group[]>(url(of(id, "groups")), groups),
  image: (id: string, name: string, s?: AbortSignal) => http.get<ImageInfo>(url(of(id, "image"), { name }), s),
  saveLabels: (id: string, name: string, labels: Labels) => http.put<Labels>(url(of(id, "image"), { name }), labels),
  fileUrl: (id: string, name: string) => url(of(id, "file"), { name }),
  upload: (id: string, files: File[]) => {
    const form = new FormData();
    for (const f of files) form.append("files", f, f.name);
    return http.post<{ name: string }[]>(url(of(id, "upload")), form);
  },
  videos: (id: string, s?: AbortSignal) => http.get<Video[]>(url(of(id, "videos")), s),
  checks: (id: string, s?: AbortSignal) => http.get<Finding[]>(url(of(id, "checks")), s),
  fill: (id: string, end: string) => http.post<Filled>(url(of(id, "fill")), { end }),
  exports: (id: string, s?: AbortSignal) => http.get<PastExport[]>(url(of(id, "exports")), s),
  export: (id: string, format: ExportFormat, name: string, split: SplitBy, share: number) =>
    http.post<ExportResult>(url(of(id, "export")), { format, name, split, share }),
};
