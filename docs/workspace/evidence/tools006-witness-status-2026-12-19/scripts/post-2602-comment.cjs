// Posts the assembled landing comment for PR #2602 and reads it back from the API, comparing bytes.
// The body never passes through a shell string, so backticks and pipes survive intact.
const fs = require("fs");
const cp = require("child_process");
const path = require("path");

const TEMP = process.env.TEMP || "/tmp";
const R = "consttruction-pm/consttruction-pm-platform";
const PR = 2602;
const src = path.join(TEMP, "land-2602-comment.md");
const local = fs.readFileSync(src);
const body = local.toString("utf8");

// Refuse to post anything structurally broken.
const fence = (body.match(/^```/gm) || []).length;
if (fence % 2 !== 0) throw new Error("unbalanced code fences: " + fence);
for (let i = 0; i < body.length; i++) {
  if (body.codePointAt(i) === 0xfffd) throw new Error("replacement char at " + i);
}
for (const needle of [
  "LEDGER GREEN pr=" + PR + " checks=28 red=0",
  "4af04b02ec69e159ede22a2d2f0458ace5688ea6",
  "53c7212ad56692ec86048ce9f4d5768fb0514427",
  "cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06",
  "ALL_WORKFLOWS_GREEN",
  "Deployment has completed"
]) {
  if (!body.includes(needle)) throw new Error("missing required text: " + needle);
}

const mode = process.argv[2] || "check";
if (mode === "check") {
  console.log("precheck_ok bytes=" + local.length + " fences=" + fence);
  process.exit(0);
}

const payload = path.join(TEMP, "pr2602-comment-payload.json");
fs.writeFileSync(payload, JSON.stringify({ body: body }), "utf8");

function gh(args) {
  let last = "";
  for (let a = 0; a < 5; a++) {
    try {
      return cp.execFileSync("gh", args, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    } catch (e) {
      last = String(e.message || e);
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 6000);
    }
  }
  throw new Error("gh failed after retries: " + last);
}

const created = JSON.parse(gh(["api", "-X", "POST", "repos/" + R + "/issues/" + PR + "/comments", "--input", payload]));
const url = created.html_url;
const id = created.id;
console.log("posted=" + url + " id=" + id + " sent_bytes=" + local.length);
fs.writeFileSync(path.join(TEMP, "land-2602-comment-url.txt"), url + "\n", "utf8");

const got = JSON.parse(gh(["api", "repos/" + R + "/issues/comments/" + id]));
const back = Buffer.from(got.body, "utf8");
console.log("readback_bytes=" + back.length + " byte_identical=" + (back.equals(local)) + " sha_local=" +
  cp.execFileSync("certutil", ["-hashfile", src, "SHA256"], { encoding: "utf8" }).split(/\r?\n/)[1]);
console.log("readback_url_stored_at=" + got.created_at);
