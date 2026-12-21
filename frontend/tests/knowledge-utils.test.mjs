import test from "node:test";
import assert from "node:assert/strict";
import { encodeKnowledgeFile, validateKnowledgeFile, knowledgeHref, knowledgePath } from "../components/knowledge-utils.ts";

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
