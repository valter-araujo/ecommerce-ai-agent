// Runs the Atlas Function file as Atlas does (a script that assigns `exports`, with a
// global `context`) against a local MongoDB. Skipped unless LOCAL_ATLAS_URI is set:
//   LOCAL_ATLAS_URI="mongodb://localhost:27017/?directConnection=true" make trigger-test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, beforeEach, describe, test } from "node:test";
import vm from "node:vm";

import { MongoClient } from "mongodb";

const URI = process.env.LOCAL_ATLAS_URI;
const TEST_DATABASE = "retail_demo_trigger_test";
const FUNCTION_FILE = new URL("./advance_order_status.js", import.meta.url);
const T0 = new Date("2026-12-18T00:50:00Z");
const minutesAfterT0 = (minutes) => new Date(T0.getTime() + minutes * 60_000);

// The Function names "retail_demo"; the test points every database name at its own database.
function loadFunction(client, linkedName = "mongodb-atlas") {
  const context = { services: { get: (service) => (service === linkedName ? { db: () => client.db(TEST_DATABASE) } : undefined) } };
  const sandbox = { context, console: { log() {} }, exports: undefined };
  vm.runInNewContext(readFileSync(FUNCTION_FILE, "utf8"), sandbox);
  return sandbox.exports;
}

function liveOrder(id, region = "EU") {
  return {
    _id: id,
    tenantId: "myonlineretail",
    customerId: "CUS-0001",
    region,
    status: "placed",
    placedAt: T0,
    updatedAt: T0,
    statusHistory: [{ status: "placed", at: T0 }],
    source: "live-demo",
  };
}

describe("advanceOrderStatus", { skip: !URI && "LOCAL_ATLAS_URI not set" }, () => {
  let client, database, advance;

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
    await database.dropDatabase();
    await database.collection("orders").insertMany([
      liveOrder("ORD-199001"),
      { ...liveOrder("ORD-100002"), source: undefined, status: "shipped" },
    ]);
  });

  const order = (id) => database.collection("orders").findOne({ _id: id });
  const shipment = (id) => database.collection("shipments").findOne({ _id: id });

  test("waits 60 s in a step before moving", async () => {
    assert.equal((await advance(minutesAfterT0(0.5))).length, 0);
    assert.equal((await order("ORD-199001")).status, "placed");
  });

  test("moves one step per run, placed to delivered, with history in UTC", async () => {
    for (const minute of [1, 2, 3, 4]) await advance(minutesAfterT0(minute));

    const done = await order("ORD-199001");
    assert.equal(done.status, "delivered");
    assert.deepEqual(done.updatedAt, minutesAfterT0(3));
    assert.deepEqual(
      done.statusHistory.map((step) => [step.status, step.at.toISOString(), step.by]),
      [
        ["placed", "2026-12-18T00:50:00.000Z", undefined],
        ["processing", "2026-12-18T00:51:00.000Z", "atlas-trigger"],
        ["shipped", "2026-12-18T00:52:00.000Z", "atlas-trigger"],
        ["delivered", "2026-12-18T00:53:00.000Z", "atlas-trigger"],
      ],
    );
  });

  test("opens the shipment when shipped and closes it when delivered", async () => {
    for (const minute of [1, 2]) await advance(minutesAfterT0(minute));
    const open = await shipment("SHP-199001");
    assert.equal(open.status, "in_transit");
    assert.equal(open.carrier, "EuroDash");
    assert.equal(open.orderId, "ORD-199001");
    assert.deepEqual(open.eta, new Date("2026-12-22T00:52:00Z"));

    await advance(minutesAfterT0(3));
    const closed = await shipment("SHP-199001");
    assert.equal(closed.status, "delivered");
    assert.deepEqual(closed.events.map((event) => event.status), ["picked_up", "delivered"]);
  });

  test("never touches orders that are not live-demo", async () => {
    for (const minute of [1, 2, 3, 4]) await advance(minutesAfterT0(minute));
    const seeded = await order("ORD-100002");
    assert.equal(seeded.status, "shipped");
    assert.equal(seeded.statusHistory.length, 1);
    assert.equal(await shipment("SHP-100002"), null);
  });

  test("finds the cluster when the data source is named after it", async () => {
    await loadFunction(client, "retail-demo")(minutesAfterT0(1));
    assert.equal((await order("ORD-199001")).status, "processing");
  });

  test("without a linked data source it says how to fix it", async () => {
    await assert.rejects(loadFunction(client, "none")(minutesAfterT0(1)), /No linked data source .* link the cluster retail-demo/);
  });

  test("ignores an argument that is not a Date (whatever Atlas passes)", async () => {
    await database.collection("orders").updateOne({ _id: "ORD-199001" }, { $set: { updatedAt: new Date(0) } });
    assert.equal((await advance({ some: "event" })).length, 1);
  });

  test("two runs at the same minute move an order only once", async () => {
    const [first, second] = await Promise.all([advance(minutesAfterT0(1)), advance(minutesAfterT0(1))]);
    assert.equal(first.length + second.length, 1);
    assert.equal((await order("ORD-199001")).statusHistory.length, 2);
  });
});
