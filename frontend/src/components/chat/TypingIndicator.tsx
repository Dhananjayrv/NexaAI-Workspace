"use client"

export function TypingIndicator() {
  return (
    <div className="flex w-full gap-3 px-4 py-2 justify-start">
      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center text-primary text-sm font-medium">
        AI
      </div>

      <div className="message-bubble message-bubble-assistant max-w-[85%]">
        <div className="typing-indicator">
          <span />
          <span />
          <span />
        </div>
      </div>
    </div>
  )
}