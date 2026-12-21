export type Status = "open" | "done" | "flagged";

export type Source = {
  id: string;
  kind: string;
  path: string;
  label: string;
  text_field: string | null;
  instant: boolean;
  total: number;
  done: number;
  flagged: number;
  pending: number;
  error: string | null;
};

export type Item = {
  index: number;
  key: string;
  title: string;
  preview: string;
  duration: number | null;
  status: Status;
  pending: boolean;
};

export type TimedWord = { text: string; start: number; end: number };

export type AudioRecord = {
  index: number;
  key: string;
  title: string;
  text: string;
  file_text: string;
  duration: number | null;
  words: TimedWord[];
  status: Status;
  pending: boolean;
};

export type Peaks = { duration: number; rate: number; peaks: number[] };

export type Candidate = {
  kind: string;
  path: string;
  label: string;
  records: number;
  text_fields: string[];
  text_field: string | null;
};
