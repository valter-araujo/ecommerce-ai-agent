// Runs the Database Trigger Function as Atlas does: a change stream on `orders` with the
// Trigger's match expression and Full Document on, each event handed to the Function.
// Skipped unless LOCAL_ATLAS_URI is set (a replica set: change streams need one).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";
import { after, before, beforeEach, describe, test } from "node:test";
import vm from "node:vm";
import { createRequire } from "node:module";

import { MongoClient } from "mongodb";

const URI = process.env.LOCAL_ATLAS_URI;
const TEST_DATABASE = "retail_demo_on_change_test";
const STEP_MS = 100;
const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const MATCH = JSON.parse(read("./match_expression.json"));

function loadFunction(client) {
  // Atlas hands the event's own database name (ns.db) to the Function; the test checks it is used.
  const context = { services: { get: (service) => (service === "mongodb-atlas" ? { db: (name) => client.db(name) } : undefined) } };
  const sandbox = { context, console: { log() {} }, require: createRequire(import.meta.url), exports: undefined };
  vm.runInNewContext(read("./advance_on_change.js"), sandbox);
  return sandbox.exports;
}

function liveOrder(id) {
  const now = new Date();
  return {
    _id: id,
    tenantId: "myonlineretail",
    customerId: "CUS-0001",
    region: "EU",
    status: "placed",
    placedAt: now,
    updatedAt: now,
    statusHistory: [{ status: "placed", at: now }],
    source: "live-demo",
  };
}

describe("advanceOnChange", { skip: !URI && "LOCAL_ATLAS_URI not set" }, () => {
  let client, database, advance, stream, fired;

  before(async () => {
    client = new MongoClient(URI);
    database = client.db(TEST_DATABASE);
    advance = loadFunction(client);
  });
  after(async () => {
    await database?.dropDatabase();
    await client?.close();
  });
  beforeEach(async () => {
    await stream?.close();
    await database.dropDatabase();
    await database.createCollection("orders");
    fired = [];
    // Full Document off, as it was in Atlas on Dec 17: update events carry no fullDocument.
    stream = database.collection("orders").watch([{ $match: MATCH }]);
    stream.on("change", (event) => fired.push(advance(event, STEP_MS)));
    await sleep(200); // let the change stream open before the first write
  });

  const order = (id) => database.collection("orders").findOne({ _id: id });
  async function waitForStatus(id, status, timeoutMs = 5000) {
    for (const deadline = Date.now() + timeoutMs; Date.now() < deadline; await sleep(50)) {
      if ((await order(id))?.status === status) return;
    }
    assert.fail(`${id} never reached ${status}`);
  }

  test("an inserted order walks to delivered, one step per event", async () => {
    await database.collection("orders").insertOne(liveOrder("ORD-199001"));

    await waitForStatus("ORD-199001", "delivered");
    await Promise.all(fired);

    const done = await order("ORD-199001");
    assert.deepEqual(done.statusHistory.map((step) => step.status), ["placed", "processing", "shipped", "delivered"]);
    assert.ok(done.statusHistory.slice(1).every((step) => step.by === "atlas-trigger"));
    const shipment = await database.collection("shipments").findOne({ _id: "SHP-199001" });
    assert.equal(shipment.status, "delivered");
    assert.equal(fired.length, 3); // insert + 2 status updates; "delivered" no longer matches, so the chain stops
  });

  test("seeded orders and non-status updates do not fire it", async () => {
    await database.collection("orders").insertOne({ ...liveOrder("ORD-100002"), source: undefined, status: "shipped" });
    await database.collection("orders").insertOne({ ...liveOrder("ORD-199002"), status: "delivered" });
    await database.collection("orders").updateOne({ _id: "ORD-199002" }, { $set: { note: "gift" } });
    await sleep(500);

    assert.equal(fired.length, 0);
    assert.equal((await order("ORD-100002")).status, "shipped");
  });

  test("a duplicate event moves the order only once", async () => {
    await stream.close();
    await database.collection("orders").insertOne(liveOrder("ORD-199003"));
    const event = { ns: { db: TEST_DATABASE, coll: "orders" }, documentKey: { _id: "ORD-199003" } };

    const results = await Promise.all([advance(event, 0), advance(event, 0)]);

    assert.deepEqual(results.toSorted(), [false, true]);
    assert.equal((await order("ORD-199003")).statusHistory.length, 2);
  });
});
