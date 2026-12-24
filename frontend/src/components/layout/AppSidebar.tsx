"use client"

import { Link, useRouterState } from "@tanstack/react-router"
import {
  LayoutDashboard,
  FolderKanban,
  Users,
  Settings,
  BarChart3,
  Key,
  FileText,
  MessageSquare,
  ChevronRight,
} from "lucide-react"
import { cn } from "@/lib/utils"
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
  useSidebar,
} from "@/components/ui/sidebar"
import type { WorkspacePublic } from "@/types/workspace"

interface AppSidebarProps {
  currentWorkspace?: WorkspacePublic
  workspaces: WorkspacePublic[]
  currentPath: string
}

export function AppSidebar({ currentWorkspace, workspaces, currentPath }: AppSidebarProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPathname = router.location.pathname

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  const isActive = (path: string) => currentPathname === path || currentPathname.startsWith(path + "/")

  const workspaceId = currentWorkspace?.id

  return (
    <div className="flex flex-col h-full">
      <SidebarGroup>
        <SidebarGroupLabel>Workspace</SidebarGroupLabel>
        <SidebarGroupContent>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton
                tooltip="Dashboard"
                isActive={isActive(`/(app)/workspaces/${workspaceId}`) || isActive(`/(app)/workspaces/${workspaceId}/`)}
                asChild
              >
                <Link
                  to={`/(app)/workspaces/${workspaceId}`}
                  onClick={handleMenuClick}
                >
                  <LayoutDashboard className="h-4 w-4" />
                  <span>Dashboard</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>

            <SidebarMenuItem>
              <SidebarMenuButton
                tooltip="Projects"
                isActive={isActive(`/(app)/workspaces/${workspaceId}/projects`)}
                asChild
              >
                <Link
                  to={`/(app)/workspaces/${workspaceId}/projects`}
                  onClick={handleMenuClick}
                >
                  <FolderKanban className="h-4 w-4" />
                  <span>Projects</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>

            <SidebarMenuItem>
              <SidebarMenuButton
                tooltip="Members"
                isActive={isActive(`/(app)/workspaces/${workspaceId}/settings`)}
                asChild
              >
                <Link
                  to={`/(app)/workspaces/${workspaceId}/settings`}
                  onClick={handleMenuClick}
                >
                  <Users className="h-4 w-4" />
                  <span>Members</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>

            <SidebarMenuItem>
              <SidebarMenuButton
                tooltip="Usage"
                isActive={isActive(`/(app)/workspaces/${workspaceId}/usage`)}
                asChild
              >
                <Link
                  to={`/(app)/workspaces/${workspaceId}/usage`}
                  onClick={handleMenuClick}
                >
                  <BarChart3 className="h-4 w-4" />
                  <span>Usage</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>

            <SidebarMenuItem>
              <SidebarMenuButton
                tooltip="API Keys"
                isActive={isActive(`/(app)/workspaces/${workspaceId}/api-keys`)}
                asChild
              >
                <Link
                  to={`/(app)/workspaces/${workspaceId}/api-keys`}
                  onClick={handleMenuClick}
                >
                  <Key className="h-4 w-4" />
                  <span>API Keys</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>

      {workspaceId && (
        <SidebarGroup>
          <SidebarGroupLabel>Projects</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  tooltip="All Projects"
                  isActive={isActive(`/(app)/workspaces/${workspaceId}/projects`)}
                  asChild
                >
                  <Link
                    to={`/(app)/workspaces/${workspaceId}/projects`}
                    onClick={handleMenuClick}
                  >
                    <FolderKanban className="h-4 w-4" />
                    <span>All Projects</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      )}
    </div>
  )
}