import { createWizardFieldNames } from "file:///D:/CUBI/Documents/GitHub/cubi-line1-pub001/apps/web/src/workspace-create-wizard.ts";
const names = createWizardFieldNames("resource");
console.log("len", names.length);
for (const n of names) console.log(JSON.stringify(n), [...n].map((c) => c.charCodeAt(0)).filter((x) => x > 127));
