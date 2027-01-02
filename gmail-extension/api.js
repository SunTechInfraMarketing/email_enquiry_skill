// Talks to the Enquiry Mail service on this computer. Nothing here goes to the internet.
export const SERVICE = "http://127.0.0.1:8765";

export class ServiceError extends Error {
  constructor(kind, message, details = {}) { super(message); this.kind = kind; this.details = details; }
}

const hex = (bytes) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");

// Another program could be using this port. So the service first proves that it knows our token, and only then gets the token or any email.
async function prove(token, signal) {
  const utf8 = new TextEncoder(), nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
  const { proof } = await request("GET", `/health?nonce=${nonce}`, undefined, { signal });
  const fail = () => { throw new ServiceError("pairing", "Connect this extension to Enquiry Mail in Settings."); };
  if (!token || !proof) fail();
  const key = await crypto.subtle.importKey("raw", await crypto.subtle.digest("SHA-256", utf8.encode(token)), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  if (proof !== hex(await crypto.subtle.sign("HMAC", key, utf8.encode(nonce)))) fail();
}

export async function call(method, path, body, { signal } = {}) {
  const { token } = path === "/v1/pair" ? {} : await chrome.storage.local.get({ token: "" });
  if (path !== "/v1/pair") await prove(token, signal);
  return request(method, path, body, { signal, token });
}

async function request(method, path, body, { signal, token }) {
  let res;
  try {
    res = await fetch(SERVICE + path, {
      method, signal, cache: "no-store", credentials: "omit", redirect: "error",
      headers: { ...(token && { authorization: `Bearer ${token}` }), ...(body !== undefined && { "content-type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body)
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ServiceError("offline", "Enquiry Mail isn't running on this computer. To start it, double-click start-enquiry-mail.cmd in the Enquiry Mail folder.");
  }
  const data = await res.json().catch(() => null);
  if (res.ok && data) return data;
  const { kind = "internal", message = "Enquiry Mail didn't answer as expected. Restart it and try again.", ...details } = data?.error ?? {};
  throw new ServiceError(kind, message, details);
}

// The service's state. Whether to check automatically is remembered, so the background script needs no extra request.
export async function getStatus() {
  const s = await call("GET", "/v1/status");
  await chrome.storage.local.set({ auto: s.settings.auto_analyse && s.gmail.connected, account: s.gmail.account });
  return s;
}

// Waits for a check to finish. Each request is short, because Chrome stops background scripts that wait longer.
export async function finished(job, options = {}) {
  while (job.status === "running") {
    options.signal?.throwIfAborted();
    options.onStage?.(job.stage);
    job = await call("GET", `/v1/analyses/${job.id}?wait=15`, undefined, options);
  }
  if (job.status === "failed") throw new ServiceError(job.error.kind, job.error.message);
  return job;
}
