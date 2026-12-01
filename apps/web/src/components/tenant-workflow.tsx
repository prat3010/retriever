"use client";

import { useState } from "react";
import { useConfigureN8nWebhook, useN8nSpec } from "@/hooks/use-workflow";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { VisualDagCanvas } from "@/components/visual-dag-canvas";
import { Workflow, Webhook } from "lucide-react";

interface TenantWorkflowTabProps {
  tenantId: string;
}

export function TenantWorkflowTab({ tenantId }: TenantWorkflowTabProps) {
  const [activeSubTab, setActiveSubTab] = useState<"dag" | "n8n">("dag");
  const [webhookUrl, setWebhookUrl] = useState("https://n8n.example.com/webhook/retriever-events");
  const configureMutation = useConfigureN8nWebhook(tenantId);
  const { data: n8nSpec } = useN8nSpec();

  const handleSaveWebhook = () => {
    if (!webhookUrl.trim()) return;
    configureMutation.mutate(webhookUrl);
  };

  return (
    <div className="space-y-6">
      {/* Sub-Navigation Bar */}
      <div className="flex items-center gap-2 border-b pb-3">
        <button
          onClick={() => setActiveSubTab("dag")}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
            activeSubTab === "dag"
              ? "bg-primary text-primary-foreground shadow-sm"
              : "text-muted-foreground hover:bg-muted"
          }`}
        >
          <Workflow className="w-3.5 h-3.5" />
          Visual DAG Studio
        </button>

        <button
          onClick={() => setActiveSubTab("n8n")}
          className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
            activeSubTab === "n8n"
              ? "bg-primary text-primary-foreground shadow-sm"
              : "text-muted-foreground hover:bg-muted"
          }`}
        >
          <Webhook className="w-3.5 h-3.5" />
          n8n Webhook
        </button>
      </div>

      {/* SubTab 1: Visual DAG Studio */}
      {activeSubTab === "dag" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold">Visual DAG Workflow Studio & Pipeline Stepper</h3>
              <p className="text-xs text-muted-foreground">
                Drag-and-drop cognitive DAG pipelines with Kahn cycle detection, step-level token cost attribution, and enterprise templates.
              </p>
            </div>
            <Badge variant="outline" className="bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400 border-emerald-300">
              Battery #32 Active
            </Badge>
          </div>

          <VisualDagCanvas tenantId={tenantId} />
        </div>
      )}

      {/* SubTab 3: n8n Webhook */}
      {activeSubTab === "n8n" && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Outbound n8n Webhook Configuration</CardTitle>
              <CardDescription>Configure external n8n HTTP webhook endpoint for negative feedback and escalation event triggers.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="n8n-webhook-url">n8n Target Webhook URL</Label>
                <Input
                  id="n8n-webhook-url"
                  value={webhookUrl}
                  onChange={(e) => setWebhookUrl(e.target.value)}
                  placeholder="https://n8n.your-domain.com/webhook/..."
                />
              </div>

              <Button onClick={handleSaveWebhook} disabled={configureMutation.isPending} aria-label="Save and ping n8n webhook">
                {configureMutation.isPending ? "Testing & Saving..." : "Save & Ping n8n Webhook"}
              </Button>

              {configureMutation.data && (
                <div className="p-4 bg-muted rounded-lg space-y-2 text-sm font-mono">
                  <div className="flex items-center gap-2">
                    <Badge variant={configureMutation.data.ping_result.success ? "outline" : "destructive"}>
                      {configureMutation.data.ping_result.success ? "✓ Ping Success" : "✕ Ping Failed"}
                    </Badge>
                    <span className="text-xs text-muted-foreground">Status: {configureMutation.data.status}</span>
                  </div>
                  <p className="text-xs text-muted-foreground">Linked URL: {configureMutation.data.n8n_webhook_url}</p>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>n8n HTTP Node OpenAPI 3.0 Specification</CardTitle>
                <CardDescription>Copyable OpenAPI schema for 1-click import into n8n workflow HTTP nodes.</CardDescription>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => navigator.clipboard.writeText(JSON.stringify(n8nSpec, null, 2))}
                aria-label="Copy n8n OpenAPI 3.0 Specification JSON"
              >
                Copy Spec JSON
              </Button>
            </CardHeader>
            <CardContent>
              <pre className="p-4 bg-muted rounded-lg font-mono text-xs max-h-96 overflow-auto">
                {n8nSpec ? JSON.stringify(n8nSpec, null, 2) : "Loading n8n OpenAPI Specification..."}
              </pre>
            </CardContent>
          </Card>
        </div>
      )}

    </div>
  );
}
