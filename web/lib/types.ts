// TypeScript mirror of the API contract (CONTRACT.md §5, §10 and §11). Change it only together
// with CONTRACT.md, in a [contract] PR.

export type Route = "chat" | "clarify" | "retrieve" | "out_of_scope";
export type HelpMode = "explain" | "hint" | "full_solution" | "debug";
export type DocType = "book" | "explanation" | "guideline" | "problem";
export type Section = "statement" | "hint_1" | "hint_2" | "hint_3" | "solution" | "explanation" | "body";
export type ReviewAction = "approve" | "edit" | "revise";
export type GateChoice = "hint" | "full";

export interface CodeCheck { ran: boolean; ok: boolean | null; errors: string; blocks: number }

export interface SourceRef {
  n: number; chunk_id: string; title: string; heading: string;
  section: Section; source_id: string; doc_type: DocType; page_start: number | null;
}

export interface StateSummary {
  route: Route | null; route_confidence: number; help_mode: HelpMode | null;
  hint_level: number; retry_count: number; max_retries: number; max_hint_level: number;
  low_confidence: boolean; code_check: CodeCheck | Record<string, never>;
}

export interface ClarificationPayload { kind: "clarification"; question: string; clarifying_question: string }
export interface SolutionGatePayload { kind: "solution_gate"; problem: string; hint_level: number }
export interface ReviewPayload {
  kind: "review"; answer: string; sources: SourceRef[]; help_mode: HelpMode;
  code_check: CodeCheck; low_confidence: boolean; retry_count: number;
}
export type PausePayload = ClarificationPayload | SolutionGatePayload | ReviewPayload;

export type ResumeValue =
  | { clarification: string }
  | { choice: GateChoice }
  | { action: "approve" }
  | { action: "edit"; edited_answer: string }
  | { action: "revise"; feedback: string };

export type SSEEvent =
  | { event: "node"; data: { node: string; trace: string; summary: StateSummary; update: Record<string, unknown> } }
  | { event: "interrupt"; data: PausePayload }
  | { event: "done"; data: { answer: string; sources: SourceRef[]; summary: StateSummary } }
  | { event: "error"; data: { message: string; node: string | null } };

export interface StateResponse { summary: StateSummary; next: string[]; pending: PausePayload | null; trace: string[] }
