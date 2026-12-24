// End-to-end probe for agent-harness/pi/harness-context.ts, loaded next to the real extension:
//   pi -p --no-session -e agent-harness/tests/pi-harness-context-probe.ts "<prompt>"
// Asserts on the request Pi actually sends: the system prompt carries the whole context pack
// (harness rules, workflows, NOW, TODO), and a routable prompt carries the workflow-router block.
import assert from "node:assert/strict";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function (pi: ExtensionAPI) {
	pi.on("session_start", () => {
		const base = globalThis.fetch;
		// Only the first model request is the agent turn; Pi may send side requests afterwards (e.g. a
		// session title) whose first input is not the system prompt.
		let checked = false;
		globalThis.fetch = async (input, init) => {
			const url = input instanceof Request ? input.url : String(input);
			const path = new URL(url).pathname;
			if (!checked && (path.endsWith("/messages") || path.endsWith("/responses") || path.endsWith("/chat/completions"))) {
				checked = true;
				const raw = typeof init?.body === "string" ? init.body : input instanceof Request ? await input.clone().text() : "{}";
				const body = JSON.parse(raw);
				// The pack must be in the system prompt; the router block in the conversation (the pack
				// itself mentions `[workflow-router]`, so the two are checked in separate places).
				// Messages API: system; Responses API: instructions or the first input item (a system/developer
				// message, as the gateway's GPT models receive it); chat completions: the first message.
				const wire = JSON.stringify(body.system ?? body.instructions ?? body.messages?.[0] ?? body.input?.[0] ?? "");
				if (process.env.EXPECT_FAIL === "1") {
					// HARNESS_ROOT points nowhere: the agent must be told, not started blank.
					assert.ok(wire.includes("FAILED TO LOAD") && wire.includes("<harness_context>"), "failure notice missing");
					console.error("PACK_PROBE_FAILNOTICE PASS");
					return base(input, init);
				}
				const common = ["<harness_context>", "Harness + work context pack (auto-loaded", "## Harness standing rules", "## Workflows"];
				// EXPECT_WORK=0: a workspace with no work context (a fresh clone) gets one quiet note, no alarms
				const must = process.env.EXPECT_WORK === "0"
					? [...common, "## Work context", "None configured for this workspace"]
					: [...common, "## NOW (current focus)", "## TODO (open items, short view)", "<harness_context_todo>",
						"## Project index", "<harness_context_work_activity>"];
				for (const m of must) assert.ok(wire.includes(m), `wire request is missing ${m}`);
				if (process.env.EXPECT_WORK === "0") assert.ok(!wire.includes("[unavailable: /"), "fresh workspace pack raised an alarm");
				assert.ok(!wire.includes("FAILED TO LOAD"), "pack failed to load");
				const routed = JSON.stringify(body.messages ?? body.input ?? []).includes("[workflow-router] Detected");
				console.error("PACK_PROBE_WIRE PASS", JSON.stringify({ path, bytes: raw.length, routed }));
				if (process.env.EXPECT_ROUTE === "1") assert.ok(routed, "router block missing from the request");
				if (process.env.EXPECT_ROUTE === "0") assert.ok(!routed, "router block present for an unroutable prompt");
			}
			return base(input, init);
		};
	});
}
