import { StrictMode } from "react"
import ReactDOM from "react-dom/client"
import { QueryProvider } from "@/lib/query-client"
import { AuthProvider } from "@/lib/auth"
import { ThemeProvider } from "@/components/theme-provider"
import { Toaster } from "@/components/ui/sonner"
import { RouterProvider } from "@tanstack/react-router"
import { routeTree } from "./routeTree.gen"
import { createRouter } from "@tanstack/react-router"
import "./index.css"

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

const router = createRouter({ routeTree })

ReactDOM.createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider defaultTheme="dark" storageKey="vite-ui-theme">
      <QueryProvider>
        <AuthProvider>
          <RouterProvider router={router} />
          <Toaster richColors closeButton position="top-right" />
        </AuthProvider>
      </QueryProvider>
    </ThemeProvider>
  </StrictMode>
)