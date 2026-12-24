import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { Save, Loader2, FolderKanban, Trash2, Key, MessageSquare, FileText, Settings2 } from "lucide-react"
import { useProject } from "@/lib/hooks/useWorkspace"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { Separator } from "@/components/ui/separator"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from "@/components/ui/dialog"
import { useState } from "react"
import { useCustomToast } from "@/hooks/useCustomToast"
import type { ProjectPublic, ProjectSettings } from "@/types/workspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/projects/$projectId/settings")({
  component: Settings,
  head: () => ({
    meta: [
      {
        title: "Settings - NexaAI Workspace",
      },
    ],
  }),
})

function Settings() {
  const { projectId } = useRouteLoaderData("/(app)/workspaces/$workspaceId/projects/$projectId") as {
    projectId: string
  }
  const { project, updateProject, deleteProject, createApiKey, deleteApiKey, apiKeys, apiKeysLoading } = useProject(projectId)
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [isSaving, setIsSaving] = useState(false)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [newApiKeyName, setNewApiKeyName] = useState("")
  const [creatingApiKey, setCreatingApiKey] = useState(false)
  const [newApiKey, setNewApiKey] = useState<string | null>(null)

  const settings = project?.settings ?? {
    default_model: "gpt-4o",
    default_provider: "openai",
    default_temperature: 0.7,
    default_max_tokens: 4096,
    system_prompt: "",
    enable_rag: true,
    rag_top_k: 5,
    rag_similarity_threshold: 0.7,
    enable_streaming: true,
    max_file_size_mb: 10,
    allowed_file_types: ["pdf", "txt", "md", "json", "csv", "doc", "docx"],
  }

  const [formData, setFormData] = useState<ProjectSettings>(settings)

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSaving(true)
    try {
      await updateProject({ settings: formData })
      showSuccessToast("Settings saved successfully")
    } catch (error) {
      showErrorToast("Failed to save settings")
    } finally {
      setIsSaving(false)
    }
  }

  const handleCreateApiKey = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newApiKeyName.trim()) return

    setCreatingApiKey(true)
    try {
      const response = await createApiKey(newApiKeyName.trim())
      setNewApiKey(response.key)
      setNewApiKeyName("")
    } catch (error) {
      showErrorToast("Failed to create API key")
    } finally {
      setCreatingApiKey(false)
    }
  }

  const handleDeleteApiKey = async (keyId: string) => {
    if (confirm("Are you sure you want to delete this API key?")) {
      try {
        await deleteApiKey(keyId)
        showSuccessToast("API key deleted")
      } catch (error) {
        showErrorToast("Failed to delete API key")
      }
    }
  }

  const handleDeleteProject = async () => {
    try {
      await deleteProject()
    } catch (error) {
      showErrorToast("Failed to delete project")
    }
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
    showSuccessToast("Copied to clipboard")
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Project Settings</h1>
        <p className="text-muted-foreground mt-1">
          Configure your project settings and preferences
        </p>
      </div>

      <Tabs defaultValue="general" className="space-y-6">
        <TabsList>
          <TabsTrigger value="general">
            <Settings2 className="h-4 w-4 mr-2" />
            General
          </TabsTrigger>
          <TabsTrigger value="ai">
            <MessageSquare className="h-4 w-4 mr-2" />
            AI Model
          </TabsTrigger>
          <TabsTrigger value="rag">
            <FileText className="h-4 w-4 mr-2" />
            RAG Settings
          </TabsTrigger>
          <TabsTrigger value="api">
            <Key className="h-4 w-4 mr-2" />
            API Keys
          </TabsTrigger>
          <TabsTrigger value="danger">
            <Trash2 className="h-4 w-4 mr-2" />
            Danger Zone
          </TabsTrigger>
        </TabsList>

        <TabsContent value="general">
          <Card>
            <CardHeader>
              <CardTitle>General Settings</CardTitle>
            </CardHeader>
            <form onSubmit={handleSave}>
              <CardContent className="space-y-6">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="name">Project Name</Label>
                    <Input
                      id="name"
                      value={project?.name ?? ""}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value } as any)}
                    />
                  </div>
                </div>

                <div className="grid gap-2">
                  <Label htmlFor="description">Description</Label>
                  <Textarea
                    id="description"
                    value={project?.description ?? ""}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value } as any)}
                    rows={3}
                    placeholder="Describe your project..."
                  />
                </div>

                <div className="flex justify-end">
                  <Button type="submit" disabled={isSaving}>
                    {isSaving ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        Saving...
                      </>
                    ) : (
                      <>
                        <Save className="h-4 w-4 mr-2" />
                        Save Changes
                      </>
                    )}
                  </Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </TabsContent>

        <TabsContent value="ai">
          <Card>
            <CardHeader>
              <CardTitle>AI Model Settings</CardTitle>
              <p className="text-sm text-muted-foreground">
                Default model configuration for new conversations
              </p>
            </CardHeader>
            <form onSubmit={handleSave}>
              <CardContent className="space-y-6">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="default_model">Default Model</Label>
                    <Select value={formData.default_model} onValueChange={(v) => setFormData({ ...formData, default_model: v })}>
                      <SelectTrigger id="default_model">
                        <SelectValue placeholder="Select model" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="gpt-4o">GPT-4o</SelectItem>
                        <SelectItem value="gpt-4o-mini">GPT-4o Mini</SelectItem>
                        <SelectItem value="gpt-4-turbo">GPT-4 Turbo</SelectItem>
                        <SelectItem value="gpt-3.5-turbo">GPT-3.5 Turbo</SelectItem>
                        <SelectItem value="claude-3-5-sonnet-20241022">Claude 3.5 Sonnet</SelectItem>
                        <SelectItem value="claude-3-5-haiku-20241022">Claude 3.5 Haiku</SelectItem>
                        <SelectItem value="gemini-1.5-pro">Gemini 1.5 Pro</SelectItem>
                        <SelectItem value="gemini-1.5-flash">Gemini 1.5 Flash</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="grid gap-2">
                    <Label htmlFor="default_provider">Default Provider</Label>
                    <Select value={formData.default_provider} onValueChange={(v) => setFormData({ ...formData, default_provider: v })}>
                      <SelectTrigger id="default_provider">
                        <SelectValue placeholder="Select provider" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="openai">OpenAI</SelectItem>
                        <SelectItem value="anthropic">Anthropic</SelectItem>
                        <SelectItem value="google">Google</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="temperature">Temperature</Label>
                    <Input
                      id="temperature"
                      type="number"
                      min="0"
                      max="2"
                      step="0.1"
                      value={formData.default_temperature}
                      onChange={(e) => setFormData({ ...formData, default_temperature: parseFloat(e.target.value) })}
                    />
                  </div>

                  <div className="grid gap-2">
                    <Label htmlFor="max_tokens">Max Tokens</Label>
                    <Input
                      id="max_tokens"
                      type="number"
                      min="1"
                      max="128000"
                      value={formData.default_max_tokens}
                      onChange={(e) => setFormData({ ...formData, default_max_tokens: parseInt(e.target.value) })}
                    />
                  </div>
                </div>

                <div className="grid gap-2">
                  <Label htmlFor="system_prompt">System Prompt (optional)</Label>
                  <Textarea
                    id="system_prompt"
                    value={formData.system_prompt ?? ""}
                    onChange={(e) => setFormData({ ...formData, system_prompt: e.target.value })}
                    rows={4}
                    placeholder="Set a custom system prompt for this project..."
                  />
                </div>

                <div className="flex items-center gap-4">
                  <div className="flex items-center gap-2">
                    <Switch
                      id="streaming"
                      checked={formData.enable_streaming}
                      onCheckedChange={(checked) => setFormData({ ...formData, enable_streaming: checked })}
                    />
                    <Label htmlFor="streaming">Enable Streaming</Label>
                  </div>
                </div>

                <div className="flex justify-end">
                  <Button type="submit" disabled={isSaving}>
                    {isSaving ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        Saving...
                      </>
                    ) : (
                      <>
                        <Save className="h-4 w-4 mr-2" />
                        Save Changes
                      </>
                    )}
                  </Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </TabsContent>

        <TabsContent value="rag">
          <Card>
            <CardHeader>
              <CardTitle>RAG (Retrieval-Augmented Generation) Settings</CardTitle>
              <p className="text-sm text-muted-foreground">
                Configure how the AI retrieves and uses your documents
              </p>
            </CardHeader>
            <form onSubmit={handleSave}>
              <CardContent className="space-y-6">
                <div className="flex items-center gap-4">
                  <div className="flex items-center gap-2">
                    <Switch
                      id="rag"
                      checked={formData.enable_rag}
                      onCheckedChange={(checked) => setFormData({ ...formData, enable_rag: checked })}
                    />
                    <Label htmlFor="rag">Enable RAG</Label>
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="rag_top_k">Top K Results</Label>
                    <Input
                      id="rag_top_k"
                      type="number"
                      min="1"
                      max="20"
                      value={formData.rag_top_k}
                      onChange={(e) => setFormData({ ...formData, rag_top_k: parseInt(e.target.value) })}
                    />
                  </div>

                  <div className="grid gap-2">
                    <Label htmlFor="rag_similarity_threshold">Similarity Threshold</Label>
                    <Input
                      id="rag_similarity_threshold"
                      type="number"
                      min="0"
                      max="1"
                      step="0.05"
                      value={formData.rag_similarity_threshold}
                      onChange={(e) => setFormData({ ...formData, rag_similarity_threshold: parseFloat(e.target.value) })}
                    />
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="max_file_size_mb">Max File Size (MB)</Label>
                    <Input
                      id="max_file_size_mb"
                      type="number"
                      min="1"
                      max="100"
                      value={formData.max_file_size_mb}
                      onChange={(e) => setFormData({ ...formData, max_file_size_mb: parseInt(e.target.value) })}
                    />
                  </div>
                </div>

                <div className="grid gap-2">
                  <Label>Allowed File Types</Label>
                  <div className="flex flex-wrap gap-2">
                    {["pdf", "txt", "md", "json", "csv", "doc", "docx", "xls", "xlsx"].map((type) => (
                      <label key={type} className="inline-flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={formData.allowed_file_types?.includes(type) ?? false}
                          onChange={(e) => {
                            const newTypes = formData.allowed_file_types ?? []
                            if (e.target.checked) {
                              setFormData({ ...formData, allowed_file_types: [...newTypes, type] })
                            } else {
                              setFormData({ ...formData, allowed_file_types: newTypes.filter((t) => t !== type) })
                            }
                          }}
                          className="rounded border-input"
                        />
                        <span className="text-sm capitalize">{type}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <div className="flex justify-end">
                  <Button type="submit" disabled={isSaving}>
                    {isSaving ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        Saving...
                      </>
                    ) : (
                      <>
                        <Save className="h-4 w-4 mr-2" />
                        Save Changes
                      </>
                    )}
                  </Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </TabsContent>

        <TabsContent value="api">
          <Card>
            <CardHeader>
              <CardTitle>API Keys</CardTitle>
              <p className="text-sm text-muted-foreground">
                Manage API keys for programmatic access to this project
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <Dialog>
                <DialogTrigger asChild>
                  <Button variant="outline">
                    <Plus className="h-4 w-4 mr-2" />
                    Create API Key
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-lg">
                  <DialogHeader>
                    <DialogTitle>Create API Key</DialogTitle>
                    <DialogDescription>
                      Give your API key a name to help you identify it later
                    </DialogDescription>
                  </DialogHeader>
                  <form onSubmit={handleCreateApiKey}>
                    <div className="grid gap-4 py-4">
                      <div className="grid gap-2">
                        <Label htmlFor="api-key-name">Name</Label>
                        <Input
                          id="api-key-name"
                          placeholder="My API Key"
                          value={newApiKeyName}
                          onChange={(e) => setNewApiKeyName(e.target.value)}
                          required
                          autoFocus
                        />
                      </div>
                    </div>
                    <DialogFooter>
                      <Button type="button" variant="outline" onClick={() => setNewApiKey(null)}>
                        Cancel
                      </Button>
                      <Button type="submit" disabled={creatingApiKey || !newApiKeyName.trim()}>
                        {creatingApiKey ? "Creating..." : "Create Key"}
                      </Button>
                    </DialogFooter>
                  </form>
                </DialogContent>
              </Dialog>

              {newApiKey && (
                <div className="bg-primary/5 border border-primary/20 rounded-lg p-4">
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="font-medium">New API Key Created</h4>
                    <Button variant="ghost" size="icon" onClick={() => copyToClipboard(newApiKey)}>
                      <Copy className="h-4 w-4" />
                    </Button>
                  </div>
                  <div className="font-mono text-sm bg-background p-2 rounded border border-border break-all">
                    {newApiKey}
                  </div>
                  <p className="text-xs text-muted-foreground mt-2">
                    This is the only time you'll see this key. Make sure to copy it now.
                  </p>
                  <Button variant="outline" className="mt-2" onClick={() => setNewApiKey(null)}>
                    I've copied it
                  </Button>
                </div>
              )}

              <div className="space-y-2">
                {apiKeysLoading ? (
                  <div className="space-y-2">
                    {[1, 2, 3].map((i) => (
                      <div key={i} className="h-12 animate-pulse bg-muted rounded-lg" />
                    ))}
                  </div>
                ) : apiKeys.length === 0 ? (
                  <div className="text-center py-8 text-muted-foreground">
                    <Key className="h-12 w-12 mx-auto mb-4 opacity-50" />
                    <p className="text-sm">No API keys yet</p>
                    <p className="text-xs">Create an API key to access this project programmatically</p>
                  </div>
                ) : (
                  apiKeys.map((key) => (
                    <div key={key.id} className="flex items-center justify-between p-3 bg-muted/50 rounded-lg">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center">
                          <Key className="h-4 w-4 text-primary" />
                        </div>
                        <div>
                          <p className="font-medium">{key.name}</p>
                          <p className="text-sm text-muted-foreground">
                            {key.key_prefix}... · Created {formatRelativeTime(key.created_at)}
                            {key.last_used_at && ` · Last used ${formatRelativeTime(key.last_used_at)}`}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className={cn("px-2 py-0.5 rounded-full text-xs", key.is_active ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-700")}>
                          {key.is_active ? "Active" : "Inactive"}
                        </span>
                        <Button variant="ghost" size="icon" onClick={() => handleDeleteApiKey(key.id)} className="text-destructive">
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="danger">
          <Card className="border-destructive/50">
            <CardHeader>
              <CardTitle className="text-destructive">Danger Zone</CardTitle>
              <p className="text-sm text-muted-foreground">
                Irreversible actions. Please be careful.
              </p>
            </CardHeader>
            <CardContent>
              <div className="flex items-center justify-between p-4 bg-destructive/5 border border-destructive/20 rounded-lg">
                <div>
                  <p className="font-medium text-destructive">Delete Project</p>
                  <p className="text-sm text-muted-foreground">
                    Permanently delete this project and all its data including conversations, files, and API keys.
                    This action cannot be undone.
                  </p>
                </div>
                <Button variant="destructive" onClick={() => setIsDeleteOpen(true)}>
                  <Trash2 className="h-4 w-4 mr-2" />
                  Delete Project
                </Button>
              </div>
            </CardContent>
          </Card>

          <Dialog open={isDeleteOpen} onOpenChange={setIsDeleteOpen}>
            <DialogContent className="sm:max-w-lg">
              <DialogHeader>
                <DialogTitle className="text-destructive">Delete Project</DialogTitle>
                <DialogDescription>
                  Are you sure you want to delete "{project?.name}"? This action is irreversible and will permanently delete all conversations, files, and API keys associated with this project.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="outline" onClick={() => setIsDeleteOpen(false)}>
                  Cancel
                </Button>
                <Button variant="destructive" onClick={handleDeleteProject}>
                  <Trash2 className="h-4 w-4 mr-2" />
                  Delete Project
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </TabsContent>
      </Tabs>
    </div>
  )
}

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Copy } from "lucide-react"
import { cn } from "@/lib/utils"
import { formatRelativeTime } from "@/lib/utils"