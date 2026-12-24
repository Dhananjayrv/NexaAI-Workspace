import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { BarChart3, TrendingUp, TrendingDown, DollarSign, FileText, MessageSquare, Clock, Download, Calendar } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn, formatNumber, formatBytes, formatRelativeTime } from "@/lib/utils"
import { useProject } from "@/lib/hooks/useWorkspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/projects/$projectId/usage")({
  component: Usage,
  head: () => ({
    meta: [
      {
        title: "Usage - NexaAI Workspace",
      },
    ],
  }),
})

function Usage() {
  const { projectId } = useRouteLoaderData("/(app)/workspaces/$workspaceId/projects/$projectId") as {
    projectId: string
  }
  const { project } = useProject(projectId)

  // Mock usage data - in real app, this would come from an API
  const usageData = {
    currentPeriod: {
      start: new Date(Date.now() - 30 * 24 * 60 * 60 * 1000),
      end: new Date(),
      tokens: 125000,
      cost: 12.50,
      requests: 1250,
      files: 45,
      storage: 2.5 * 1024 * 1024 * 1024, // 2.5 GB
    },
    limits: {
      tokens: 1000000,
      cost: 100,
      requests: 10000,
      files: 500,
      storage: 10 * 1024 * 1024 * 1024, // 10 GB
    },
    byModel: [
      { model: "gpt-4o", tokens: 80000, cost: 8.00, requests: 800 },
      { model: "gpt-4o-mini", tokens: 35000, cost: 3.50, requests: 350 },
      { model: "claude-3.5-sonnet", tokens: 10000, cost: 1.00, requests: 100 },
    ],
    byProvider: [
      { provider: "openai", tokens: 115000, cost: 11.50, requests: 1150 },
      { provider: "anthropic", tokens: 10000, cost: 1.00, requests: 100 },
    ],
    dailyUsage: Array.from({ length: 30 }, (_, i) => ({
      date: new Date(Date.now() - (29 - i) * 24 * 60 * 60 * 1000),
      tokens: Math.floor(Math.random() * 5000) + 1000,
      cost: Math.random() * 2 + 0.1,
      requests: Math.floor(Math.random() * 50) + 10,
    })),
  }

  const getProgress = (current: number, limit: number) => {
    return Math.min((current / limit) * 100, 100)
  }

  const ProgressBar = ({ current, limit, label, icon, color }: {
    current: number
    limit: number
    label: string
    icon: React.ComponentType<{ className?: string }>
    color: string
  }) => {
    const progress = getProgress(current, limit)
    return (
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <icon className={cn("h-4 w-4", color)} />
            <span className="text-sm font-medium">{label}</span>
          </div>
          <span className="text-sm text-muted-foreground">
            {formatNumber(current)} / {formatNumber(limit)}
          </span>
        </div>
        <div className="h-2 bg-muted rounded-full overflow-hidden">
          <div
            className={cn("h-full rounded-full transition-all", color.replace("text-", "bg-"))}
            style={{ width: `${progress}%` }}
          />
        </div>
        <div className="text-xs text-muted-foreground">
          {progress.toFixed(1)}% used
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Usage & Limits</h1>
        <p className="text-muted-foreground mt-1">
          Monitor your project's resource consumption and limits
        </p>
      </div>

      <Tabs defaultValue="overview" className="space-y-6">
        <TabsList>
          <TabsTrigger value="overview">
            <BarChart3 className="h-4 w-4 mr-2" />
            Overview
          </TabsTrigger>
          <TabsTrigger value="models">
            <MessageSquare className="h-4 w-4 mr-2" />
            By Model
          </TabsTrigger>
          <TabsTrigger value="providers">
            <FileText className="h-4 w-4 mr-2" />
            By Provider
          </TabsTrigger>
          <TabsTrigger value="history">
            <Clock className="h-4 w-4 mr-2" />
            History
          </TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Total Tokens</p>
                    <p className="text-3xl font-bold tracking-tight">{formatNumber(usageData.currentPeriod.tokens)}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-blue-500/10 flex items-center justify-center">
                    <BarChart3 className="h-6 w-6 text-blue-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Total Cost</p>
                    <p className="text-3xl font-bold tracking-tight">${usageData.currentPeriod.cost.toFixed(2)}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-green-500/10 flex items-center justify-center">
                    <DollarSign className="h-6 w-6 text-green-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Requests</p>
                    <p className="text-3xl font-bold tracking-tight">{formatNumber(usageData.currentPeriod.requests)}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-purple-500/10 flex items-center justify-center">
                    <TrendingUp className="h-6 w-6 text-purple-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Files</p>
                    <p className="text-3xl font-bold tracking-tight">{usageData.currentPeriod.files}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-orange-500/10 flex items-center justify-center">
                    <FileText className="h-6 w-6 text-orange-500" />
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Resource Limits</CardTitle>
              <p className="text-sm text-muted-foreground">
                Current billing period: {formatRelativeTime(usageData.currentPeriod.start)} - {formatRelativeTime(usageData.currentPeriod.end)}
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <ProgressBar
                current={usageData.currentPeriod.tokens}
                limit={usageData.limits.tokens}
                label="Tokens"
                icon={BarChart3}
                color="text-blue-500"
              />
              <ProgressBar
                current={usageData.currentPeriod.cost}
                limit={usageData.limits.cost}
                label="Cost (USD)"
                icon={DollarSign}
                color="text-green-500"
              />
              <ProgressBar
                current={usageData.currentPeriod.requests}
                limit={usageData.limits.requests}
                label="Requests"
                icon={TrendingUp}
                color="text-purple-500"
              />
              <ProgressBar
                current={usageData.currentPeriod.files}
                limit={usageData.limits.files}
                label="Files"
                icon={FileText}
                color="text-orange-500"
              />
              <ProgressBar
                current={usageData.currentPeriod.storage}
                limit={usageData.limits.storage}
                label="Storage"
                icon={Download}
                color="text-cyan-500"
              />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="models">
          <Card>
            <CardHeader>
              <CardTitle>Usage by Model</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                {usageData.byModel.map((model) => (
                  <div key={model.model} className="flex items-center gap-4 p-3 rounded-lg border border-border">
                    <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
                      <MessageSquare className="h-5 w-5 text-primary" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium truncate">{model.model}</p>
                      <div className="flex items-center gap-4 text-sm text-muted-foreground">
                        <span>{formatNumber(model.tokens)} tokens</span>
                        <span>${model.cost.toFixed(2)}</span>
                        <span>{model.requests} requests</span>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="font-medium">${model.cost.toFixed(2)}</p>
                      <p className="text-xs text-muted-foreground">
                        {(model.tokens / usageData.currentPeriod.tokens * 100).toFixed(1)}% of total
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="providers">
          <Card>
            <CardHeader>
              <CardTitle>Usage by Provider</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                {usageData.byProvider.map((provider) => (
                  <div key={provider.provider} className="flex items-center gap-4 p-3 rounded-lg border border-border">
                    <div className="w-10 h-10 rounded-lg bg-green-500/10 flex items-center justify-center flex-shrink-0">
                      <FileText className="h-5 w-5 text-green-500" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium capitalize truncate">{provider.provider}</p>
                      <div className="flex items-center gap-4 text-sm text-muted-foreground">
                        <span>{formatNumber(provider.tokens)} tokens</span>
                        <span>${provider.cost.toFixed(2)}</span>
                        <span>{provider.requests} requests</span>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="font-medium">${provider.cost.toFixed(2)}</p>
                      <p className="text-xs text-muted-foreground">
                        {(provider.tokens / usageData.currentPeriod.tokens * 100).toFixed(1)}% of total
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="history">
          <Card>
            <CardHeader>
              <CardTitle>Daily Usage (Last 30 Days)</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {usageData.dailyUsage.slice().reverse().map((day) => (
                  <div key={day.date.toISOString()} className="flex items-center gap-4 p-3 rounded-lg border border-border">
                    <div className="w-24 text-sm text-muted-foreground shrink-0">
                      {day.date.toLocaleDateString("en-US", { month: "short", day: "numeric" })}
                    </div>
                    <div className="flex-1 grid grid-cols-3 gap-4 text-sm">
                      <div>
                        <span className="text-muted-foreground">Tokens:</span>
                        <span className="font-medium ml-1">{formatNumber(day.tokens)}</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Cost:</span>
                        <span className="font-medium ml-1">${day.cost.toFixed(2)}</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Requests:</span>
                        <span className="font-medium ml-1">{day.requests}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}