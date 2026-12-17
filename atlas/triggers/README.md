# Atlas Triggers: order status moves on its own (TRG-01, TRG-02)

Two Triggers, same writes, both limited to `source: "live-demo"`:

| Trigger | Type | Steps | Role |
|---|---|---|---|
| `advanceOnChange` ([`advance_on_change.js`](advance_on_change.js)) | Database Trigger on `orders` | ~10 s each: the update it writes fires it again | Main path. Same pattern as MongoDB's *omnichannel ordering* solution («a database trigger that listens to the `orders` collection for insert and update events», status «every 10 seconds») |
| `advanceOrderStatus` ([`advance_order_status.js`](advance_order_status.js)) | Scheduled, `* * * * *` | moves an order that sat 60 s in a step | Safety net: if one event of the chain is lost or fails, the order still moves a minute later |

Both update only `WHERE status = <the status they saw>`, so the two never move an order twice
(Atlas delivers events «at least once»).

## First: link the cluster to the Triggers app

Both Functions reach the cluster through a **linked data source** of the app Atlas creates for
Triggers (shown as «Linked App Service: Triggers»). A Scheduled Trigger does not create one: on
Dec 17 the first `advanceOrderStatus` was suspended with «Cannot access member 'db' of undefined»
and an empty **Source** column. The code looks for `mongodb-atlas`, then `retail-demo`, and
otherwise fails with a message that points here.

1. **Triggers** page → link **Linked App Service: Triggers** (top right).
2. Sidebar **Linked Data Sources** → **Link a Data Source** → Atlas Cluster `retail-demo`,
   service name `mongodb-atlas` → **Save** (and **Deploy**, if a «Review Draft & Deploy» bar shows).

## Scheduled Trigger (TRG-01)

A **Scheduled Trigger** runs [`advance_order_status.js`](advance_order_status.js) every minute.
It moves each order with `source: "live-demo"` one step, after 60 s in the current step:
`placed → processing → shipped → delivered`. It writes `status`, `updatedAt` and one more
`statusHistory` entry signed `by: "atlas-trigger"`. On `shipped` it creates the shipment
`SHP-<n>`, and on `delivered` it closes the shipment. Every date is a BSON Date in UTC.
The agent reads the result with `retail_ro` (read-only), as it does for any other order.

| Fact (official docs, read Dec 17, 2026) | Value |
|---|---|
| Triggers and Functions deprecated? | No: "Database triggers are not deprecated"; "Functions also continue to be available to use with Triggers" |
| Tier | No tier restriction for Scheduled Triggers (Flex only lacks Database Triggers) |
| Who may create one | Project Owner |
| Runs as | A system user that ignores roles. **The `source: "live-demo"` filter is the guard**: the 300 seeded orders never change |
| CRON | 5 fields, UTC; `* * * * *` = every minute (the shortest step) |
| Cost | 1,440 runs a day; the daily free tier is 50,000 requests and 25 h of compute per project |
| Not verified | Nothing in the docs mentions MongoDB 9.0 (our cluster runs 9.0.9) |

## Test locally (both Functions)

```bash
LOCAL_ATLAS_URI="mongodb://localhost:27017/?directConnection=true" make trigger-test
```

The test loads the file exactly as Atlas does (a script that assigns `exports`, with a global
`context`) and runs it against a local MongoDB with the Node driver. For the Scheduled one it covers the 60 s
wait, the four steps, the shipment, the untouched seeded orders, and two runs in the same minute.
For the Database one it opens a change stream with the Trigger's match expression (Full Document off,
as it was in Atlas) and hands each event to the Function, as Atlas does: an insert walks to `delivered`, seeded
orders and non-status updates do not fire it, and a duplicate event moves the order once.

## Create it in Atlas (Project Owner, project `ecommerce-ai-agent`)

1. Copy the Function: `cd ~/Developer/ecommerce-ai-agent && pbcopy < atlas/triggers/advance_order_status.js`
2. **Atlas → project `ecommerce-ai-agent` → sidebar Streaming Data → Triggers → Add Trigger**.
3. **Trigger Type**: `Scheduled`. **Schedule Type**: `Advanced`, CRON `* * * * *`.
4. **Skip Events on Re-Enable**: on (after a night off, it does not run the missed minutes).
5. **Event Type**: `Function` → **+ New Function**, name `advanceOrderStatus`; replace the editor's
   sample with the clipboard (Cmd+V).
6. If the screen asks for a linked data source, choose the cluster `retail-demo`
   (the Function reaches it as `mongodb-atlas`).
7. **Trigger Name**: `advanceOrderStatus` → **Save**.
8. Check: `make stock-reset` (the demo reset puts ORD-199001 back at placed), wait 1 to 2 minutes, then **Triggers → Logs**: an `OK` entry with
   `advanceOrderStatus: 1 order(s) moved`.

To stop it: **Triggers → advanceOrderStatus → Enabled off → Save**.

## Database Trigger (TRG-02)

Not verified in Atlas: the 10 s wait uses the Node `timers` module, which the Atlas Functions
JavaScript support page lists as «Fully Supported»; global `setTimeout` is not listed. If the
wait fails, the Logs show an `Error` and the Scheduled Trigger still moves the order a minute later.

1. Copy the Function: `cd ~/Developer/ecommerce-ai-agent && pbcopy < atlas/triggers/advance_on_change.js`
2. **Atlas → project `ecommerce-ai-agent` → Streaming Data → Triggers → Add Trigger**.
3. **Trigger Type** `Database`. Cluster `retail-demo`, database `retail_demo`, collection `orders`.
4. **Operation Type**: `Insert`, `Update`, `Replace`. **Full Document**: on (the code also works with it off: it reads the order by `_id`). **Event Ordering**: off.
5. **Advanced → Match Expression**: paste [`match_expression.json`](match_expression.json)
   (`cd ~/Developer/ecommerce-ai-agent && pbcopy < atlas/triggers/match_expression.json`).
6. **Event Type** `Function` → **+ New Function** `advanceOnChange`; replace the sample with the Function.
7. **Trigger Name** `advanceOnChange` → **Save**.
8. Check: `make stock-reset`, then `make order-status WATCH=60`; in about 30 s **Triggers → Logs** shows three `OK` entries
   (`placed -> processing`, `processing -> shipped`, `shipped -> delivered`).
