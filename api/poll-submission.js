// Takes "found a missing poll" entries from /polls/ and holds them for review.
// Review them with tools/polls.py. Talks to Upstash over REST, so no dependencies.
const crypto = require("crypto");
const listed = require("../polls/polls.json");

// The database is shared with other projects: keep every key under "bigpolls:".
const PENDING = "bigpolls:pending"; // hash: post id -> submission JSON
const RATE = "bigpolls:rate:"; // per-visitor counter, expires after an hour
const MAX_PENDING = 500;
const MAX_PER_HOUR = 10;

const POST_URL =
  /^(?:https?:\/\/)?(?:www\.|mobile\.)?(?:x|twitter)\.com\/([A-Za-z0-9_]{1,15})\/status\/(\d{1,20})(?:[/?#].*)?$/i;

async function redis(...command) {
  const res = await fetch(process.env.KV_REST_API_URL, {
    method: "POST",
    headers: { Authorization: `Bearer ${process.env.KV_REST_API_TOKEN}` },
    body: JSON.stringify(command),
  });
  const body = await res.json();
  if (!res.ok || body.error) throw new Error(body.error || `Redis ${res.status}`);
  return body.result;
}

module.exports = async (req, res) => {
  const fail = (status, error) => res.status(status).json({ error });
  res.setHeader("Cache-Control", "no-store");

  if (req.method !== "POST") return fail(405, "Method not allowed.");
  if (!String(req.headers["content-type"] || "").startsWith("application/json")) {
    return fail(415, "Send JSON.");
  }
  let input;
  try {
    input = req.body || {};
  } catch {
    return fail(400, "Send JSON.");
  }
  // Hidden field that only bots fill in.
  if (input.website) return res.status(201).json({ ok: true });

  const match = POST_URL.exec(String(input.url || "").trim());
  if (!match) return fail(400, "Paste the link to the post. It looks like https://x.com/name/status/123\u2026");
  const votes = Number(String(input.votes || "").replace(/[,\s]/g, ""));
  if (!Number.isInteger(votes) || votes < 1 || votes > 1e9) {
    return fail(400, "Enter the total vote count shown under the poll, like 1,234,567.");
  }
  const [, author, id] = match;

  if (listed.some((p) => p.url.endsWith(`/status/${id}`))) {
    return fail(409, "That post is already on the list.");
  }

  try {
    const ip = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim();
    const rateKey = RATE + crypto.createHash("sha256").update(ip).digest("hex").slice(0, 24);
    const count = await redis("INCR", rateKey);
    if (count === 1) await redis("EXPIRE", rateKey, 3600);
    if (count > MAX_PER_HOUR) return fail(429, "That\u2019s a lot of entries. Try again in an hour.");

    if ((await redis("HLEN", PENDING)) >= MAX_PENDING) {
      return fail(503, "The review queue is full right now. Try again later.");
    }
    const entry = {
      url: `https://x.com/${author}/status/${id}`,
      author,
      votes,
      submittedAt: new Date().toISOString(),
    };
    if (!(await redis("HSETNX", PENDING, id, JSON.stringify(entry)))) {
      return fail(409, "Someone already sent that one in. It\u2019s waiting for review.");
    }
    return res.status(201).json({ ok: true });
  } catch (err) {
    console.error(err);
    return fail(500, "Could not save it. Try again later.");
  }
};
