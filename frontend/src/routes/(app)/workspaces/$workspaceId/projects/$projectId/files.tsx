import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { Plus, FileText, Search, MoreVertical, Trash2, Download, Upload, Loader2 } from "lucide-react"
import { useProject } from "@/lib/hooks/useWorkspace"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { formatBytes, formatRelativeTime } from "@/lib/utils"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu"
import { Label } from "@/components/ui/label"
import { useState, useRef } from "react"
import type { ProjectFile } from "@/types/workspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/projects/$projectId/files")({
  component: Files,
  head: () => ({
    meta: [
      {
        title: "Files - NexaAI Workspace",
      },
    ],
  }),
})

function Files() {
  const { projectId } = useRouteLoaderData("/(app)/workspaces/$workspaceId/projects/$projectId") as {
    projectId: string
  }
  const { files, isLoading: filesLoading, uploadFile, deleteFile } = useProject(projectId)

  const [isUploadOpen, setIsUploadOpen] = useState(false)
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    setSelectedFiles(files)
    setIsUploadOpen(true)
  }

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (selectedFiles.length === 0) return

    setUploading(true)
    try {
      for (const file of selectedFiles) {
        await uploadFile(file)
      }
      setSelectedFiles([])
      setIsUploadOpen(false)
      if (fileInputRef.current) {
        fileInputRef.current.value = ""
      }
    } catch (error) {
      console.error("Failed to upload files:", error)
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (fileId: string) => {
    if (confirm("Are you sure you want to delete this file?")) {
      try {
        await deleteFile(fileId)
      } catch (error) {
        console.error("Failed to delete file:", error)
      }
    }
  }

  const getFileIcon = (mimeType: string) => {
    if (mimeType.startsWith("image/")) return "🖼️"
    if (mimeType === "application/pdf") return "📄"
    if (mimeType.startsWith("text/") || mimeType === "application/json") return "📝"
    if (mimeType.startsWith("video/")) return "🎥"
    if (mimeType.startsWith("audio/")) return "🎵"
    return "📎"
  }

  const getStatusBadge = (status: ProjectFile["status"]) => {
    const variants: Record<ProjectFile["status"], string> = {
      pending: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900 dark:text-yellow-300",
      processing: "bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300",
      completed: "bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300",
      failed: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300",
    }
    return variants[status] ?? "bg-gray-100 text-gray-700"
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Files</h1>
          <p className="text-muted-foreground mt-1">
            Manage documents for RAG and knowledge base
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => fileInputRef.current?.click()}>
            <Upload className="h-4 w-4 mr-2" />
            Upload Files
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            onChange={handleFileSelect}
            className="hidden"
            accept=".pdf,.txt,.md,.json,.csv,.doc,.docx,.xls,.xlsx"
          />
        </div>
      </div>

      <div className="relative mb-6">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input placeholder="Search files..." className="pl-9 max-w-md" />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Project Files ({files.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {filesLoading ? (
            <div className="space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="h-16 animate-pulse bg-muted rounded-lg" />
              ))}
            </div>
          ) : files.length === 0 ? (
            <div className="text-center py-12">
              <FileText className="h-16 w-16 mx-auto mb-4 text-muted-foreground/50" />
              <h3 className="text-lg font-medium mb-2">No files uploaded</h3>
              <p className="text-muted-foreground mb-6">Upload documents to enable RAG-powered chat</p>
              <Button variant="outline" onClick={() => fileInputRef.current?.click()}>
                <Upload className="h-4 w-4 mr-2" />
                Upload Files
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              {files.map((file) => (
                <FileRow
                  key={file.id}
                  file={file}
                  onDelete={handleDelete}
                  getFileIcon={getFileIcon}
                  getStatusBadge={getStatusBadge}
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Dialog open={isUploadOpen} onOpenChange={setIsUploadOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Upload Files</DialogTitle>
            <DialogDescription>
              Select files to upload. Supported formats: PDF, TXT, MD, JSON, CSV, DOC, DOCX, XLS, XLSX
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleUpload}>
            <div className="grid gap-4 py-4 max-h-60 overflow-y-auto">
              {selectedFiles.map((file, index) => (
                <div key={`${file.name}-${index}`} className="flex items-center gap-3 p-3 bg-muted/50 rounded-lg">
                  <span className="text-2xl">{getFileIcon(file.type)}</span>
                  <div className="flex-1 min-w-0">
                    <p className="font-medium truncate">{file.name}</p>
                    <p className="text-sm text-muted-foreground">{formatBytes(file.size)}</p>
                  </div>
                </div>
              ))}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setIsUploadOpen(false)} disabled={uploading}>
                Cancel
              </Button>
              <Button type="submit" disabled={uploading || selectedFiles.length === 0}>
                {uploading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin mr-2" />
                    Uploading...
                  </>
                ) : (
                  `Upload ${selectedFiles.length} File${selectedFiles.length > 1 ? "s" : ""}`
                )}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function FileRow({
  file,
  onDelete,
  getFileIcon,
  getStatusBadge,
}: {
  file: ProjectFile
  onDelete: (fileId: string) => void
  getFileIcon: (mimeType: string) => string
  getStatusBadge: (status: ProjectFile["status"]) => string
}) {
  return (
    <div className="flex items-center gap-4 p-3 rounded-lg border border-border hover:bg-accent/50 transition-colors">
      <span className="text-2xl flex-shrink-0">{getFileIcon(file.mime_type)}</span>
      <div className="flex-1 min-w-0">
        <p className="font-medium truncate">{file.original_name}</p>
        <div className="flex items-center gap-3 text-sm text-muted-foreground">
          <span>{formatBytes(file.size)}</span>
          <span>{formatRelativeTime(file.created_at)}</span>
          <span className={cn("px-2 py-0.5 rounded-full text-xs", getStatusBadge(file.status))}>
            {file.status}
          </span>
          {file.chunk_count > 0 && (
            <span>{file.chunk_count} chunks</span>
          )}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="icon" className="h-8 w-8" title="Download">
          <Download className="h-4 w-4" />
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8">
              <MoreVertical className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" side="right">
            <DropdownMenuItem onClick={() => onDelete(file.id)} inset className="text-destructive">
              <Trash2 className="h-4 w-4 mr-2" />
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

import { cn } from "@/lib/utils"