"use client"

import { Link } from "@tanstack/react-router"
import { Sparkles } from "lucide-react"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({ variant = "full", className, asLink = true }: LogoProps) {
  const Component = asLink ? Link : "div"

  return (
    <Component
      to="/"
      className={cn("flex items-center gap-2", className)}
    >
      <div className="w-8 h-8 rounded-lg bg-primary flex items-center justify-center">
        <Sparkles className="h-5 w-5 text-primary-foreground" />
      </div>
      {(variant === "full" || (variant === "responsive" && !asLink)) && (
        <span className="font-bold text-xl text-foreground">NexaAI</span>
      )}
    </Component>
  )
}