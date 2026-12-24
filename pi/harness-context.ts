// Pi parity for the harness's Claude Code startup hooks (the user, 2026-11-03: "always get full context
// on the agent harness, on my workflows, and all other work context every session, every time").
//
// - session start: runs `bin/context-pack --json` and puts each pack section in its own system-prompt
//   section (`harness_context`, `harness_context_todo`, ...). Unchanged sections stay byte-identical,
//   so the prompt cache keeps hitting.
// - every run: stats the files the pack was built from (~25 stats). If one changed since the build,
//   it rebuilds; Pi then sends only the sections whose text changed, as a transcript delta.
//   (2026-11-04: the pack was a frozen snapshot, so a NOW/TODO edit mid-session went unseen.)
// - every user prompt: runs bin/wf-route (the workflow router) and, when it has something to say,
//   adds its block as a visible message, as the UserPromptSubmit hook does in Claude Code.
// - a failure is never silent: the section says the context is missing and the UI warns.
//
// Loaded by the one-line shim ~/.pi/agent/extensions/harness-context.ts, so the code lives (and is
// versioned) in the harness. Opt out for one process with HARNESS_CONTEXT=0.
import { execFile, spawn } from "node:child_process";
import { homedir } from "node:os";
import { realpathSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import registerImplementationGate from "./implementation-gate.ts";

const SECTION = "harness_context";

// This file lives at <harness>/pi/; realpath so a symlinked copy still finds the harness.
// If it cannot be resolved, bin/context-pack fails to run and the failure notice says so.
function harnessRoot(): string {
	if (process.env.HARNESS_ROOT) return process.env.HARNESS_ROOT;
	try {
		return resolve(dirname(realpathSync(fileURLToPath(import.meta.url))), "..");
	} catch {
		return "(unresolved harness root: set HARNESS_ROOT)";
	}
}

type RunResult = { ok: boolean; out: string; err: string };
function run(cmd: string, args: string[], cwd: string, timeout = 30_000): Promise<RunResult> {
	return new Promise((done) => {
		execFile(cmd, args, { cwd, timeout, maxBuffer: 8 * 1024 * 1024 }, (error, stdout, stderr) => {
			done({ ok: !error, out: String(stdout ?? ""), err: error ? `${error.message} ${String(stderr ?? "")}`.trim() : "" });
		});
	});
}

export function failureNotice(root: string, why: string): string {
	return [
		"# Harness + work context pack: FAILED TO LOAD",
		`bin/context-pack under ${root} did not run (${why}).`,
		"Tell the user at the start of your reply that the harness/work context is missing, then run",
		`${root}/bin/brief and read workcontext/Work/AGENTS.md, NOW.md and TODO.md before answering.`,
	].join("\n");
}

export type Pack = {
	ok: boolean;
	sections: Record<string, string>; // prompt-section key -> text, in pack order
	watch: Record<string, string[]>; // source path -> pack section keys built from it
	builtAt: number; // ms; a source modified after this makes the pack stale
	chars: number;
};

export async function buildPack(root: string, cwd: string): Promise<Pack> {
	const builtAt = Date.now();
	const r = await run(join(root, "bin", "context-pack"), ["--json", "--cwd", cwd], cwd);
	const fail = (why: string): Pack => {
		const text = failureNotice(root, why);
		return { ok: false, sections: { [SECTION]: text }, watch: {}, builtAt, chars: text.length };
	};
	if (!r.ok || !r.out.trim()) return fail(r.err || "empty output");
	// context-pack reports its own internal failures in-band and still exits 0.
	if (r.out.startsWith("[context-pack failed")) return fail(r.out.trim());
	try {
		const doc = JSON.parse(r.out) as {
			header: string;
			sections: { key: string; text: string }[];
			watch: Record<string, string[]>;
			chars: number;
		};
		if (!Array.isArray(doc.sections) || doc.sections.length === 0 || doc.sections.some((s) => typeof s?.text !== "string"))
			return fail("--json output has no usable sections");
		const sections: Record<string, string> = {};
		for (const s of doc.sections) {
			if (s.key === "how") sections[SECTION] = `${doc.header}\n\n${s.text}`;
			else sections[`${SECTION}_${s.key}`] = s.text;
		}
		return { ok: true, sections, watch: doc.watch ?? {}, builtAt, chars: doc.chars };
	} catch (e) {
		return fail(`unparseable --json output: ${String(e)}`);
	}
}

// Sources modified since the pack was built, with the pack sections they feed. `seen` holds the
// mtime that last triggered a rebuild per path, so a file dated in the future (clock skew, an
// extracted archive) triggers one rebuild, not one per turn.
export function staleSources(p: Pack, seen: Map<string, number>): { path: string; keys: string[]; mtime: number }[] {
	const out: { path: string; keys: string[]; mtime: number }[] = [];
	for (const [path, keys] of Object.entries(p.watch)) {
		try {
			const m = statSync(path).mtimeMs;
			if (m > p.builtAt && seen.get(path) !== m) out.push({ path, keys, mtime: m });
		} catch {
			// deleted: its directory's mtime reports it
		}
	}
	return out;
}

// The prompt goes in as the same JSON payload the Claude Code hook sends, on stdin: an argv item
// fails above ~128 KB (E2BIG), and a prompt that is literally `--json` would switch wf-route's mode.
// sessionId: Pi exposes PI_SESSION_ID only to bash tool calls, not to extension children, so it
// travels in the payload (as Claude Code's session_id does) for wf-route's active-run check.
export function routePrompt(root: string, cwd: string, prompt: string, sessionId = ""): Promise<string> {
	if (!prompt.trim()) return Promise.resolve("");
	return new Promise((done) => {
		let out = "";
		let settled = false;
		const finish = (v: string) => {
			if (!settled) {
				settled = true;
				done(v);
			}
		};
		try {
			const child = spawn(join(root, "bin", "wf-route"), [], { cwd, stdio: ["pipe", "pipe", "ignore"] });
			const timer = setTimeout(() => {
				child.kill();
				finish("");
			}, 10_000);
			child.stdout.on("data", (d) => {
				out += String(d);
			});
			child.on("error", () => finish(""));
			child.on("close", (code) => {
				clearTimeout(timer);
				finish(code === 0 ? out.trim() : "");
			});
			child.stdin.on("error", () => {});
			child.stdin.end(JSON.stringify(sessionId ? { prompt, session_id: sessionId } : { prompt }));
		} catch {
			finish("");
		}
	});
}

const cacheFile = () => join(process.env.XDG_CACHE_HOME || join(homedir(), ".cache"), "agent-harness", "context-pack.md");

export default function (pi: ExtensionAPI) {
	const root = harnessRoot();
	registerImplementationGate(pi, root);
	if (process.env.HARNESS_CONTEXT === "0") return;
	let pack: Promise<Pack> | undefined;
	let gen = 0; // bumped by every (re)build, so a slower older build never overwrites a newer one
	let lastTry = 0;
	const seen = new Map<string, number>();
	let staleNote = ""; // told to the model while a rebuild after a change keeps failing

	const load = (ctx: ExtensionContext) => {
		lastTry = Date.now();
		gen++;
		pack = buildPack(root, ctx.cwd);
		void pack.then((p) => {
			if (!p.ok && ctx.hasUI) ctx.ui.notify("Harness context pack failed to load; the agent was told to say so.", "warning");
		});
		return pack;
	};

	// Rebuild when a source changed, or retry (at most once a minute) when the pack never loaded.
	// A failed rebuild keeps the last good pack (still right for every unchanged file) and says so,
	// rather than swapping in a failure notice mid-session.
	const rebuild = async (ctx: ExtensionContext, cur: Pack, why: string): Promise<Pack> => {
		const mine = ++gen;
		lastTry = Date.now();
		const next = await buildPack(root, ctx.cwd);
		if (mine !== gen) return await (pack as Promise<Pack>); // a newer build superseded this one
		if (!next.ok && cur.ok) {
			if (ctx.hasUI) ctx.ui.notify(`Context pack refresh failed (${why}); keeping the earlier copy.`, "warning");
			return cur;
		}
		if (next.ok) staleNote = "";
		pack = Promise.resolve(next);
		if (ctx.hasUI && next.ok) ctx.ui.notify(`Context pack ${cur.ok ? "refreshed" : "loaded"}: ${why}.`, "info");
		return next;
	};

	const fresh = async (ctx: ExtensionContext): Promise<Pack> => {
		const cur = await (pack ?? load(ctx));
		if (!cur.ok) return Date.now() - lastTry > 60_000 ? rebuild(ctx, cur, "retried after a failed load") : cur;
		const stale = staleSources(cur, seen);
		if (stale.length === 0) return cur;
		const next = await rebuild(ctx, cur, `${[...new Set(stale.flatMap((s) => s.keys))].join(", ")} changed`);
		if (next !== cur) {
			for (const s of stale) seen.set(s.path, s.mtime); // only a successful rebuild settles a change
		} else {
			// the rebuild failed: the model must not trust those sections (rule 5 says Pi refreshes them)
			staleNote =
				"[context-pack] These sources changed but the pack could not be rebuilt, so their sections above are " +
				`stale; re-read the files before relying on them:\n${stale.map((s) => `- ${s.path}`).join("\n")}`;
		}
		return next;
	};

	pi.on("session_start", (_event, ctx) => {
		load(ctx);
	});

	pi.on("before_agent_start", async (event, ctx) => {
		const p = await fresh(ctx);
		const secs = event.systemPromptOptions.sections;
		for (const k of Object.keys(secs)) if (k.startsWith(SECTION) && !(k in p.sections)) delete secs[k]; // e.g. repo section gone
		Object.assign(secs, p.sections);
		if (staleNote) secs[`${SECTION}_stale`] = staleNote;
		if (event.messageType !== "user") return;
		let sid = "";
		try {
			sid = ctx.sessionManager?.getSessionId?.() ?? "";
		} catch {
			sid = "";
		}
		const route = await routePrompt(root, ctx.cwd, event.prompt, sid);
		if (!route) return;
		return { message: { customType: "workflow-router", content: route, display: true } };
	});

	pi.registerCommand("context-pack", {
		description: "Harness + work context pack: show size, or refresh it from the files now",
		handler: async (args, ctx) => {
			const p =
				args.trim() === "refresh" && pack ? await rebuild(ctx, await pack, "refreshed by /context-pack refresh") : await (pack ?? load(ctx));
			const kb = (p.chars / 1024).toFixed(1);
			ctx.ui.notify(
				`Context pack ${p.ok ? "loaded" : "FAILED"}: ${kb} KB (~${Math.round(p.chars / 4 / 1000)}K tokens), ` +
					`${Object.keys(p.sections).length} sections; rebuilt automatically when a source file changes. ` +
					`Full text: ${cacheFile()}`,
				p.ok ? "info" : "warning",
			);
		},
	});
}
