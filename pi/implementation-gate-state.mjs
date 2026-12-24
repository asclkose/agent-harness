// As of 2026-11-04: local implementation review, not permission to publish or deploy.
// Kept independent of the terminal so time/input races can be tested with a fake clock.
export const REVIEW_MS = 15_000;

// Ignore known terminal-query replies, not user actions. Unknown/mixed chunks pause
// conservatively; focus changes and mouse motion count as interaction.
export function isReviewActivity(data) {
  if (!data) return false;
  if (/^\x1b\[[?>][0-9;]*[uc]$/.test(data)) return false; // DA / Kitty protocol report
  if (/^\x1b\[[0-9]+;[0-9]+R$/.test(data)) return false; // cursor position
  if (/^\x1b\[(?:[0-9]+n|[0-9;]+t|>[0-9;]+m)$/.test(data)) return false;
  if (/^\x1b\](?:4|10|11);[^\x07]*(?:\x07|\x1b\\)$/.test(data)) return false; // palette
  return true;
}

export class ReviewClock {
  constructor(risk, finish, now = () => performance.now()) {
    if (!['ordinary', 'high'].includes(risk)) throw new Error('Unknown review risk');
    this.risk = risk;
    this.finish = finish;
    this.now = now;
    this.displayed = false;
    this.interacted = false;
    this.paused = risk === 'high';
    this.started = null;
    this.result = null;
  }

  present() {
    if (this.result || this.displayed) return;
    this.displayed = true;
    this.started = this.now();
  }

  pause(userInput = true) {
    if (this.result) return;
    if (userInput) this.interacted = true;
    this.paused = true;
  }

  get elapsed() {
    return this.started === null ? 0 : Math.max(0, this.now() - this.started);
  }

  get remaining() {
    return Math.max(0, Math.ceil((REVIEW_MS - this.elapsed) / 1000));
  }

  tick() {
    if (this.displayed && !this.paused && !this.interacted && this.elapsed >= REVIEW_MS) {
      this.resolve('timeout_approved');
    }
  }

  approve() {
    this.pause();
    if (this.displayed) this.resolve('approved');
  }

  resolve(decision, feedback = '') {
    if (this.result) return;
    if (decision === 'timeout_approved' &&
        (!this.displayed || this.risk !== 'ordinary' || this.paused || this.interacted || this.elapsed < REVIEW_MS)) return;
    if (decision === 'approved' && (!this.displayed || !this.interacted)) return;
    if (!['approved', 'timeout_approved', 'feedback', 'cancelled'].includes(decision)) throw new Error('Unknown decision');
    this.result = { decision, risk: this.risk, elapsed_ms: this.elapsed,
      displayed: this.displayed, interacted: this.interacted, feedback };
    this.finish(this.result);
  }
}
