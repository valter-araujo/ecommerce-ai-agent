# Knowledge base (synthetic)

Invented policies and product guides of the fictional retailer MyOnlineRetail.
They are not real company policies and not legal advice. Public pages were read
as inspiration for good practice only; every text here is our own.

Format: one Markdown file per document. The header between `---` lines holds
the filter metadata. Each `## ` section becomes one chunk (one document in
`knowledge_documents`), so a citation is `[source, section]`.

| Field | Values |
|---|---|
| region | GLOBAL, US, EU, LATAM, APAC |
| topic | returns, shipping, orders, warranty, payments, fraud, inventory, promotions, product_care, loyalty, privacy, support, gift_cards |
| docType | policy, product_guide, faq |
| inspiredBy | optional: public page that inspired the rule (answer to "where does this rule come from?") |

## Languages

The files in this folder are English (`locale: en`). `pt-BR/` holds the Brazilian
Portuguese translation of every file, with the same name, the same header values
and the same sections in the same order. A translated chunk keeps the English
section slug in its id: `returns-eu#return-window` and `pt-BR/returns-eu#return-window`.

The search filters by `locale`: a pt-BR screen reads the pt-BR chunks; English and
Spanish screens read the English chunks. A change to a rule is made in both files.

## Contents (70 chunks per language)

| File | Region | Topic | Chunks |
|---|---|---|---|
| returns-global | GLOBAL | returns | 5 |
| returns-eu, withdrawal-eu | EU | returns | 3 + 3 |
| returns-us, returns-apac | US, APAC | returns | 1 + 1 |
| returns-latam | LATAM | returns | 3 |
| shipping-us, shipping-eu, shipping-latam-apac | US, EU, GLOBAL | shipping | 2 + 2 + 2 |
| delays-and-lost-parcels, delivery-problems | GLOBAL | shipping | 2 + 3 |
| order-changes, order-status | GLOBAL | orders | 3 + 4 |
| defects-warranty | GLOBAL | warranty | 3 |
| payments, payments-latam | GLOBAL, LATAM | payments | 3 + 1 |
| fraud-security | GLOBAL | fraud | 3 |
| stock-availability | GLOBAL | inventory | 3 |
| promotions | GLOBAL | promotions | 4 |
| care-footwear, care-outerwear, size-guide | GLOBAL | product_care | 2 + 3 + 3 |
| loyalty-plus | GLOBAL | loyalty | 2 |
| privacy, privacy-eu, privacy-latam | GLOBAL, EU, LATAM | privacy | 2 + 1 + 1 |
| support-channels, support-escalation | GLOBAL | support | 2 + 2 |
| gift-cards | GLOBAL | gift_cards | 1 |
