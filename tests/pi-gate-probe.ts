// Offline PTY probe: invokes the production panel without an LLM request or file changes.
import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, resolve, join } from 'node:path';
import registerGate, { showReview, validatePlan } from '../pi/implementation-gate.ts';

export default function (pi: ExtensionAPI) {
  let gate: any;
  registerGate({ ...pi, registerTool: (tool: any) => { gate = tool; pi.registerTool(tool); } },
    resolve(dirname(fileURLToPath(import.meta.url)), '..'));
  pi.registerCommand('gate-integration', {
    description: 'Exercise the registered gate and workflow receipt without an LLM',
    handler: async (_args, ctx) => {
      const result = await gate.execute('probe', {
        summary: 'Test workflow approval receipt.', steps: ['Change a local comment.'],
        risks: ['No production or publishing changes.'], estimate: '1–2 minutes', risk: 'ordinary',
      }, ctx.signal, undefined, ctx);
      console.error('GATE_PROBE_RESULT ' + Buffer.from(JSON.stringify(result.details)).toString('base64'));
      ctx.shutdown();
    },
  });
  pi.on('session_start', () => {
    globalThis.fetch = async () => { throw new Error('Network forbidden in gate probe'); };
  });
  pi.registerCommand('gate-race', {
    description: 'Deterministic gate concurrency and post-UI abort regression probes',
    handler: async (args, ctx) => {
      const mode = args.trim();
      assert.ok(['concurrency', 'abort-race'].includes(mode));
      const root = join(process.env.WF_HOME!, mode);
      fs.mkdirSync(join(root, 'bin'), { recursive: true });
      fs.mkdirSync(join(root, 'fixture'), { recursive: true });
      fs.copyFileSync(join(dirname(fileURLToPath(import.meta.url)), 'gate-wf-delay.py'), join(root, 'bin', 'wf'));
      fs.chmodSync(join(root, 'bin', 'wf'), 0o700);
      fs.writeFileSync(join(root, 'mode'), mode);
      fs.writeFileSync(join(root, 'fixture', 'state.json'), JSON.stringify({ workflow: 'implement', run_id: randomUUID(),
        tier: 'T2', status: 'active', phase: 'review_plan', phase_index: 0, phases: ['review_plan', 'build'],
        iterations: {}, evidence: {}, started_at: new Date(Date.now() - 60000).toISOString() }));
      process.env.GATE_REAL_WF = resolve(dirname(fileURLToPath(import.meta.url)), '../bin/wf');
      let tool: any;
      const hooks: Record<string, Function> = {};
      registerGate({ on: (name: string, fn: Function) => { hooks[name] = fn; }, registerTool: (value: any) => { tool = value; } } as any, root);
      const panels: any[] = [];
      const context = { ...ctx, ui: { ...ctx.ui, custom: (factory: any) => new Promise(resolvePanel => {
        const component = factory({ terminal: { rows: 40 }, requestRender() {} }, ctx.ui.theme, {}, resolvePanel);
        component.render(120); panels.push(component);
      }) } };
      const plan = { summary: 'Test workflow approval receipt.', steps: ['Change a local comment.'], risks: ['No production changes.'], estimate: '1–2 minutes', risk: 'ordinary' };
      const until = async (condition: () => boolean) => {
        const end = Date.now() + 6000;
        while (!condition()) {
          assert.ok(Date.now() < end, 'probe barrier timed out');
          await new Promise(r => setTimeout(r, 10));
        }
      };
      const controller = new AbortController();
      try {
        const first = tool.execute('one', plan, controller.signal, undefined, context);
        const firstOutcome = Promise.allSettled([first]); // attach rejection handling immediately
        await until(() => fs.existsSync(join(root, 'read-1')));
        assert.equal(hooks.tool_call().block, true, 'lock must cover the initial workflow read');
        if (mode === 'concurrency') {
          await assert.rejects(tool.execute('two', plan, undefined, undefined, context), /already|Another/);
          assert.equal(fs.existsSync(join(root, 'read-2')), false, 'second gate must not read or open UI');
          fs.writeFileSync(join(root, 'releaseInitial'), '');
          await until(() => panels.length === 1);
          panels[0].handleInput('\x1b');
          const [outcome] = await firstOutcome;
          assert.equal(outcome.status, 'fulfilled');
          assert.equal((outcome as any).value.details.decision, 'cancelled');
        } else {
          await until(() => panels.length === 1);
          panels[0].handleInput('\x01');
          await until(() => fs.existsSync(join(root, 'read-2')));
          controller.abort();
          fs.writeFileSync(join(root, 'releasePost'), '');
          const [outcome] = await firstOutcome;
          assert.equal(outcome.status, 'rejected', 'abort after UI approval must not return approval');
          assert.equal(fs.existsSync(join(root, 'fixture', 'plan-reviews')), false, 'no approved receipt after abort');
        }
        assert.equal(hooks.tool_call(), undefined, 'lock must release after completion');
        console.error('GATE_PROBE_RESULT ' + Buffer.from(JSON.stringify({ decision: 'probe_pass', case: mode, elapsed_ms: 0 })).toString('base64'));
      } finally {
        controller.abort();
        for (const panel of panels) panel.dispose();
      }
      ctx.shutdown();
    },
  });
  pi.registerCommand('gate-probe', {
    description: 'Exercise the implementation review panel without starting implementation',
    handler: async (args, ctx) => {
      const risk = args.trim() === 'high' ? 'high' : 'ordinary';
      const plan = { summary: 'Test the countdown review gate.', steps: ['Change only the local launcher.'],
        risks: ['No production or publishing changes.'], estimate: '5–10 minutes', risk } as const;
      // Malformed terminal control text must not reach rendering.
      let rejected = false;
      try { validatePlan({ ...plan, steps: [...plan.steps], risks: ['\x1b[2J'] }); } catch { rejected = true; }
      if (!rejected) throw new Error('Terminal control validation failed');
      const stdinListenersBefore = process.stdin.listenerCount('data');
      const controller = new AbortController();
      const timer = args.trim() === 'abort' ? setTimeout(() => controller.abort(), 500) : undefined;
      const result = await showReview(ctx, { ...plan, steps: [...plan.steps], risks: [...plan.risks] }, controller.signal);
      clearTimeout(timer);
      assert.equal(process.stdin.listenerCount('data'), stdinListenersBefore, 'stdin observer leaked after gate');
      console.error('GATE_PROBE_RESULT ' + Buffer.from(JSON.stringify(result)).toString('base64'));
      ctx.shutdown();
    },
  });
}
