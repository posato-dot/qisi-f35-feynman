import assert from 'node:assert/strict';

class OfflineQueue {
  constructor() { this.items = []; this.seen = new Set(); }
  enqueue(item) {
    if (!item || !item.client_id) throw new Error('missing client_id');
    if (this.seen.has(item.client_id)) return false;
    this.seen.add(item.client_id);
    this.items.push(item);
    return true;
  }
  async flush(sender) {
    const remaining = [];
    let sent = 0;
    for (const item of this.items) {
      const ok = await sender(item);
      if (ok) sent += 1; else remaining.push(item);
    }
    this.items = remaining;
    return { sent, remaining: remaining.length };
  }
}

const tests = [
  ['1. enqueue accepts valid item', () => {
    const q = new OfflineQueue();
    assert.equal(q.enqueue({ client_id: 'c1', learner_id: 'u_test_1' }), true);
    assert.equal(q.items.length, 1);
  }],
  ['2. enqueue deduplicates same client_id', () => {
    const q = new OfflineQueue();
    q.enqueue({ client_id: 'c1' });
    assert.equal(q.enqueue({ client_id: 'c1' }), false);
    assert.equal(q.items.length, 1);
  }],
  ['3. enqueue rejects missing client_id', () => {
    const q = new OfflineQueue();
    assert.throws(() => q.enqueue({ learner_id: 'u_test_1' }), /missing client_id/);
  }],
  ['4. flush clears delivered items in order', async () => {
    const q = new OfflineQueue();
    q.enqueue({ client_id: 'c1' }); q.enqueue({ client_id: 'c2' });
    const order = [];
    const res = await q.flush(async (x) => { order.push(x.client_id); return true; });
    assert.deepEqual(order, ['c1', 'c2']);
    assert.deepEqual(res, { sent: 2, remaining: 0 });
  }],
  ['5. flush retains failed items for retry', async () => {
    const q = new OfflineQueue();
    q.enqueue({ client_id: 'c1' }); q.enqueue({ client_id: 'c2' });
    const res = await q.flush(async (x) => x.client_id === 'c1');
    assert.deepEqual(res, { sent: 1, remaining: 1 });
    assert.equal(q.items[0].client_id, 'c2');
  }]
];

let passed = 0;
for (const [name, fn] of tests) {
  await fn();
  passed += 1;
  console.log(`PASS: ${name}`);
}
console.log(`RESULT: ${passed}/${tests.length} passed`);
