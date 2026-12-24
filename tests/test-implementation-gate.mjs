import assert from 'node:assert/strict';
import { test } from 'node:test';
import { isReviewActivity, ReviewClock, REVIEW_MS } from '../pi/implementation-gate-state.mjs';

function fixture(risk = 'ordinary') {
  let now = 0;
  const decisions = [];
  const clock = new ReviewClock(risk, decision => decisions.push(decision), () => now);
  return { clock, decisions, set: value => { now = value; } };
}

test('terminal replies do not pause, real or ambiguous activity does', () => {
  for (const reply of ['', '\x1b[?1u', '\x1b[?1;2c', '\x1b[>1;2c', '\x1b[12;34R', '\x1b[8;40;120t', '\x1b]10;rgb:ffff/ffff/ffff\x07']) {
    assert.equal(isReviewActivity(reply), false, JSON.stringify(reply));
  }
  for (const input of ['a', '\x1b[97u', '\x1b[97;5u', '\x1b[5~', '\x1b[<64;30;20M', '\x1b[<0;30;20m', '\x1b[O', '\x1b[?1ua']) {
    assert.equal(isReviewActivity(input), true, JSON.stringify(input));
  }
});

test('no timeout before display; full 15 seconds start at first render', () => {
  const f = fixture();
  f.set(90_000); f.clock.tick(); assert.equal(f.decisions.length, 0);
  f.clock.present(); assert.equal(f.clock.remaining, 15);
  f.set(104_999); f.clock.tick(); assert.equal(f.decisions.length, 0);
  f.set(105_000); f.clock.tick(); assert.equal(f.decisions[0].decision, 'timeout_approved');
  assert.equal(f.decisions[0].elapsed_ms, REVIEW_MS);
});

test('redraw does not restart countdown; completion is exactly once', () => {
  const f = fixture(); f.clock.present(); f.set(10_000); f.clock.present();
  f.set(15_000); f.clock.tick(); f.clock.tick(); f.clock.approve(); f.clock.resolve('cancelled');
  assert.equal(f.decisions.length, 1); assert.equal(f.decisions[0].decision, 'timeout_approved');
});

test('high risk never expires but explicit approval works', () => {
  const f = fixture('high'); f.clock.present(); f.set(999_999); f.clock.tick();
  f.clock.resolve('timeout_approved'); assert.equal(f.decisions.length, 0);
  f.clock.approve(); assert.equal(f.decisions[0].decision, 'approved');
  assert.equal(f.decisions[0].interacted, true);
});

test('typing or wait pauses indefinitely, including the exact expiry boundary', () => {
  const f = fixture(); f.clock.present(); f.set(15_000); f.clock.pause(); f.clock.tick();
  f.set(999_999); f.clock.tick(); assert.equal(f.decisions.length, 0);
  f.clock.approve(); assert.equal(f.decisions[0].decision, 'approved');
});

test('feedback and cancellation cannot authorize execution', () => {
  for (const decision of ['feedback', 'cancelled']) {
    const f = fixture(); f.clock.present(); f.clock.pause(); f.clock.resolve(decision, 'Change scope');
    f.set(999_999); f.clock.tick(); f.clock.approve();
    assert.equal(f.decisions.length, 1); assert.equal(f.decisions[0].decision, decision);
  }
});

test('pre-render approval or typeahead stops auto approval without approving', () => {
  const f = fixture(); f.clock.approve(); assert.equal(f.decisions.length, 0);
  f.clock.present(); f.set(99_000); f.clock.tick(); assert.equal(f.decisions.length, 0);
});

test('layout pause prevents timeout without inventing human interaction', () => {
  const f = fixture(); f.clock.present(); f.clock.pause(false); f.set(99_000); f.clock.tick();
  assert.equal(f.decisions.length, 0); assert.equal(f.clock.interacted, false);
  f.clock.approve(); assert.equal(f.decisions[0].interacted, true);
});

test('malformed decisions and risk fail closed', () => {
  assert.throws(() => fixture('lowish'));
  const f = fixture(); assert.throws(() => f.clock.resolve('yes'));
  f.clock.resolve('approved'); f.clock.resolve('timeout_approved');
  assert.equal(f.decisions.length, 0);
});
