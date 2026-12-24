import { createFileRoute } from "@tanstack/react-router"
import { Server, Database, HardDrive, Cpu, MemoryStick, Wifi, AlertTriangle, CheckCircle, Loader2, TrendingUp, TrendingDown, Minus, Plus, Settings, Terminal, RefreshCw } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn } from "@/lib/utils"
import { useState, useEffect } from "react"

export const Route = createFileRoute("/(app)/admin/system")({
  component: AdminSystem,
  head: () => ({
    meta: [
      {
        title: "System Health - NexaAI Workspace",
      },
    ],
  }),
})

function AdminSystem() {
  const [services, setServices] = useState<ServiceStatus[]>([
    { name: "API Server", status: "healthy", latency: 45, uptime: 99.99, lastCheck: new Date() },
    { name: "Database (PostgreSQL)", status: "healthy", latency: 12, uptime: 99.99, lastCheck: new Date() },
    { name: "Redis Cache", status: "healthy", latency: 3, uptime: 100, lastCheck: new Date() },
    { name: "Vector Database (pgvector)", status: "healthy", latency: 28, uptime: 99.95, lastCheck: new Date() },
    { name: "File Storage (S3)", status: "healthy", latency: 67, uptime: 99.99, lastCheck: new Date() },
    { name: "Email Service (SMTP)", status: "degraded", latency: 234, uptime: 99.5, lastCheck: new Date() },
    { name: "Authentication Service", status: "healthy", latency: 18, uptime: 100, lastCheck: new Date() },
    { name: "WebSocket Server", status: "healthy", latency: 22, uptime: 99.9, lastCheck: new Date() },
    { name: "Background Workers", status: "healthy", latency: 0, uptime: 99.95, lastCheck: new Date() },
    { name: "Rate Limiter", status: "healthy", latency: 5, uptime: 100, lastCheck: new Date() },
  ])

  const [metrics, setMetrics] = useState<SystemMetrics>({
    cpu: 23,
    memory: 67,
    disk: 45,
    networkIn: 1.2,
    networkOut: 0.8,
    activeConnections: 1234,
    requestsPerMin: 456,
    errorRate: 0.02,
    avgResponseTime: 145,
  })

  const [logs, setLogs] = useState<SystemLog[]>([
    { level: "info", message: "API Server started on port 8000", timestamp: new Date(Date.now() - 2 * 60 * 60 * 1000) },
    { level: "info", message: "Database connection pool initialized", timestamp: new Date(Date.now() - 2 * 60 * 60 * 1000) },
    { level: "info", message: "Redis cache connected", timestamp: new Date(Date.now() - 2 * 60 * 60 * 1000) },
    { level: "warn", message: "Email service latency increased to 234ms", timestamp: new Date(Date.now() - 30 * 60 * 1000) },
    { level: "info", message: "Background worker processing queue: 45 jobs", timestamp: new Date(Date.now() - 15 * 60 * 1000) },
    { level: "info", message: "New user registered: user@example.com", timestamp: new Date(Date.now() - 10 * 60 * 1000) },
    { level: "info", message: "Workspace created: My Workspace", timestamp: new Date(Date.now() - 5 * 60 * 1000) },
    { level: "error", message: "Failed to send email to user@example.com: Connection timeout", timestamp: new Date(Date.now() - 3 * 60 * 1000) },
  ])

  const [autoRefresh, setAutoRefresh] = useState(true)

  useEffect(() => {
    if (!autoRefresh) return
    const interval = setInterval(() => {
      setMetrics((prev) => ({
        ...prev,
        cpu: Math.max(5, Math.min(95, prev.cpu + (Math.random() - 0.5) * 10)),
        memory: Math.max(10, Math.min(90, prev.memory + (Math.random() - 0.5) * 5)),
        networkIn: Math.max(0.1, Math.min(10, prev.networkIn + (Math.random() - 0.5) * 1)),
        networkOut: Math.max(0.1, Math.min(10, prev.networkOut + (Math.random() - 0.5) * 1)),
        activeConnections: Math.max(100, Math.min(5000, prev.activeConnections + Math.floor((Math.random() - 0.5) * 100))),
        requestsPerMin: Math.max(50, Math.min(2000, prev.requestsPerMin + Math.floor((Math.random() - 0.5) * 200))),
      }))
      setServices((prev) =>
        prev.map((s) => ({
          ...s,
          latency: Math.max(1, Math.min(500, s.latency + Math.floor((Math.random() - 0.5) * 20))),
          lastCheck: new Date(),
        }))
      )
    }, 5000)
    return () => clearInterval(interval)
  }, [autoRefresh])

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">System Health</h1>
          <p className="text-muted-foreground mt-1">
            Monitor system performance and service status
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="rounded border-input"
            />
            Auto-refresh (5s)
          </label>
          <Button variant="outline" onClick={() => {}} disabled>
            <RefreshCw className="h-4 w-4 mr-2" />
            Refresh Now
          </Button>
        </div>
      </div>

      <Tabs defaultValue="overview" className="space-y-6">
        <TabsList>
          <TabsTrigger value="overview">
            <Server className="h-4 w-4 mr-2" />
            Overview
          </TabsTrigger>
          <TabsTrigger value="services">
            <Database className="h-4 w-4 mr-2" />
            Services
          </TabsTrigger>
          <TabsTrigger value="metrics">
            <Cpu className="h-4 w-4 mr-2" />
            Metrics
          </TabsTrigger>
          <TabsTrigger value="logs">
            <Terminal className="h-4 w-4 mr-2" />
            Logs
          </TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title="CPU Usage"
              value={`${metrics.cpu}%`}
              icon={Cpu}
              color="text-blue-500"
              bg="bg-blue-500/10"
              progress={metrics.cpu}
            />
            <MetricCard
              title="Memory Usage"
              value={`${metrics.memory}%`}
              icon={MemoryStick}
              color="text-green-500"
              bg="bg-green-500/10"
              progress={metrics.memory}
            />
            <MetricCard
              title="Disk Usage"
              value={`${metrics.disk}%`}
              icon={HardDrive}
              color="text-orange-500"
              bg="bg-orange-500/10"
              progress={metrics.disk}
            />
            <MetricCard
              title="Error Rate"
              value={`${(metrics.errorRate * 100).toFixed(2)}%`}
              icon={AlertTriangle}
              color={metrics.errorRate > 1 ? "text-red-500" : "text-green-500"}
              bg={metrics.errorRate > 1 ? "bg-red-500/10" : "bg-green-500/10"}
              progress={Math.min(metrics.errorRate * 100, 100)}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Network I/O</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <Wifi className="h-5 w-5 text-green-500" />
                    <span>Incoming</span>
                  </div>
                  <span className="font-mono text-lg font-medium">{metrics.networkIn.toFixed(1)} MB/s</span>
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <Wifi className="h-5 w-5 text-blue-500" />
                    <span>Outgoing</span>
                  </div>
                  <span className="font-mono text-lg font-medium">{metrics.networkOut.toFixed(1)} MB/s</span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Request Metrics</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <TrendingUp className="h-5 w-5 text-blue-500" />
                    <span>Active Connections</span>
                  </div>
                  <span className="font-mono text-lg font-medium">{metrics.activeConnections.toLocaleString()}</span>
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <TrendingUp className="h-5 w-5 text-green-500" />
                    <span>Requests/min</span>
                  </div>
                  <span className="font-mono text-lg font-medium">{metrics.requestsPerMin.toLocaleString()}</span>
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <Cpu className="h-5 w-5 text-purple-500" />
                    <span>Avg Response Time</span>
                  </div>
                  <span className="font-mono text-lg font-medium">{metrics.avgResponseTime}ms</span>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="services">
          <Card>
            <CardHeader>
              <CardTitle>Service Status</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {services.map((service) => (
                  <ServiceRow key={service.name} service={service} />
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="metrics">
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>System Resources</CardTitle>
              </CardHeader>
              <CardContent className="space-y-6">
                <ResourceProgress
                  label="CPU"
                  value={metrics.cpu}
                  max={100}
                  icon={Cpu}
                  color="blue"
                />
                <ResourceProgress
                  label="Memory"
                  value={metrics.memory}
                  max={100}
                  icon={MemoryStick}
                  color="green"
                />
                <ResourceProgress
                  label="Disk"
                  value={metrics.disk}
                  max={100}
                  icon={HardDrive}
                  color="orange"
                />
                <ResourceProgress
                  label="Network In"
                  value={metrics.networkIn}
                  max={10}
                  icon={Wifi}
                  color="green"
                  unit="MB/s"
                />
                <ResourceProgress
                  label="Network Out"
                  value={metrics.networkOut}
                  max={10}
                  icon={Wifi}
                  color="blue"
                  unit="MB/s"
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Performance</CardTitle>
              </CardHeader>
              <CardContent className="space-y-6">
                <ResourceProgress
                  label="Active Connections"
                  value={metrics.activeConnections}
                  max={5000}
                  icon={Wifi}
                  color="blue"
                />
                <ResourceProgress
                  label="Requests/min"
                  value={metrics.requestsPerMin}
                  max={2000}
                  icon={TrendingUp}
                  color="green"
                />
                <ResourceProgress
                  label="Error Rate"
                  value={metrics.errorRate * 100}
                  max={5}
                  icon={AlertTriangle}
                  color={metrics.errorRate > 1 ? "red" : "green"}
                  unit="%"
                />
                <ResourceProgress
                  label="Avg Response Time"
                  value={metrics.avgResponseTime}
                  max={1000}
                  icon={Cpu}
                  color="purple"
                  unit="ms"
                />
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="logs">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>System Logs</CardTitle>
              <div className="flex items-center gap-2">
                <Select value="info" onValueChange={() => {}}>
                  <SelectTrigger className="w-[140px]">
                    <SelectValue placeholder="Log Level" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Levels</SelectItem>
                    <SelectItem value="info">Info</SelectItem>
                    <SelectItem value="warn">Warning</SelectItem>
                    <SelectItem value="error">Error</SelectItem>
                  </SelectContent>
                </Select>
                <Button variant="outline" size="sm">
                  <Loader2 className="h-4 w-4 mr-2" />
                  Load More
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              <div className="space-y-2 max-h-96 overflow-y-auto font-mono text-sm">
                {logs.map((log, index) => (
                  <LogEntry key={index} log={log} />
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}

interface ServiceStatus {
  name: string
  status: "healthy" | "degraded" | "unhealthy"
  latency: number
  uptime: number
  lastCheck: Date
}

interface SystemMetrics {
  cpu: number
  memory: number
  disk: number
  networkIn: number
  networkOut: number
  activeConnections: number
  requestsPerMin: number
  errorRate: number
  avgResponseTime: number
}

interface SystemLog {
  level: "info" | "warn" | "error"
  message: string
  timestamp: Date
}

function MetricCard({
  title,
  value,
  icon: Icon,
  color,
  bg,
  progress,
}: {
  title: string
  value: string
  icon: React.ComponentType<{ className?: string }>
  color: string
  bg: string
  progress: number
}) {
  return (
    <Card>
      <CardContent className="p-6">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium text-muted-foreground">{title}</p>
            <p className="text-3xl font-bold tracking-tight">{value}</p>
          </div>
          <div className={cn("w-12 h-12 rounded-xl flex items-center justify-center", bg)}>
            <Icon className={cn("h-6 w-6", color)} />
          </div>
        </div>
        <Progress value={progress} className="mt-4 h-2" />
      </CardContent>
    </Card>
  )
}

function ServiceRow({ service }: { service: ServiceStatus }) {
  const statusColors = {
    healthy: "bg-green-500",
    degraded: "bg-yellow-500",
    unhealthy: "bg-red-500",
  }

  const statusLabels = {
    healthy: "Healthy",
    degraded: "Degraded",
    unhealthy: "Unhealthy",
  }

  return (
    <div className="flex items-center justify-between p-3 rounded-lg border border-border">
      <div className="flex items-center gap-3">
        <div className={cn("w-3 h-3 rounded-full", statusColors[service.status])} />
        <div>
          <p className="font-medium">{service.name}</p>
          <p className="text-sm text-muted-foreground">
            Uptime: {service.uptime}% · Last checked: {service.lastCheck.toLocaleTimeString()}
          </p>
        </div>
      </div>
      <div className="flex items-center gap-4 text-sm text-muted-foreground">
        <span className={cn("px-2 py-0.5 rounded-full text-xs", service.status === "healthy" ? "bg-green-100 text-green-700" : service.status === "degraded" ? "bg-yellow-100 text-yellow-700" : "bg-red-100 text-red-700")}>
          {statusLabels[service.status]}
        </span>
        <span>{service.latency}ms</span>
      </div>
    </div>
  )
}

function ResourceProgress({
  label,
  value,
  max,
  icon: Icon,
  color,
  unit = "",
}: {
  label: string
  value: number
  max: number
  icon: React.ComponentType<{ className?: string }>
  color: string
  unit?: string
}) {
  const progress = Math.min((value / max) * 100, 100)
  const colorClasses = {
    blue: "bg-blue-500",
    green: "bg-green-500",
    orange: "bg-orange-500",
    red: "bg-red-500",
    purple: "bg-purple-500",
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Icon className={cn("h-4 w-4", colorClasses[color as keyof typeof colorClasses])} />
          <span className="font-medium">{label}</span>
        </div>
        <span className="font-mono text-sm">{value.toFixed(unit === "MB/s" ? 1 : 0)}{unit}</span>
      </div>
      <Progress value={progress} className="h-2" />
    </div>
  )
}

function LogEntry({ log }: { log: SystemLog }) {
  const levelColors = {
    info: "text-blue-500",
    warn: "text-yellow-500",
    error: "text-red-500",
  }

  const levelIcons = {
    info: <CheckCircle className="h-3 w-3" />,
    warn: <AlertTriangle className="h-3 w-3" />,
    error: <AlertTriangle className="h-3 w-3" />,
  }

  return (
    <div className="flex items-start gap-2 text-xs p-2 rounded bg-muted/50">
      <span className={cn("flex-shrink-0", levelColors[log.level])}>
        {levelIcons[log.level]}
      </span>
      <span className="text-muted-foreground flex-shrink-0">
        {log.timestamp.toLocaleTimeString()}
      </span>
      <span className="font-medium text-muted-foreground">[${log.level.toUpperCase()}]</span>
      <span>{log.message}</span>
    </div>
  )
}