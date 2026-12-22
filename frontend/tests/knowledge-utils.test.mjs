import test from "node:test";
import assert from "node:assert/strict";
import { encodeKnowledgeFile, validateKnowledgeFile, knowledgeHref, knowledgePath, createKnowledgeRequestIds, findKnowledgeGrant } from "../components/knowledge-utils.ts";

const file = (content, name = "handbook.md") => new File([content], name);

test("uploads preserve exact Unicode, HTML-looking text and bytes", async () => {
  const content = '# Policy\nनमस्ते 🦦\r\n<script>alert("not executed")</script>\n';
  assert.equal(Buffer.from(await encodeKnowledgeFile(file(content)), "base64").toString("utf8"), content);
  const bom = new Uint8Array([0xef, 0xbb, 0xbf, ...new TextEncoder().encode("Hello")]);
  assert.deepEqual(Buffer.from(await encodeKnowledgeFile(file(bom)), "base64"), Buffer.from(bom));
});

test("maximum-size input is accepted without truncation or call-stack overflow", async () => {
  const content = "a".repeat(256 * 1024);
  const encoded = await encodeKnowledgeFile(file(content, "limit.txt"));
  assert.equal(Buffer.from(encoded, "base64").byteLength, 256 * 1024);
  assert.equal(Buffer.from(encoded, "base64").toString(), content);
});

test("empty, oversized, unsupported and path-like files are rejected", () => {
  for (const entry of [
    { name: "empty.txt", size: 0 }, { name: "large.md", size: 256 * 1024 + 1 },
    { name: "report.pdf", size: 1 }, { name: "../secret.txt", size: 1 },
    { name: "a\\b.md", size: 1 }, { name: "a\nb.txt", size: 1 },
    { name: ".hidden.txt", size: 1 }, { name: "x".repeat(180) + ".txt", size: 1 },
  ]) assert.throws(() => validateKnowledgeFile(entry));
  validateKnowledgeFile({ name: "POLICY.TXT", size: 1 });
});

test("invalid UTF-8 and non-readable/control-only content is rejected", async () => {
  for (const content of [new Uint8Array([0xff, 0xfe]), " \n\t", "hello\0world", "hello\x01world"]) {
    await assert.rejects(() => encodeKnowledgeFile(file(content)));
  }
});

test("route helpers keep supplied IDs within their URL segments", () => {
  assert.equal(knowledgePath("workspace/one", "source?other=1"), "/api/workspaces/workspace%2Fone/knowledge/sources/source%3Fother%3D1");
  assert.equal(knowledgeHref("workspace/one", "source?other=1"), "/workspaces/workspace%2Fone/knowledge/source%3Fother%3D1");
});


test("a transport retry retains its UUID until confirmed success or changed input", () => {
  let sequence = 0;
  const requests = createKnowledgeRequestIds(() => `request-${++sequence}`);
  const body = { expected_revision: 1, content_base64: "cHJpdmF0ZQ==" };
  const first = requests.forBody(body);
  // Retrying after a lost response must recover the original backend attempt.
  assert.equal(requests.forBody({ ...body }), first);
  assert.equal(sequence, 1);
  assert.notEqual(requests.forBody({ ...body, expected_revision: 2 }), first);
  const second = requests.forBody({ ...body, expected_revision: 2 });
  requests.clear();
  assert.notEqual(requests.forBody({ ...body, expected_revision: 2 }), second);
});

test("member lookup finds an existing grant beyond the first 100 records", async () => {
  const grants = Array.from({ length: 205 }, (_, number) => ({ userId: `member-${number}`, access: "reader", enabled: true, revision: number + 1 }));
  const offsets = [];
  const found = await findKnowledgeGrant(async offset => {
    offsets.push(offset);
    return { grants: grants.slice(offset, offset + 100), total: grants.length };
  }, "member-204", () => false);
  assert.equal(found.revision, 205);
  assert.deepEqual(offsets, [0, 100, 200]);
});

test("empty or shortened grant pages stop lookup safely", async () => {
  let calls = 0;
  assert.equal(await findKnowledgeGrant(async () => { calls++; return { grants: [], total: 100 }; }, "absent", () => false), null);
  assert.equal(calls, 1);
  assert.equal(await findKnowledgeGrant(async () => ({ grants: [{ userId: "another", access: "reader", enabled: true, revision: 1 }], total: 1 }), "absent", () => false), null);
});

test("a cancelled or denied lookup cannot publish an old member grant", async () => {
  let cancelled = true, calls = 0;
  const load = async () => { calls++; cancelled = true; return { grants: [{ userId: "old-member", access: "contributor", enabled: true, revision: 7 }], total: 1 }; };
  assert.equal(await findKnowledgeGrant(load, "old-member", () => cancelled), undefined);
  assert.equal(calls, 0);
  cancelled = false;
  assert.equal(await findKnowledgeGrant(load, "old-member", () => cancelled), undefined);
  await assert.rejects(() => findKnowledgeGrant(async () => { throw new Error("Access denied"); }, "member", () => false), /Access denied/);
});

test("agent version comparisons distinguish structured knowledge bindings", async () => {
  const { flatten } = await import("../components/agent-types.ts");
  const first = flatten({ knowledge_sources: [{ source_id: "source-a", grant_revision: 1 }] });
  const second = flatten({ knowledge_sources: [{ source_id: "source-a", grant_revision: 2 }] });
  assert.notEqual(first.knowledge_sources, second.knowledge_sources);
  assert.equal(flatten({ tags: ["legal", "policy"] }).tags, "legal, policy");
});
