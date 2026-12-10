const { createWriteStream } = require("node:fs");
const { chmod, copyFile, rename, rm, stat } = require("node:fs/promises");
const { createHash, timingSafeEqual } = require("node:crypto");
const { spawn } = require("node:child_process");
const { tmpdir } = require("node:os");
const path = require("node:path");
const { Transform } = require("node:stream");
const { pipeline } = require("node:stream/promises");
const { setTimeout: wait } = require("node:timers/promises");

const model = "gemma-3-270m-it";
const modelHash = "0ef57d2c838458a1952664260dcba38e5bdda37494f3af732f06e4add24068e3";
const modelBytes = 291545600;
const modelUrl = "https://huggingface.co/ggml-org/gemma-3-270m-it-GGUF/resolve/e7647be17ae1108f2f605ed061ca0608b171afff/gemma-3-270m-it-Q8_0.gguf";
const modelPath = path.join(tmpdir(), `${modelHash}.gguf`);
const runtime = path.join(process.env.LAMBDA_TASK_ROOT || path.dirname(__dirname), "runtime");
const port = 17163;
const localOrigin = `http://127.0.0.1:${port}`;
let startup;

function reply(statusCode, error) {
  return {
    statusCode,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    body: JSON.stringify({ error }),
  };
}

async function prepareModel() {
  if ((await stat(modelPath).catch(() => null))?.size === modelBytes) return;

  const partial = `${modelPath}.download`;
  try {
    const response = await fetch(modelUrl, { signal: AbortSignal.timeout(32000) });
    if (!response.ok || !response.body) throw new Error(`Gemma download HTTP ${response.status}`);

    const digest = createHash("sha256");
    let received = 0;
    await pipeline(response.body, new Transform({
      transform(chunk, encoding, callback) {
        received += chunk.length;
        if (received > modelBytes) return callback(new Error("Unexpected Gemma model size"));
        digest.update(chunk);
        callback(null, chunk);
      },
    }), createWriteStream(partial, { mode: 0o600 }));
    if (received !== modelBytes || digest.digest("hex") !== modelHash) {
      throw new Error("Gemma checksum mismatch");
    }
    await rename(partial, modelPath);
  } finally {
    await rm(partial, { force: true });
  }
}

async function boot() {
  await prepareModel();
  const loader = path.join(tmpdir(), "slopeflow-ld-musl");
  await copyFile(path.join(runtime, "ld-musl-x86_64.so.1"), loader);
  await chmod(loader, 0o700);
  const server = spawn(loader, [
    "--library-path", runtime, path.join(runtime, "llama-server"),
    "--host", "127.0.0.1", "--port", String(port), "--model", modelPath,
    "--alias", model, "--ctx-size", "2048", "--parallel", "1",
    "--threads", "1", "--threads-batch", "1", "--n-gpu-layers", "0", "--log-disable",
  ], {
    cwd: runtime,
    env: { PATH: process.env.PATH, LD_LIBRARY_PATH: runtime },
    stdio: "ignore",
  });
  server.unref();
  let failure;
  server.once("error", error => { failure = error; });
  server.once("exit", (code, signal) => {
    failure = new Error(`Gemma process exited (${code ?? signal})`);
    startup = undefined;
  });

  try {
    const deadline = Date.now() + 12000;
    while (Date.now() < deadline) {
      if (failure) throw failure;
      const health = await fetch(`${localOrigin}/health`, { signal: AbortSignal.timeout(700) }).catch(() => null);
      if (health?.ok) return;
      await wait(150);
    }
    throw new Error("Gemma startup timed out");
  } catch (error) {
    server.kill();
    throw error;
  }
}

exports.handler = async function handler(event, context) {
  if (context) context.callbackWaitsForEmptyEventLoop = false;
  const token = process.env.GEMMA_ENDPOINT_TOKEN;
  const bearer = event.headers?.authorization || "";
  if (!token) return reply(503, "Inference service requires configuration");
  const expected = Buffer.from(`Bearer ${token}`);
  const provided = Buffer.from(bearer);
  if (provided.length !== expected.length || !timingSafeEqual(provided, expected)) {
    return reply(401, "Authentication required");
  }
  if (event.httpMethod !== "POST") return reply(405, "POST required");
  if (event.isBase64Encoded || Buffer.byteLength(event.body ?? "") > 24000) {
    return reply(413, "Request exceeds the text inference limit");
  }

  let input;
  try {
    input = JSON.parse(event.body);
  } catch {
    return reply(400, "A JSON body is required");
  }
  const message = input?.messages?.[0];
  if (input?.model !== model || !Array.isArray(input.messages) || input.messages.length !== 1 ||
      message?.role !== "user" || typeof message.content !== "string" || !message.content.trim() ||
      input.response_format?.type !== "json_schema") {
    return reply(400, "A Gemma text request with a JSON schema is required");
  }

  try {
    startup ??= boot().catch(error => { startup = undefined; throw error; });
    await startup;
    const response = await fetch(`${localOrigin}/v1/chat/completions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model, messages: [message], response_format: input.response_format,
        max_tokens: 512, temperature: 0.2, stream: false }),
      signal: AbortSignal.timeout(25000),
    });
    if (!response.ok) throw new Error(`Gemma returned HTTP ${response.status}`);
    return {
      statusCode: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
      body: await response.text(),
    };
  } catch (error) {
    console.error("Gemma inference failed", error.message);
    return reply(502, "Gemma inference is temporarily unavailable");
  }
};
