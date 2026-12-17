# Atlas Trigger: order status moves on its own (TRG-01)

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

## Test locally

```bash
LOCAL_ATLAS_URI="mongodb://localhost:27017/?directConnection=true" make trigger-test
```

The test loads the file exactly as Atlas does (a script that assigns `exports`, with a global
`context`) and runs it against a local MongoDB with the Node driver. It covers the 60 s wait,
the four steps, the shipment, the untouched seeded orders, and two runs in the same minute.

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
8. Check: `make demo-order`, wait 1 to 2 minutes, then **Triggers → Logs**: an `OK` entry with
   `advanceOrderStatus: 1 order(s) moved`.

To stop it: **Triggers → advanceOrderStatus → Enabled off → Save**.
