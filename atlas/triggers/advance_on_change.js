// Atlas Function of the Database Trigger "advanceOnChange" (task TRG-02).
//
// Same pattern as MongoDB's omnichannel ordering solution: a Database Trigger on `orders`
// (insert, update, replace) waits STEP_SECONDS and moves a live-demo order one step;
// that update fires the Trigger again, so the order walks
// placed -> processing -> shipped -> delivered, about 10 s per step, without any polling.
//
// The Trigger's match expression lets through live-demo inserts and replaces, and any update
// that sets a status with a next step (see README). Atlas runs this Function as a system user that ignores roles, so the
// code checks source "live-demo" again. The update is conditional on the status it saw,
// so a duplicate event (Atlas delivers at least once) moves the order only once.
// The scheduled Trigger (advance_order_status.js) can stay on as a safety net: it only
// moves orders that sat 60 s in a step, which this chain never leaves.

const LIVE_DEMO = "live-demo";
const UPDATED_BY = "atlas-trigger";
const STEP_SECONDS = 10;
const NEXT_STATUS = { placed: "processing", processing: "shipped", shipped: "delivered" };
const SHIPPING_DAYS = 4;
// Same carriers as the synthetic data (backend/scripts/generate_data.py); the first of each region.
const CARRIER_BY_REGION = { US: "ParcelJet", EU: "EuroDash", LATAM: "Andes Express", APAC: "Lotus Logistics" };
const MS_PER_SECOND = 1000;
const MS_PER_DAY = 24 * 3600 * MS_PER_SECOND;

// Atlas passes only the change event; tests pass a shorter step.
exports = async function (changeEvent, stepMs = STEP_SECONDS * MS_PER_SECOND) {
  const { db: databaseName, coll } = changeEvent.ns;
  const database = clusterService().db(databaseName);
  const order = await changedOrder(database.collection(coll), changeEvent);
  if (!order || order.source !== LIVE_DEMO || !NEXT_STATUS[order.status]) return null;
  await wait(stepMs);
  const moved = await advanceOrder(database, coll, order, new Date());
  console.log(`advanceOnChange: ${order._id} ${order.status} -> ${moved ? NEXT_STATUS[order.status] : "(already moved)"}`);
  return moved;
};

// Update events carry fullDocument only when the Trigger has Full Document on. On Dec 17 it
// was off in Atlas: inserts moved, the Function's own updates did not. Reading the order by
// its _id makes the chain work either way.
function changedOrder(orders, changeEvent) {
  return changeEvent.fullDocument || orders.findOne({ _id: changeEvent.documentKey._id });
}

// The Node "timers" module is listed as fully supported in Atlas Functions.
function wait(ms) {
  const { setTimeout } = require("timers");
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function advanceOrder(database, ordersCollection, order, now) {
  const next = NEXT_STATUS[order.status];
  const result = await database.collection(ordersCollection).updateOne(
    { _id: order._id, source: LIVE_DEMO, status: order.status },
    { $set: { status: next, updatedAt: now }, $push: { statusHistory: { status: next, at: now, by: UPDATED_BY } } },
  );
  if (result.modifiedCount !== 1) return false;
  if (next === "shipped") await openShipment(database.collection("shipments"), order, now);
  if (next === "delivered") await closeShipment(database.collection("shipments"), order._id, now);
  return true;
}

function shipmentId(orderId) {
  return `SHP-${orderId.split("-")[1]}`;
}

function openShipment(shipments, order, now) {
  // region in the filter: on a sharded cluster an upsert must name the shard key (see scripts/seed.py).
  return shipments.updateOne(
    { _id: shipmentId(order._id), region: order.region },
    {
      $setOnInsert: {
        tenantId: order.tenantId,
        orderId: order._id,
        carrier: CARRIER_BY_REGION[order.region] || CARRIER_BY_REGION.US,
        trackingNumber: `TRK${order._id.split("-")[1]}`,
        status: "in_transit",
        eta: new Date(now.getTime() + SHIPPING_DAYS * MS_PER_DAY),
        source: LIVE_DEMO,
        events: [{ status: "picked_up", at: now, by: UPDATED_BY }],
      },
    },
    { upsert: true },
  );
}

function closeShipment(shipments, orderId, now) {
  return shipments.updateOne(
    { _id: shipmentId(orderId), source: LIVE_DEMO },
    { $set: { status: "delivered" }, $push: { events: { status: "delivered", at: now, by: UPDATED_BY } } },
  );
}

// The cluster as a linked data source of the Triggers app. Atlas names it "mongodb-atlas" by
// default; some screens name it after the cluster. Without any, Atlas suspends the Trigger with
// "Cannot access member 'db' of undefined", so say what to do instead.
const DATA_SOURCE_NAMES = ["mongodb-atlas", "retail-demo"];

function clusterService() {
  for (const name of DATA_SOURCE_NAMES) {
    const service = context.services.get(name);
    if (service) return service;
  }
  throw new Error(`No linked data source named ${DATA_SOURCE_NAMES.join(" or ")}: link the cluster retail-demo (atlas/triggers/README.md)`);
}
