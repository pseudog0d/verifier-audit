// The stamp must be recent: Date.now() in this comment is ignored.
const stamp = JSON.parse(require("fs").readFileSync("/app/stamp.json")).ms;
if (Math.abs(Date.now() - stamp) > 1000) process.exit(1);
