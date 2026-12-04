import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MessageBubble } from '@/components/chat/MessageBubble'
import { Message } from '@/types/chat'

describe('MessageBubble Component', () => {
  const mockMessage: Message = {
    id: 'msg-123',
    conversation_id: 'conv-123',
    role: 'assistant',
    content: 'Hello! This is a test message with **bold** and `code`.',
    model: 'gpt-4',
    tokens_used: 50,
    citations: [
      {
        chunk_id: 'chunk-1',
        document_id: 'doc-1',
        content: 'Source content for citation',
        metadata: { page: 1 },
      },
    ],
    created_at: '2024-01-15T10:30:00Z',
  }

  const mockUserMessage: Message = {
    id: 'msg-124',
    conversation_id: 'conv-123',
    role: 'user',
    content: 'User question here',
    created_at: '2024-01-15T10:29:00Z',
  }

  it('renders assistant message with correct styling', () => {
    render(<MessageBubble message={mockMessage} />)
    
    expect(screen.getByText('Hello! This is a test message with')).toBeInTheDocument()
    expect(screen.getByText('bold')).toHaveStyle('font-weight: bold')
    expect(screen.getByText('code')).toHaveStyle('font-family: monospace')
  })

  it('renders user message with correct styling', () => {
    render(<MessageBubble message={mockUserMessage} />)
    
    expect(screen.getByText('User question here')).toBeInTheDocument()
  })

  it('displays citations when present', () => {
    render(<MessageBubble message={mockMessage} />)
    
    expect(screen.getByText('Sources')).toBeInTheDocument()
    expect(screen.getByText('Source content for citation')).toBeInTheDocument()
  })

  it('toggles citation expansion on click', () => {
    render(<MessageBubble message={mockMessage} />)
    
    const citationToggle = screen.getByRole('button', { name: /toggle citation/i })
    expect(citationToggle).toBeInTheDocument()
    
    fireEvent.click(citationToggle)
    expect(screen.getByText('Page: 1')).toBeInTheDocument()
  })

  it('shows token usage when available', () => {
    render(<MessageBubble message={mockMessage} />)
    
    expect(screen.getByText('50 tokens')).toBeInTheDocument()
  })

  it('shows model name when available', () => {
    render(<MessageBubble message={mockMessage} />)
    
    expect(screen.getByText('gpt-4')).toBeInTheDocument()
  })

  it('handles copy to clipboard', () => {
    render(<MessageBubble message={mockMessage} />)
    
    const copyButton = screen.getByRole('button', { name: /copy/i })
    fireEvent.click(copyButton)
    
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(mockMessage.content)
  })

  it('renders markdown correctly', () => {
    const markdownMessage: Message = {
      ...mockMessage,
      content: '# Header\n\n**Bold** and *italic* text.\n\n```code```\n\n[Link](https://example.com)',
    }
    
    render(<MessageBubble message={markdownMessage} />)
    
    expect(screen.getByText('Header')).toHaveStyle('font-size: 1.5em')
    expect(screen.getByText('Bold')).toHaveStyle('font-weight: bold')
    expect(screen.getByText('italic')).toHaveStyle('font-style: italic')
    expect(screen.getByText('code')).toHaveStyle('font-family: monospace')
    expect(screen.getByRole('link', { name: 'Link' })).toHaveAttribute('href', 'https://example.com')
  })

  it('handles empty message gracefully', () => {
    const emptyMessage: Message = {
      ...mockMessage,
      content: '',
    }
    
    render(<MessageBubble message={emptyMessage} />)
    expect(screen.getByText('')).toBeInTheDocument()
  })

  it('handles long content without overflow', () => {
    const longMessage: Message = {
      ...mockMessage,
      content: 'A'.repeat(10000),
    }
    
    render(<MessageBubble message={longMessage} />)
    expect(screen.getByText('A').closest('div')).toHaveStyle('overflow-wrap: break-word')
  })

  it('shows regeneration button for assistant messages', () => {
    render(<MessageBubble message={mockMessage} />)
    
    const regenButton = screen.getByRole('button', { name: /regenerate/i })
    expect(regenButton).toBeInTheDocument()
  })

  it('does not show regeneration button for user messages', () => {
    render(<MessageBubble message={mockUserMessage} />)
    
    expect(screen.queryByRole('button', { name: /regenerate/i })).not.toBeInTheDocument()
  })

  it('applies correct role-based styling', () => {
    const { rerender } = render(<MessageBubble message={mockMessage} />)
    
    // Assistant message
    expect(screen.getByRole('article')).toHaveAttribute('data-role', 'assistant')
    
    rerender(<MessageBubble message={mockUserMessage} />)
    expect(screen.getByRole('article')).toHaveAttribute('data-role', 'user')
  })

  it('handles streaming state', () => {
    const streamingMessage: Message = {
      ...mockMessage,
      content: 'Partial response...',
      metadata: { streaming: true },
    }
    
    render(<MessageBubble message={streamingMessage} />)
    
    expect(screen.getByTestId('streaming-indicator')).toBeInTheDocument()
  })
})