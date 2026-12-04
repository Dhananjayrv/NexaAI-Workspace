"use client"

import { Link } from "@tanstack/react-router"
import { Github, Linkedin, Mail } from "lucide-react"

export function Footer() {
  return (
    <footer className="flex flex-col items-center gap-4 py-6 text-center text-sm text-muted-foreground">
      <div className="flex items-center gap-4">
        <a
          href="mailto:kdhananjay444@gmail.com"
          className="flex items-center gap-1 hover:text-foreground transition-colors"
          target="_blank"
          rel="noopener noreferrer"
        >
          <Mail className="h-4 w-4" />
          <span>kdhananjay444@gmail.com</span>
        </a>
        <a
          href="https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/"
          className="flex items-center gap-1 hover:text-foreground transition-colors"
          target="_blank"
          rel="noopener noreferrer"
        >
          <Linkedin className="h-4 w-4" />
          <span>LinkedIn</span>
        </a>
        <a
          href="https://github.com/Dhananjayrv"
          className="flex items-center gap-1 hover:text-foreground transition-colors"
          target="_blank"
          rel="noopener noreferrer"
        >
          <Github className="h-4 w-4" />
          <span>GitHub</span>
        </a>
      </div>
      <p className="text-xs">
        NexaAI Workspace &copy; {new Date().getFullYear()} - Built with React, Vite, TanStack Router, and shadcn/ui
      </p>
    </footer>
  )
}