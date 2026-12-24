import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"
import { useAuth } from "@/lib/auth"

export const Route = createFileRoute("/(app)/admin")({
  component: AdminLayout,
  beforeLoad: async () => {
    const { user } = useAuth()
    if (!user?.is_superuser) {
      throw redirect({ to: "/" })
    }
  },
})

function AdminLayout() {
  return <Outlet />
}