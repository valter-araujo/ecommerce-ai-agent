// Atlas Function of the Scheduled Trigger "advanceOrderStatus" (task TRG-01).
//
// Runs every minute (CRON "* * * * *", UTC). Moves each live-demo order one step:
// placed -> processing -> shipped -> delivered, but only after it spent MIN_SECONDS_IN_STEP
// in the current step, so every change is visible on stage.
//
// Atlas runs Trigger Functions as a system user that ignores roles. The filter on
// source "live-demo" is therefore the guard: the 300 seeded orders never change.
// Every date is a BSON Date in UTC. Only tests pass a Date; whatever Atlas passes is ignored.

const DATABASE = "retail_demo";
const LIVE_DEMO = "live-demo";
const UPDATED_BY = "atlas-trigger";
const MIN_SECONDS_IN_STEP = 60;
const MAX_ORDERS_PER_RUN = 50;
const NEXT_STATUS = { placed: "processing", processing: "shipped", shipped: "delivered" };
const SHIPPING_DAYS = 4;
// Same carriers as the synthetic data (backend/scripts/generate_data.py); the first of each region.
const CARRIER_BY_REGION = { US: "ParcelJet", EU: "EuroDash", LATAM: "Andes Express", APAC: "Lotus Logistics" };
const MS_PER_SECOND = 1000;
const MS_PER_DAY = 24 * 3600 * MS_PER_SECOND;

exports = async function (testNow) {
  const now = isDate(testNow) ? testNow : new Date();
  const database = clusterService().db(DATABASE);
  const orders = await ordersDueForNextStep(database.collection("orders"), now);
  const moved = [];
  for (const order of orders) {
    if (await advanceOrder(database, order, now)) moved.push(`${order._id}: ${order.status} -> ${NEXT_STATUS[order.status]}`);
  }
  console.log(`advanceOrderStatus: ${moved.length} order(s) moved`, JSON.stringify(moved));
  return moved;
};

function ordersDueForNextStep(orders, now) {
  const stepStartedBefore = new Date(now.getTime() - MIN_SECONDS_IN_STEP * MS_PER_SECOND);
  return orders
    .find(
      { source: LIVE_DEMO, status: { $in: Object.keys(NEXT_STATUS) }, updatedAt: { $lte: stepStartedBefore } },
      { _id: 1, status: 1, region: 1, tenantId: 1 },
    )
    .limit(MAX_ORDERS_PER_RUN)
    .toArray();
}

// One step for one order. The filter repeats the current status, so two overlapping runs
// cannot move the same order twice. Returns true when this run moved it.
async function advanceOrder(database, order, now) {
  const next = NEXT_STATUS[order.status];
  const result = await database.collection("orders").updateOne(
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
  const id = shipmentId(order._id);
  // region in the filter: on a sharded cluster an upsert must name the shard key (see scripts/seed.py).
  return shipments.updateOne(
    { _id: id, region: order.region },
    {
      $setOnInsert: {
        tenantId: order.tenantId,
        orderId: order._id,
        region: order.region,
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

// Not instanceof: a Date from another realm (the tests' vm sandbox) must count too.
function isDate(value) {
  return Object.prototype.toString.call(value) === "[object Date]";
}
