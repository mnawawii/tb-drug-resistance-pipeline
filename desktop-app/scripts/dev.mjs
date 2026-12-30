import { spawn } from "node:child_process";

const procs = [
  spawn("node", ["server/index.mjs"], { stdio: "inherit" }),
  spawn("npm", ["--prefix", "web", "run", "dev"], { stdio: "inherit" }),
];

process.on("SIGINT", () => {
  procs.forEach((p) => p.kill("SIGINT"));
  process.exit(0);
});
