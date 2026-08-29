const apiTarget = process.env.VITE_API_TARGET || "http://127.0.0.1:8000";
const healthUrl = `${apiTarget}/api/health`;
const expectedApiVersion = "3.3.2";

async function backendReady() {
  try {
    const response = await fetch(healthUrl, {
      signal: AbortSignal.timeout(2000)
    });

    if (!response.ok) {
      return false;
    }

    const payload = await response.json();
    return payload?.status === "ok" && payload?.version === expectedApiVersion;
  } catch {
    return false;
  }
}

if (!(await backendReady())) {
  console.error("");
  console.error("Bristol Flood Twin frontend was NOT started.");
  console.error(`Compatible FastAPI V${expectedApiVersion} is not available at ${apiTarget}.`);
  console.error("");
  console.error("Recommended:");
  console.error("  From the project root run:");
  console.error("    python launch.py");
  console.error("");
  console.error("Or start FastAPI first and verify:");
  console.error(`  ${healthUrl}`);
  console.error("");
  process.exit(2);
}

console.log(`FastAPI health check passed: ${healthUrl}`);
console.log("Starting Vite directly...");

let createServer;
try {
  ({ createServer } = await import("vite"));
} catch {
  console.error("");
  console.error("Vite is not installed in frontend/node_modules.");
  console.error("Run:");
  console.error("  npm install");
  console.error("Then:");
  console.error("  npm run dev");
  process.exit(3);
}

const server = await createServer({
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true
  }
});

await server.listen();
server.printUrls();

let closing = false;

async function closeServer() {
  if (closing) {
    return;
  }

  closing = true;
  await server.close();
  process.exit(0);
}

process.on("SIGINT", closeServer);
process.on("SIGTERM", closeServer);
