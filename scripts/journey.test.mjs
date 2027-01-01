import assert from "node:assert/strict";
import { test } from "node:test";
import { labels, navigation, pages } from "../packages/journey/model.ts";

test("all 22 prototype destinations are reachable and actions resolve", () => {
  const seen = new Set(navigation);
  for (const name of seen) {
    const page = pages[name];
    assert.ok(page, name);
    for (const [label, target] of page[2]) {
      assert.ok(label);
      seen.add(target);
    }
  }
  assert.equal(seen.size, 22);
  assert.deepEqual([...seen].sort(), Object.keys(pages).sort());
  for (const locale of Object.values(labels)) assert.equal(locale.length, navigation.length);
  assert.deepEqual(
    pages.consent[2].map((a) => a[1]),
    ["approved", "denied"],
  );
});

import { isExpired, localPage, situations, words } from "../packages/journey/model.ts";

test("translations preserve each destination and every interaction", () => {
  for (const key of Object.keys(pages)) {
    const en = localPage(key, "en"),
      hi = localPage(key, "hi");
    assert.match(hi.title, /[ऀ-ॿ]/);
    assert.match(hi.body, /[ऀ-ॿ]/);
    assert.deepEqual(
      en.actions.map((a) => a.target),
      hi.actions.map((a) => a.target),
    );
    for (const action of hi.actions) assert.match(action.text, /[ऀ-ॿ]/);
  }
  assert.deepEqual(Object.keys(words.en), Object.keys(words.hi));
  assert.equal(Object.keys(situations).length, 8);
  for (const [, hi] of Object.values(situations)) for (const field of hi) assert.match(field, /[ऀ-ॿ]/);
});
test("QR and consent stop at the deadline or clock rollback", () => {
  for (const key of ["qr", "consent"]) {
    assert.equal(isExpired(key, 100, 60099), false);
    for (const now of [99, 60100, 60101]) assert.equal(isExpired(key, 100, now), true);
  }
  assert.equal(isExpired("home", 100, 90000), false);
});
