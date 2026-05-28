import { spawn, spawnSync } from "node:child_process";

const candidates = process.platform === "win32"
  ? [["py", []], ["python", []], ["python3", []]]
  : [["python3", []], ["python", []], ["py", []]];

function canRun(command, baseArgs) {
  const result = spawnSync(command, [...baseArgs, "--version"], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"]
  });
  return result.status === 0;
}

const selected = candidates.find(([command, baseArgs]) => canRun(command, baseArgs));

if (!selected) {
  console.error("No usable Python command found. Tried: " + candidates.map(([command]) => command).join(", "));
  process.exit(1);
}

const [command, baseArgs] = selected;
const child = spawn(command, [...baseArgs, ...process.argv.slice(2)], {
  stdio: "inherit",
  shell: false
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code ?? 0);
});
