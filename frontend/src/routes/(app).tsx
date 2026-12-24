import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"
import { useAuth } from "@/lib/auth"

export const Route = createFileRoute("/(app)")({
  component: AppLayout,
  beforeLoad: async () => {
    const { isAuthenticated } = useAuth()
    if (!isAuthenticated) {
      throw redirect({ to: "/login" })
    }
  },
})

function AppLayout() {
  return <Outlet />
}