import { describe, it } from "node:test";
import assert from "node:assert";
import { RetrieverClient } from "../dist/index.js";

describe("RetrieverClient SDK", () => {
  it("should throw when required config parameters are missing", () => {
    assert.throws(
      () => new RetrieverClient({ apiKey: "", baseUrl: "http://localhost:8000", tenantId: "t1" }),
      /requires an apiKey/
    );
    assert.throws(
      () => new RetrieverClient({ apiKey: "key", baseUrl: "", tenantId: "t1" }),
      /requires a baseUrl/
    );
    assert.throws(
      () => new RetrieverClient({ apiKey: "key", baseUrl: "http://localhost:8000", tenantId: "" }),
      /requires a tenantId/
    );
  });

  it("should normalize baseUrl by stripping trailing slashes", () => {
    const client = new RetrieverClient({
      apiKey: "test-key",
      baseUrl: "http://localhost:8000///",
      tenantId: "t1",
    });
    assert.strictEqual(client.baseUrl, "http://localhost:8000");
  });

  it("should format search payload correctly", async () => {
    const originalFetch = globalThis.fetch;
    let capturedUrl = "";
    let capturedBody: any = null;

    globalThis.fetch = async (url: any, init: any) => {
      capturedUrl = url.toString();
      capturedBody = JSON.parse(init.body);
      return {
        ok: true,
        json: async () => ({
          results: [{ chunkId: "c1", content: "Test chunk", score: 0.95, metadata: {} }],
          total: 1,
          latency_ms: 12,
          strategy_used: "hybrid",
          cached: false,
        }),
      } as any;
    };

    try {
      const client = new RetrieverClient({
        apiKey: "ret_live_test_key",
        baseUrl: "http://localhost:8000",
        tenantId: "tenant-uuid-1",
      });

      const res = await client.search("test query", {
        enableColbertRerank: true,
        limit: 3,
      });

      assert.strictEqual(capturedUrl, "http://localhost:8000/v1/tenants/tenant-uuid-1/search");
      assert.strictEqual(capturedBody.query, "test query");
      assert.strictEqual(capturedBody.limit, 3);
      assert.strictEqual(capturedBody.reranker_engine, "colbert");
      assert.strictEqual(res.total, 1);
      assert.strictEqual(res.results[0].chunkId, "c1");
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("should fetch connector manifests and trigger sync (Battery #23)", async () => {
    const originalFetch = globalThis.fetch;
    let capturedUrl = "";

    globalThis.fetch = async (url: any) => {
      capturedUrl = url.toString();
      return {
        ok: true,
        json: async () => ({
          manifests: [
            {
              connector_type: "database_cdc",
              name: "Relational Database CDC",
              description: "CDC connector",
              icon: "database",
              supports_incremental: true,
              required_parameters: ["host", "database", "user", "tables"],
              optional_parameters: {},
            },
          ],
          total: 1,
        }),
      } as any;
    };

    try {
      const client = new RetrieverClient({
        apiKey: "ret_live_test_key",
        baseUrl: "http://localhost:8000",
        tenantId: "tenant-uuid-1",
      });

      const manifests = await client.listConnectorManifests();
      assert.strictEqual(capturedUrl, "http://localhost:8000/v1/admin/connectors/manifests");
      assert.strictEqual(manifests.length, 1);
      assert.strictEqual(manifests[0].connector_type, "database_cdc");
      assert.strictEqual(manifests[0].supports_incremental, true);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("should hit canonical OpenAPI endpoints for swarm, RLM, memory, and GoT", async () => {
    const calls: Array<{ url: string; method: string; body?: any }> = [];
    const originalFetch = globalThis.fetch;

    globalThis.fetch = async (url: any, init: any) => {
      const parsedBody = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
      calls.push({ url: String(url), method: init?.method || "GET", body: parsedBody });
      if (String(url).includes("/memory/nodes")) {
        return new Response(
          JSON.stringify([
            {
              id: "mem_1",
              tenant_id: "tenant-uuid-1",
              memory_type: "episodic",
              distilled_insight: "Use pgvector partial indexes.",
              importance_score: 0.9,
              stability_score: 2.0,
              created_at: 1700000000,
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({
          debate_id: "deb_1",
          winning_consensus: "Proceed with pgvector",
          consensus_confidence: 0.92,
          rounds_completed: 2,
          active_roles: ["planner", "forensic_auditor"],
          hallucinations_pruned: [],
          quorum_reached: true,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    };

    try {
      const client = new RetrieverClient({
        apiKey: "ret_live_test_key",
        baseUrl: "http://localhost:8000",
        tenantId: "tenant-uuid-1",
      });

      const memories = await client.queryCognitiveMemory("pgvector", 3);
      assert.strictEqual(memories[0].memory_id, "mem_1");
      assert.strictEqual(memories[0].content, "Use pgvector partial indexes.");

      await client.executeSwarmDebate("Evaluate pgvector", ["planner", "auditor"], 2);
      await client.executeRlmCode("Count docs", 2);
      await client.getHierarchicalMemory();
      await client.distillGoTPlan("plan_123", { target_layer: "L3_SEMANTIC" });

      assert.strictEqual(calls[0].url, "http://localhost:8000/v1/tenants/tenant-uuid-1/memory/nodes?query=pgvector&limit=3");
      assert.strictEqual(calls[1].url, "http://localhost:8000/v1/tenants/tenant-uuid-1/agentic/swarm/debate");
      assert.deepStrictEqual(calls[1].body.active_roles, ["planner", "forensic_auditor"]);
      assert.strictEqual(calls[1].body.prompt, "Evaluate pgvector");
      assert.strictEqual(calls[2].url, "http://localhost:8000/v1/tenants/tenant-uuid-1/rlm/analyze");
      assert.strictEqual(calls[2].body.max_depth, 2);
      assert.strictEqual(calls[3].url, "http://localhost:8000/v1/tenants/tenant-uuid-1/got/memory/hierarchy");
      assert.strictEqual(calls[4].url, "http://localhost:8000/v1/tenants/tenant-uuid-1/got/memory/distill");
      assert.strictEqual(calls[4].body.graph_id, "plan_123");
      assert.strictEqual(calls[4].body.target_layer, "L3_SEMANTIC");
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});
