import assert from 'node:assert/strict';
import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';
// Relative to this file inside ~/<vault>/agent-harness/docs/pi/, it reaches ~/.pi/agent/extensions/.
// (2026-11-04: was an absolute home path; the publishable check forbids those in tracked files.)
import claudeFast, { supportsFast, injectFast } from '../../../../.pi/agent/extensions/claude-fast.ts';
export default function (pi: ExtensionAPI) {
  const model = {provider:'litellm', api:'anthropic-messages', id:'claude-opus-5-5'};
  const payload = {model:model.id, thinking:{type:'adaptive'}, output_config:{effort:'medium'}, stream:true};
  const injected = injectFast(payload, model, true) as any;
  assert.deepEqual(injected, {...payload, speed:'fast'});
  assert.equal((payload as any).speed, undefined);
  assert.equal(injectFast(payload, model, false), payload);
  for (const id of ['claude-sonnet-5-5', 'claude-haiku-5-5', 'claude-opus-5', 'claude-opus-5-5-vertex', 'gpt-6.1-sol']) assert.equal(injectFast(payload, {...model,id}, true), payload);
  assert.equal(injectFast(payload, {...model,api:'openai-completions'}, true), payload);
  assert.equal(injectFast(payload, {...model,provider:'other'}, true), payload);
  assert.equal(injectFast({...payload, model:'other'}, model, true).speed, undefined);
  for (const invalid of [null,undefined,[],42]) assert.equal(injectFast(invalid, model, true), invalid);
  const handlers = new Map(); let command:any;
  claudeFast({on:(name:any, fn:any)=>handlers.set(name,fn),registerCommand:(_name:any,cmd:any)=>{command=cmd;}} as any);
  let status = '';
  const ctx:any = {model,hasUI:true,ui:{setStatus(_key:string,value:string){status=value;},notify(){}}};
  command.handler('off',ctx);
  assert.equal(handlers.get('before_provider_request')({payload},ctx),payload);
  command.handler('on',ctx);
  assert.equal(handlers.get('before_provider_request')({payload},ctx).speed,'fast');
  console.error('CLAUDE_PROBE_ASSERTIONS PASS: strict route, payload model, unchanged reasoning/input, unsupported/off no-op, command on/off');
  pi.on('session_start', (_event, ctx) => {
    console.error('CLAUDE_PROBE_MODEL', JSON.stringify({provider:ctx.model?.provider,id:ctx.model?.id,api:ctx.model?.api}));
    const baseFetch = globalThis.fetch;
    globalThis.fetch = async (input, init) => {
      const url = input instanceof Request ? input.url : String(input);
      if (new URL(url).pathname.endsWith('/messages')) {
        const text = typeof init?.body === 'string' ? init.body : input instanceof Request ? await input.clone().text() : '{}';
        const body = JSON.parse(text);
        console.error('CLAUDE_PROBE_WIRE', JSON.stringify({model:body.model,speed:body.speed??null,thinking:body.thinking,output_config:body.output_config}));
        assert.equal(body.speed, process.env.PI_CLAUDE_FAST === '0' ? undefined : 'fast');
      }
      return baseFetch(input, init);
    };
  });
  pi.on('before_provider_request', (event, ctx) => {
    if (process.env.CLAUDE_PROBE_INJECT !== '1') return;
    assert.equal(ctx.model?.api, 'anthropic-messages');
    const payload = event.payload as Record<string,unknown>;
    return {...payload, max_tokens:128, speed:'fast'};
  });
  pi.on('after_provider_response', event => console.error('CLAUDE_PROBE_HTTP', event.status));
  pi.on('provider_stream_event', event => {
    const data = event.data as any;
    const usage = data?.usage ?? data?.message?.usage;
    if (usage) console.error('CLAUDE_PROBE_USAGE', JSON.stringify(usage));
    if (usage?.speed) {
      assert.equal(supportsFast({provider:event.provider,api:event.api,id:event.model}),true);
      handlers.get('provider_stream_event')(event,ctx);
      assert.ok(status.includes(`Claude fast: ${usage.speed}`));
      console.error('CLAUDE_PROBE_STATUS PASS', status);
    }
  });
}
