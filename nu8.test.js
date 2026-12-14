// Run: node --test nu8.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const NU8 = require("./nu8.js");

test("NU8 constants match ZIP 280", () => {
  assert.equal(NU8.NU8_BRANCH_ID, "0x42E13092");
  assert.equal(NU8.NU8_TESTNET_HEIGHT, 4726000);
});

test("branch names, in every spelling", () => {
  assert.equal(NU8.branchName("0x42E13092"), "NU8");
  assert.equal(NU8.branchName("42e1_3092"), "NU8");
  assert.equal(NU8.branchName("0x77190ad9"), "NU7");
  assert.equal(NU8.branchName("0x37A5165B"), "NU6.3");
  assert.equal(NU8.branchName("0x77190ad8"), null);
  assert.equal(NU8.branchName(""), null);
});

test("Zebra halt heights are the ones in each release's source", () => {
  assert.deepEqual(NU8.HALTS.map((h) => [h.tag, h.height]), [
    ["v7.3.0", 3676768], ["v8.0.0-rc.0", 3680355], ["v7.2.0", 3684728],
  ]);
});

test("deadlines without a Mainnet height or a tip", () => {
  const d = NU8.deadlines({ tip: null, mainnet_height: null });
  assert.equal(d[0].id, "nu8-testnet");
  assert.equal(d[1].status, "not-set");
  assert.match(d[1].lines[0], /To be determined/);
  for (const h of d.slice(2)) {
    assert.equal(h.status, "upcoming");
    assert.match(h.lines[1], /could not be read/);
  }
});

test("blocks left and passed halts from the Mainnet tip", () => {
  const d = NU8.deadlines({ tip: 3676800, mainnet_height: null });
  const byId = Object.fromEntries(d.map((x) => [x.id, x]));
  assert.equal(byId["halt-v7.3.0"].status, "passed");
  assert.match(byId["halt-v7.3.0"].lines[1], /has stopped/);
  assert.equal(byId["halt-v8.0.0-rc.0"].status, "upcoming");
  assert.match(byId["halt-v8.0.0-rc.0"].lines[1], /^3,555 blocks to go .*about 25 hours/);
  assert.match(byId["halt-v7.2.0"].links[0].href, /\/v7\.2\.0\/.*#L30$/);
});

test("a scheduled Mainnet height is shown once set", () => {
  const d = NU8.deadlines({ tip: 3700000, mainnet_height: 3800000 });
  assert.equal(d[1].status, "upcoming");
  assert.match(d[1].lines[0], /3,800,000/);
  assert.match(d[1].lines[1], /^100,000 blocks to go .*about 694 hours/);
  assert.equal(NU8.deadlines({ tip: 3800000, mainnet_height: 3800000 })[1].status, "passed");
});
