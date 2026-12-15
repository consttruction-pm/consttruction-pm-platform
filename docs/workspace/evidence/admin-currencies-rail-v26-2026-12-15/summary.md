# CB-34 — Administrator rail Currencies row: functional witness

- Contract: `cubi-admin-currencies-rail-v26.v2`
- Measured tree: `gitHead` = `testedCodeSha` = `ccbd0fcaffec5c3a5f40e1da16f7fd0a50a7a31d`.
- Captured: 2026-12-15T04:06:33.744Z; preview http://127.0.0.1:4235; scenarios 6 pass / 0 fail; exceptions 0; console errors 0; API failures 0.
- `evidenceCommitSha` was — at capture time, as it must be: the commit that holds this directory does not exist while the run is being measured.
- Requests the page issued during the run (2), from `interactionWrites`:

  - `POST /api/projects/preview-rps-01/open`

## Scenarios, with the fields the harness wrote

| id | what it scores | measured |
| --- | --- | --- |
| 01 | the Administrator rail keeps exactly one enabled Currencies row bound to the shipped command | `buttonCount` 10<br>`currenciesRow` {"id":"admin.currencies","label":"Currencies","textLabel":"","command":"admin.currencies","window":null,"disabled":false,"title":"Currencies","reason":"","visible":true}<br>`retiredNodes` 0<br>`denialNodes` 0 |
| 02 | pressing that rail row opens Help's Currencies table in the Administration window | `heading` Administration<br>`adminTab` currencies<br>`rows` ["USD"]<br>`baseRow` USD<br>`editControls` 1<br>`clickAttempts` 2<br>`rowGeometry` {"present":true,"rect":{"x":1404,"y":491,"w":34,"h":34},"viewport":{"w":1440,"h":900},"hit":"path","ownsPoint":true,"scroller":{"node":"DIV.cp-tool-rail-scroll","scrollTop":1490,"scrollHeight":4425,"clientHeight":656},"rail":{"side":"right","x":1400,"w":40,"h":701}}<br>`pressClicks` [{"trusted":true,"onRow":null,"prevented":false,"target":"HTML"},{"trusted":true,"onRow":"admin.currencies","prevented":false,"target":"BUTTON"}]<br>`clickWrites` [] |
| 03 | the rail table is the dictionary GET /administration/currencies answers | `endpointStatus` 200<br>`contractVersion` p6-administration-api.v1<br>`serverRows` ["USD"]<br>`domRows` ["USD"]<br>`serverBase` USD |
| 04 | a stored preference naming the retired id degrades without losing the family | `preferenceKeyShape` cubi:workspace-toolbars:v2:<local-user><br>`preferenceWrittenByUi` 1<br>`beforeIds` ["prefs.user","enterprise.users","enterprise.security","enterprise.audit","admin.language","admin.calendar","admin.permissions","admin.categories","admin.currencies","admin.settings"]<br>`afterButtonIds` ["prefs.user","enterprise.users","enterprise.security","enterprise.audit","admin.language","admin.calendar","admin.permissions","admin.categories","admin.currencies","admin.settings"]<br>`afterCurrencies` [{"id":"admin.currencies","label":"Currencies","textLabel":"","command":"admin.currencies","window":null,"disabled":false,"title":"Currencies","reason":"","visible":true}]<br>`storedIdsAfterLoad` ["enterprise.currencies","prefs.user","enterprise.users","enterprise.security","enterprise.audit","admin.language","admin.calendar","admin.permissions","admin.categories","admin.currencies","admin.settings"]<br>`railMenuAnchor` {"found":true,"railScroll":true,"side":"right","label":"Customize toolbars","locked":"settings"}<br>`reloadWrites` [{"method":"POST","url":"http://127.0.0.1:4235/api/projects/preview-rps-01/open"}]<br>`preferenceWrites` 0 |
| 05 | fa/RTL renders the same single enabled Currencies row | `label` ارزها<br>`direction` rtl<br>`railDirection` rtl<br>`disabled` false<br>`overflow` 0<br>`buttonCount` 10<br>`retiredNodes` 0 |
| 06 | the run issues no exception, console error, 5xx or project-data write | `writeCount` 2<br>`writes` [{"method":"POST","url":"http://127.0.0.1:4235/api/projects/preview-rps-01/open"},{"method":"POST","url":"http://127.0.0.1:4235/api/projects/preview-rps-01/open"}] |

## What the numbers settle

- The rail renders one Currencies row and it is `admin.currencies` (enabled, visible, `retiredNodes` 0, `denialNodes` 0); the family keeps 10 rows.
- Pressing it selected the `currencies` tab of the Administration window over 1 stored rows (USD), base `USD`, no `[data-admin-currency-error]` — 2 press(es). The row owned its press point: rect {"x":1404,"y":491,"w":34,"h":34} inside a 1440×900 viewport, rail side `right`, scroller {"node":"DIV.cp-tool-rail-scroll","scrollTop":1490,"scrollHeight":4425,"clientHeight":656}, and the page's own click sensor recorded 1 trusted click(s) landing on `admin.currencies` out of 2 the document saw; the first press did not take, and the harness recorded why: {"error":"WAIT_TIMEOUT: administration window on the currencies tab","geometry":{"present":true,"rect":{"x":1404,"y":491,"w":34,"h":34},"viewport":{"w":1440,"h":900},"hit":"path","ownsPoint":true,"scroller":{"node":"DIV.cp-tool-rail-scroll","scrollTop":1490,"scrollHeight":4425,"clientHeight":656},"rail":{"side":"right","x":1400,"w":40,"h":701}},"sensor":{"clicks":[{"trusted":true,"onRow":null,"prevented":false,"target":"HTML"}]},"buttonRect":{"w":34,"h":34,"x":1404,"y":491},"hitTarget":"path.[object","hitIsButton":true,"windowTabs":["schedule*","project"],"administrationRendered":false,"adminActiveTab":null}.
- The same ids came back from `GET /api/projects/preview-rps-01/administration/currencies` at status 200 with contract `p6-administration-api.v1`, in the same order - which is the runtime form of "the currency dictionary has a server contract", the claim the removed row made the opposite of.
- A stored preference that still names `enterprise.currencies` came back after a reload as 10 rows with no trace of it: the document was written by the product through the rail's own Customize button (reached from the family's `.cp-tool-rail-scroll`, rail side `right`, icon `settings`) on 1 preference key, the retired id was planted in it, and the degradation made 0 toolbar/preference request out of 1 the reload issued (project-data writes: 0) - localStorage is the only store (apps/web/src/workspace-toolbar-config.ts has no server mirror).
- fa/RTL rendered the same single enabled row as "ارزها" across 10 rail rows: `direction` `rtl` on the document and `rtl` computed on the family, `disabled` false, `overflow` 0px, `retiredNodes` 0.
- The run wrote 2 request(s) total, 0 to a project-data path and 0 to the dictionary itself.

## Frames

| file | bytes | sha256 (first 16) |
| --- | --- | --- |
| 01-administrator-rail-en.png | 218641 | 7bb29e8ca83a9548 |
| 02-currencies-table-from-rail.png | 124687 | d8cc2ee781bc75dc |
| 04-stale-preference-rail-en.png | 89650 | 59af6810b72fb699 |
| 05-administrator-rail-fa.png | 80335 | fd7ba5fec8b3ddc4 |

No two frames share a hash, so every capture is a distinct page state.

`enterprise.currencies` appears in exactly two kinds of field in this artifact, both of them records of the *stored* preference: `planted` (the id the witness wrote through the rail's own Customize menu) and `storedIdsAfterLoad` (1 of 11 ids the product read back). It is in no rendered field - the renderer refuses the artifact if it is - and the retired-node census is 0 in en, 0 in fa.
