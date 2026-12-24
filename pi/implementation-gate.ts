// As of 2026-11-04: user-requested 15-second review before local implementation.
// Existing formal plan, publish, destructive-action and production approvals still apply.
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { randomUUID } from 'node:crypto';
import { Type } from '@earendil-works/pi-ai';
import { defineTool, type ExtensionAPI, type ExtensionContext } from '@earendil-works/pi-coding-agent';
import { decodeKittyPrintable, Input, Key, matchesKey, Text, truncateToWidth } from '@earendil-works/pi-tui';
import { isReviewActivity, ReviewClock } from './implementation-gate-state.mjs';

export type ReviewPlan = {
  summary: string; steps: string[]; risks: string[]; estimate: string; risk: 'ordinary' | 'high';
};
type Decision = {
  decision: 'approved' | 'timeout_approved' | 'feedback' | 'cancelled';
  risk: 'ordinary' | 'high'; elapsed_ms: number; displayed: boolean; interacted: boolean; feedback: string;
  presented_at: string; resolved_at: string;
};
const exec = promisify(execFile);
const line = Type.String({ minLength: 3, maxLength: 200 });
const parameters = Type.Object({
  summary: Type.String({ minLength: 8, maxLength: 200 }),
  steps: Type.Array(line, { minItems: 1, maxItems: 3 }),
  risks: Type.Array(line, { minItems: 1, maxItems: 3 }),
  estimate: Type.String({ minLength: 2, maxLength: 70 }),
  risk: Type.Union([Type.Literal('ordinary'), Type.Literal('high')]),
});

export function validatePlan(plan: ReviewPlan): void {
  const meaningful = (s: unknown, min: number, max: number): s is string =>
    typeof s === 'string' && s.trim().length >= min && s.length <= max && (s.match(/[\p{L}\p{N}]/gu)?.length ?? 0) >= 2;
  if (!plan || !['ordinary', 'high'].includes(plan.risk) || !meaningful(plan.summary, 8, 200) ||
      !meaningful(plan.estimate, 2, 70) || [plan.steps, plan.risks].some(items =>
        !Array.isArray(items) || items.length < 1 || items.length > 3 || items.some(s => !meaningful(s, 3, 200)))) {
    throw new Error('Use a meaningful summary (8–200 characters), 1–3 steps/risks (3–200 each), estimate, and ordinary/high risk.');
  }
  const strings = [plan.summary, ...plan.steps, ...plan.risks, plan.estimate];
  if (strings.some(s => typeof s !== 'string' || !s.trim() || /[\x00-\x1f\x7f-\x9f]/.test(s))) {
    throw new Error('Use nonempty, single-line plain text without terminal control characters.');
  }
  if (strings.join(' ').trim().split(/\s+/u).length > 100) {
    throw new Error('Keep the complete overview under 100 words for a quick review.');
  }
}

// Exported for a real Pi/PTY probe: the probe calls exactly the UI used by the tool.
export async function showReview(ctx: ExtensionContext, plan: ReviewPlan, signal?: AbortSignal): Promise<Decision> {
  validatePlan(plan);
  if (ctx.mode !== 'tui' || !ctx.hasUI || !process.stdin.isTTY || !process.stdout.isTTY) {
    throw new Error('A live Pi terminal is required. Show the plan and request explicit manual approval instead; never simulate a countdown.');
  }
  if (signal?.aborted) throw new Error('Review aborted before display.');
  return ctx.ui.custom<Decision>((tui, theme, _keys, done) => {
    let timer: ReturnType<typeof setInterval> | undefined;
    let presentedAt = '';
    let feedbackMode = false;
    let scroll = 0;
    let focused = false;
    let disposed = false;
    let unsubscribeInput: (() => void) | undefined;
    const feedback = new Input({ prompt: 'Feedback: ', placeholder: 'Enter sends; Escape cancels' });
    const cleanup = () => {
      clearInterval(timer);
      signal?.removeEventListener('abort', abort);
      process.stdin.removeListener('end', abort);
      process.stdin.removeListener('close', abort);
      process.stdin.removeListener('data', observeInput);
      unsubscribeInput?.();
      unsubscribeInput = undefined;
    };
    const clock = new ReviewClock(plan.risk, (result: Omit<Decision, 'presented_at' | 'resolved_at'>) => {
      cleanup();
      done({ ...result, presented_at: presentedAt || new Date().toISOString(), resolved_at: new Date().toISOString() });
    });
    const abort = () => clock.resolve('cancelled');
    const redraw = () => tui.requestRender();
    const observeInput = (data: string | Buffer) => {
      if (!clock.result && isReviewActivity(data.toString())) { clock.pause(); redraw(); }
    };
    // Pi fullscreen consumes viewport keys/mouse before extension listeners. Observe
    // the same stdin stream without consuming or changing it; keep the public hook too.
    process.stdin.on('data', observeInput);
    unsubscribeInput = ctx.ui.onTerminalInput(data => { observeInput(data); });
    feedback.onSubmit = value => {
      if (value.trim()) clock.resolve('feedback', value.trim());
    };
    feedback.onEscape = abort;
    signal?.addEventListener('abort', abort, { once: true });
    process.stdin.once('end', abort);
    process.stdin.once('close', abort);
    const border = (width: number) => theme.fg('borderAccent', '─'.repeat(Math.max(0, width)));
    return {
      get focused() { return focused; },
      set focused(value: boolean) { focused = value; feedback.focused = value && feedbackMode; },
      render(width: number): string[] {
        if (disposed) return [];
        const body = new Text([
          `PLAN: ${plan.summary}`,
          ...plan.steps.map((step, i) => `${i + 1}. ${step}`),
          'TOP RISKS:', ...plan.risks.map(risk => `• ${risk}`),
          `ESTIMATE: ${plan.estimate}`,
          'Local implementation only. Separate approvals still apply.',
        ].join('\n'), 0, 0).render(Math.max(1, width));
        const available = Math.max(1, tui.terminal.rows - 11);
        // Never auto-approve content the user could not see in its entirety.
        if (body.length > available || width < 45) clock.pause(false);
        if (!clock.displayed) {
          presentedAt = new Date().toISOString();
          clock.present();
          timer = setInterval(() => {
            if (!process.stdin.isTTY || !process.stdout.isTTY || signal?.aborted) { abort(); return; }
            clock.tick();
            if (!clock.result) redraw();
          }, 100);
        }
        scroll = Math.max(0, Math.min(scroll, Math.max(0, body.length - available)));
        const state = feedbackMode ? 'FEEDBACK — TIMER STOPPED' : plan.risk === 'high'
          ? 'HIGH RISK — EXPLICIT APPROVAL REQUIRED' : clock.paused
            ? 'PAUSED — NO AUTO-START' : `AUTO-BEGIN IN 00:${String(clock.remaining).padStart(2, '0')}`;
        const remaining = clock.paused ? 0 : clock.remaining;
        const meter = '[' + '█'.repeat(remaining) + '░'.repeat(15 - remaining) + ']';
        const header = [border(width), theme.bold(theme.fg(plan.risk === 'high' ? 'error' : 'warning', `  ${state}  `)),
          clock.paused ? `Risk: ${plan.risk.toUpperCase()} · Approve explicitly when ready.` : `  ${meter}  Risk: ORDINARY`,
          '[Ctrl+A] Approve now  [Ctrl+F] Feedback',
          '[Ctrl+W] Wait / return  [Esc] Cancel',
          'Typing pauses for feedback · ↑/↓ scroll', border(width)];
        const lines = [...header, ...(feedbackMode ? feedback.render(Math.max(1, width)) : []),
          ...body.slice(scroll, scroll + available),
          ...(body.length > available ? ['More content: ↑/↓ to scroll. Auto-start disabled.'] : []), border(width)];
        return lines.map(text => truncateToWidth(text, width));
      },
      handleInput(data: string) {
        // Input handled before a timer tick wins. Input after completion cannot change its result.
        if (clock.result) return;
        clock.pause();
        if (matchesKey(data, Key.ctrl('c')) || matchesKey(data, Key.escape)) { abort(); return; }
        if (matchesKey(data, Key.ctrl('w'))) { feedbackMode = false; feedback.focused = false; redraw(); return; }
        if (feedbackMode) { feedback.handleInput(data); redraw(); return; }
        // Never bind approval to ordinary text: "actually..." or "wait..." must be feedback.
        if (matchesKey(data, Key.ctrl('a'))) { clock.approve(); return; }
        if (matchesKey(data, Key.up)) scroll--;
        else if (matchesKey(data, Key.down)) scroll++;
        else if (matchesKey(data, Key.ctrl('f')) || decodeKittyPrintable(data) !== undefined ||
                 (/^[^\x00-\x1f\x7f-\x9f]+$/u.test(data) && data.trim()) || data.startsWith('\x1b[200~')) {
          feedbackMode = true;
          feedback.focused = focused;
          if (!matchesKey(data, Key.ctrl('f'))) feedback.handleInput(data);
        }
        redraw();
      },
      invalidate() { feedback.invalidate(); },
      dispose() {
        if (disposed) return;
        disposed = true;
        cleanup();
        if (!clock.result) abort();
      },
    };
  });
}

export default function registerImplementationGate(pi: ExtensionAPI, root: string) {
  let active: AbortController | undefined;
  pi.on('session_shutdown', () => { active?.abort(); });
  // This prevents new sibling calls once the panel is open; the tool must still be called alone.
  // It is a workflow gate, not a sandbox against arbitrary tools issued before the gate call.
  pi.on('tool_call', () => {
    if (active) return { block: true, reason: 'Implementation review is open; wait for its decision.' };
    return undefined;
  });
  pi.registerTool(defineTool({
    name: 'implementation_gate',
    label: 'Review implementation',
    exposure: 'model-only',
    description: 'Before local implementation, show a short plan, top risks, estimate and a 15-second countdown. Ordinary untouched plans may auto-start; high-risk plans require explicit approval. Returns a workflow receipt. Never authorizes publishing, destructive actions or production changes.',
    promptGuidelines: [
      'Before implementation call implementation_gate ALONE, with no sibling tools or background writers. Keep the overview under 100 words. Wait for its result before changing implementation files.',
      'Set risk high for auth/permissions, data loss, public API/CLI, infrastructure, T3 work, or uncertainty. Feedback requires a revised plan and a fresh gate. Cancel is not approval. Existing formal plan approval remains required.',
    ],
    parameters,
    async execute(_id, params, signal, _update, ctx) {
      if (active) throw new Error('Another implementation review is open.');
      validatePlan(params);
      // Reserve synchronously, before any await: parallel gate calls cannot both open a panel.
      const controller = new AbortController();
      active = controller;
      const cancel = () => controller.abort();
      const checkAbort = () => {
        if (controller.signal.aborted || signal?.aborted) throw new Error('Implementation review aborted; no approval.');
      };
      signal?.addEventListener('abort', cancel, { once: true });
      if (signal?.aborted) controller.abort();
      try {
        const env = { ...process.env, CLAUDE_CODE_SESSION_ID: '', PI_SESSION_ID: ctx.sessionManager.getSessionId() };
        const readRun = async () => {
          checkAbort();
          try {
            const { stdout } = await exec(join(root, 'bin', 'wf'), ['next', '--json'], {
              cwd: ctx.cwd, env, timeout: 10_000, signal: controller.signal,
            });
            checkAbort();
            return JSON.parse(stdout);
          } catch (error) {
            checkAbort();
            throw new Error(`Cannot review this workflow. Run wf status, then reach active review_plan. ${String(error)}`);
          }
        };
        const run = await readRun();
        if (run.phase !== 'review_plan' || run.status !== 'active' || !run.run_id || !run.state_path) {
          throw new Error('Start a harness implementation workflow and reach review_plan before requesting this gate.');
        }
        const plan: ReviewPlan = { ...params, risk: run.tier === 'T3' ? 'high' : params.risk };
        const result = await showReview(ctx, plan, controller.signal);
        checkAbort();
        const current = await readRun();
        checkAbort();
        if (current.run_id !== run.run_id || current.state_path !== run.state_path || current.phase !== 'review_plan' || current.status !== 'active') {
          throw new Error('Workflow changed during review; request a fresh gate.');
        }
        const gateId = randomUUID();
        const receipt = { version: 1, gate_id: gateId, run_id: run.run_id, workflow: run.workflow,
          state_path: run.state_path, source: 'pi_tui', ...plan, ...result };
        const dir = join(dirname(run.state_path), 'plan-reviews');
        await mkdir(dir, { recursive: true, mode: 0o700 });
        checkAbort();
        const path = join(dir, `${gateId}.json`);
        await writeFile(path, JSON.stringify(receipt, null, 2) + '\n', { mode: 0o600, flag: 'wx' });
        if (controller.signal.aborted || signal?.aborted) {
          // Not returned or consumed yet: retain an explicit cancellation, never a usable approval.
          await writeFile(path, JSON.stringify({ ...receipt, decision: 'cancelled', aborted: true }, null, 2) + '\n', { mode: 0o600 });
          checkAbort();
        }
        const approved = result.decision === 'approved' || result.decision === 'timeout_approved';
        const text = approved ? `Local implementation ${result.decision}. Pass review_plan with this receipt: ${path}`
          : result.decision === 'feedback' ? `NOT APPROVED. Revise the plan using this feedback and call the gate again: ${result.feedback}`
            : 'CANCELLED. Stop; do not implement or retry the gate without a new user request.';
        return { content: [{ type: 'text' as const, text }], details: { ...receipt, receipt_path: path },
          ...(result.decision === 'cancelled' ? { terminate: true } : {}) };
      } finally {
        signal?.removeEventListener('abort', cancel);
        if (active === controller) active = undefined;
      }
    },
  }));
}
