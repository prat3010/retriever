"use client";

import { useState } from "react";
import { Sparkles, Trash2, Plus } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { toast } from "sonner";
import { useTenants } from "@/hooks/use-tenants";
import {
  usePrompts,
  useCreatePrompt,
  useDeletePrompt,
} from "@/hooks/use-prompts";

export default function PromptsGovernancePage() {
  const { data: tenantsData } = useTenants("", 100, 0);
  const tenants = tenantsData?.items || [];
  const [selectedTenantId, setSelectedTenantId] = useState<string>("");
  const tenantId = selectedTenantId || tenants[0]?.tenantId || "";

  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [isSystemPrompt, setIsSystemPrompt] = useState(true);

  const { data: prompts = [], isLoading } = usePrompts(tenantId || undefined);
  const createMutation = useCreatePrompt(tenantId);
  const deleteMutation = useDeletePrompt(tenantId);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tenantId || !name.trim() || !content.trim()) return;
    try {
      await createMutation.mutateAsync({
        name: name.trim(),
        content: content.trim(),
        is_system_prompt: isSystemPrompt,
      });
      toast.success(`Prompt template "${name.trim()}" saved.`);
      setName("");
      setContent("");
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to save prompt template.");
    }
  };

  const handleDelete = async (templateName: string) => {
    if (!tenantId || !confirm(`Delete prompt template "${templateName}"?`)) return;
    try {
      await deleteMutation.mutateAsync(templateName);
      toast.success(`Deleted "${templateName}".`);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to delete prompt template.");
    }
  };

  return (
    <div className="space-y-8 p-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-primary/10 text-primary border border-primary/20">
            <Sparkles className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold font-heading tracking-tight">
              Prompt Template Governance
            </h1>
            <p className="text-sm text-muted-foreground">
              Manage versioned system and RAG prompt templates persisted in PostgreSQL (`SqlPromptTemplateRegistry`).
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Label className="text-xs uppercase text-muted-foreground font-semibold">Tenant:</Label>
          <Select value={tenantId} onValueChange={setSelectedTenantId}>
            <SelectTrigger className="w-[240px]">
              <SelectValue placeholder="Select tenant..." />
            </SelectTrigger>
            <SelectContent>
              {tenants.map((t) => (
                <SelectItem key={t.tenantId} value={t.tenantId}>
                  {t.name} ({t.tenantId.slice(0, 8)}...)
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Create Prompt Template</CardTitle>
          <CardDescription>Register a new tenant-scoped prompt template.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <Label htmlFor="tpl-name">Template Name</Label>
                <Input
                  id="tpl-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="default"
                />
              </div>
              <div className="flex items-end gap-2">
                <Button
                  type="button"
                  variant={isSystemPrompt ? "default" : "outline"}
                  onClick={() => setIsSystemPrompt(!isSystemPrompt)}
                >
                  {isSystemPrompt ? "System Prompt" : "User Prompt"}
                </Button>
              </div>
            </div>
            <div>
              <Label htmlFor="tpl-content">Template Content</Label>
              <textarea
                id="tpl-content"
                className="w-full min-h-[120px] rounded-md border bg-background p-3 text-sm"
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="You are a helpful, grounded assistant..."
              />
            </div>
            <Button type="submit" disabled={!tenantId || createMutation.isPending}>
              <Plus className="h-4 w-4 mr-2" />
              Save Template
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Active Tenant Templates</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {isLoading ? (
            <p className="text-sm text-muted-foreground">Loading templates...</p>
          ) : prompts.length === 0 ? (
            <p className="text-sm text-muted-foreground">No templates configured for this tenant.</p>
          ) : (
            prompts.map((p) => (
              <div
                key={p.name}
                className="flex items-start justify-between gap-4 rounded-lg border p-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-semibold">{p.name}</span>
                    {p.isSystemPrompt && <Badge variant="secondary">system</Badge>}
                    {p.isLocked && <Badge variant="outline">locked</Badge>}
                  </div>
                  <p className="text-xs text-muted-foreground whitespace-pre-wrap">{p.content}</p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => handleDelete(p.name)}
                  disabled={deleteMutation.isPending}
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
