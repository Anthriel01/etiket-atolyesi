import { megabytes, type Job } from "@/lib/transfer";
import { Progress } from "./Progress";

export function TransferStatus({ job, error, onCancel }: { job: Job | null; error: string | null; onCancel: () => void }) {
  if (error) return <p role="alert" className="mt-2 text-flag">{error}</p>;
  if (job?.state === "cancelled") return <p className="mt-2 text-muted">Aktarım iptal edildi.</p>;
  if (job?.state !== "running") return null;
  return (
    <div className="mt-2">
      <div className="mb-1 flex items-center justify-between text-[14px] text-muted">
        {job.total ? `${megabytes(job.done)} / ${megabytes(job.total)}` : "Dosyalar sayılıyor"}
        <button type="button" className="btn btn-quiet h-7 px-2" onClick={onCancel}>
          İptal
        </button>
      </div>
      <Progress done={job.done} total={job.total} />
    </div>
  );
}
