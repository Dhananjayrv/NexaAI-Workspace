"use client"

import { Link } from "@tanstack/react-router"
import { Button } from "@/components/ui/button"
import { Home, Search } from "lucide-react"

export function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 text-center p-6">
      <div className="text-9xl font-bold text-muted-foreground/20">404</div>
      <div>
        <h1 className="text-3xl font-bold">Page not found</h1>
        <p className="text-muted-foreground mt-2 max-w-md">
          Sorry, we couldn't find the page you're looking for. It might have been moved or doesn't exist.
        </p>
      </div>
      <div className="flex gap-4">
        <Button asChild>
          <Link to="/">
            <Home className="h-4 w-4 mr-2" />
            Go Home
          </Link>
        </Button>
        <Button variant="outline" asChild>
          <Link to="/search">
            <Search className="h-4 w-4 mr-2" />
            Search
          </Link>
        </Button>
      </div>
    </div>
  )
}