import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { Plus, Key, Trash2, Copy, Check, Loader2, Calendar, Shield } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Separator } from "@/components/ui/separator"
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
import { cn, formatRelativeTime } from "@/lib/utils"
import { useWorkspaces } from "@/lib/hooks/useWorkspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/api-keys")({
  component: WorkspaceApiKeys,
  head: () => ({
    meta: [
      {
        title: "API Keys - NexaAI Workspace",
      },
    ],
  }),
})

function WorkspaceApiKeys() {
  const { workspaceId } = useRouteLoaderData("/(app)/workspaces/$workspaceId") as { workspaceId: string }
  const { workspace } = useWorkspaces()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [newKeyName, setNewKeyName] = useState("")
  const [creating, setCreating] = useState(false)
  const [newKey, setNewKey] = useState<string | null>(null)

  // Mock API keys data - in real app, this would come from an API
  const apiKeys = [
    {
      id: "1",
      name: "Production API Key",
      prefix: "nxa_live_",
      createdAt: new Date(Date.now() - 30 * 24 * 60 * 60 * 1000),
      lastUsedAt: new Date(Date.now() - 2 * 60 * 60 * 1000),
      expiresAt: new Date(Date.now() + 365 * 24 * 60 * 60 * 1000),
      isActive: true,
    },
    {
      id: "2",
      name: "Development Key",
      prefix: "nxa_dev_",
      createdAt: new Date(Date.now() - 7 * 24 * 60 * 60 * 1000),
      lastUsedAt: new Date(Date.now() - 24 * 60 * 60 * 1000),
      expiresAt: null,
      isActive: true,
    },
    {
      id: "3",
      name: "Legacy Key",
      prefix: "nxa_old_",
      createdAt: new Date(Date.now() - 90 * 24 * 60 * 60 * 1000),
      lastUsedAt: new Date(Date.now() - 30 * 24 * 60 * 60 * 1000),
      expiresAt: new Date(Date.now() - 1 * 24 * 60 * 60 * 1000),
      isActive: false,
    },
  ]

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newKeyName.trim()) return

    setCreating(true)
    try {
      // In real app, call API to create key
      await new Promise((resolve) => setTimeout(resolve, 1000))
      const generatedKey = `nxa_${Math.random().toString(36).slice(2, 15)}${Math.random().toString(36).slice(2, 15)}`
      setNewKey(generatedKey)
      setNewKeyName("")
      showSuccessToast("API key created successfully")
    } catch (error) {
      showErrorToast("Failed to create API key")
    } finally {
      setCreating(false)
    }
  }

  const handleDeleteKey = async (keyId: string) => {
    if (confirm("Are you sure you want to delete this API key?")) {
      try {
        // In real app, call API to delete key
        await new Promise((resolve) => setTimeout(resolve, 500))
        showSuccessToast("API key deleted")
      } catch (error) {
        showErrorToast("Failed to delete API key")
      }
    }
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
    showSuccessToast("Copied to clipboard")
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">API Keys</h1>
          <p className="text-muted-foreground mt-1">
            Manage API keys for workspace-level programmatic access
          </p>
        </div>
        <Dialog>
          <DialogTrigger asChild>
            <Button>
              <Plus className="h-4 w-4 mr-2" />
              Create API Key
            </Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Create API Key</DialogTitle>
              <DialogDescription>
                Give your API key a name to help you identify it later. The key will only be shown once.
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleCreateKey}>
              <div className="grid gap-4 py-4">
                <div className="grid gap-2">
                  <Label htmlFor="key-name">Name</Label>
                  <Input
                    id="key-name"
                    placeholder="Production API Key"
                    value={newKeyName}
                    onChange={(e) => setNewKeyName(e.target.value)}
                    required
                    autoFocus
                  />
                </div>
                <div className="grid gap-2">
                  <Label>Expiration</Label>
                  <Select value="never" onValueChange={() => {}}>
                    <SelectTrigger>
                      <SelectValue placeholder="Select expiration" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="never">Never expires</SelectItem>
                      <SelectItem value="30d">30 days</SelectItem>
                      <SelectItem value="90d">90 days</SelectItem>
                      <SelectItem value="1y">1 year</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setNewKey(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={creating || !newKeyName.trim()}>
                  {creating ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin mr-2" />
                      Creating...
                    </>
                  ) : (
                    "Create Key"
                  )}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      {newKey && (
        <Card className="border-primary/50 bg-primary/5">
          <CardContent className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="font-medium text-primary">New API Key Created</h3>
                <p className="text-sm text-muted-foreground">Copy this key now. You won't be able to see it again.</p>
              </div>
              <Button variant="ghost" size="icon" onClick={() => copyToClipboard(newKey)}>
                <Copy className="h-4 w-4" />
              </Button>
            </div>
            <div className="font-mono text-sm bg-background p-4 rounded border border-border break-all text-primary">
              {newKey}
            </div>
            <p className="text-xs text-muted-foreground mt-3">
              This is the only time you'll see this key. Make sure to copy it now.
            </p>
            <Button variant="outline" className="mt-4" onClick={() => setNewKey(null)}>
              <Check className="h-4 w-4 mr-2" />
              I've copied it
            </Button>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>API Keys ({apiKeys.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {apiKeys.length === 0 ? (
            <div className="text-center py-12">
              <Key className="h-16 w-16 mx-auto mb-4 text-muted-foreground/50" />
              <h3 className="text-lg font-medium mb-2">No API keys yet</h3>
              <p className="text-muted-foreground mb-6">Create an API key to access the workspace programmatically</p>
              <Button>
                <Plus className="h-4 w-4 mr-2" />
                Create API Key
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              {apiKeys.map((key) => (
                <div key={key.id} className="flex items-center justify-between p-4 rounded-lg border border-border">
                  <div className="flex items-center gap-4">
                    <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
                      <Key className="h-5 w-5 text-primary" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-medium">{key.name}</p>
                        <span className={cn(
                          "px-2 py-0.5 rounded-full text-xs",
                          key.isActive ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-700"
                        )}>
                          {key.isActive ? "Active" : "Inactive"}
                        </span>
                        {key.expiresAt && key.expiresAt < new Date() && (
                          <span className="px-2 py-0.5 rounded-full text-xs bg-red-100 text-red-700">
                            Expired
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-4 text-sm text-muted-foreground mt-1">
                        <span className="font-mono">{key.prefix}••••••••</span>
                        <span>Created {formatRelativeTime(key.createdAt)}</span>
                        {key.lastUsedAt && (
                          <span>Last used {formatRelativeTime(key.lastUsedAt)}</span>
                        )}
                        {key.expiresAt && (
                          <span className={cn(key.expiresAt < new Date() ? "text-red-500" : "")}>
                            Expires {formatRelativeTime(key.expiresAt)}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button variant="ghost" size="icon" onClick={() => copyToClipboard(`${key.prefix}••••••••`)} title="Copy prefix">
                      <Copy className="h-4 w-4" />
                    </Button>
                    <Button variant="ghost" size="icon" className="text-destructive" onClick={() => handleDeleteKey(key.id)}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Security Best Practices</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
            <Shield className="h-5 w-5 text-primary flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Store keys securely</p>
              <p className="text-sm text-muted-foreground">
                Treat API keys like passwords. Never commit them to version control or share them publicly.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
            <Shield className="h-5 w-5 text-primary flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Use environment variables</p>
              <p className="text-sm text-muted-foreground">
                Store keys in environment variables or secret managers, not in code or config files.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
            <Shield className="h-5 w-5 text-primary flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Rotate keys regularly</p>
              <p className="text-sm text-muted-foreground">
                Create new keys periodically and revoke old ones to minimize exposure risk.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3 p-3 bg-muted/50 rounded-lg">
            <Shield className="h-5 w-5 text-primary flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Set expiration dates</p>
              <p className="text-sm text-muted-foreground">
                Use expiration dates for temporary keys to automatically revoke access.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"