"use client"

import * as React from "react"
import * as CollapsiblePrimitives from "@radix-ui/react-collapsible"
import { ChevronDown } from "lucide-react"
import { cn } from "@/lib/utils"

const Collapsible = CollapsiblePrimitives.Root

const CollapsibleTrigger = React.forwardRef<
  React.ElementRef<typeof CollapsiblePrimitives.Trigger>,
  React.ComponentPropsWithoutRef<typeof CollapsiblePrimitives.Trigger> & {
    asChild?: boolean
  }
>(({ className, children, asChild = false, ...props }, ref) => (
  <CollapsiblePrimitives.Trigger
    ref={ref}
    asChild={asChild}
    className={cn(
      "flex flex-1 items-center justify-between py-2 text-left text-sm font-medium",
      className
    )}
    {...props}
  >
    {children}
    <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200 data-[state=open]:rotate-180" />
  </CollapsiblePrimitives.Trigger>
))
CollapsibleTrigger.displayName = CollapsiblePrimitives.Trigger.displayName

const CollapsibleContent = React.forwardRef<
  React.ElementRef<typeof CollapsiblePrimitives.Content>,
  React.ComponentPropsWithoutRef<typeof CollapsiblePrimitives.Content>
>(({ className, ...props }, ref) => (
  <CollapsiblePrimitives.Content
    ref={ref}
    className={cn("overflow-hidden data-[state=open]:animate-collapsible-down data-[state=closed]:animate-collapsible-up", className)}
    {...props}
  />
))
CollapsibleContent.displayName = CollapsiblePrimitives.Content.displayName

export { Collapsible, CollapsibleTrigger, CollapsibleContent }