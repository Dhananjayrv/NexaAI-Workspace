import { describe, it, expect, vi, beforeEach, act } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { StreamingMessage } from '@/components/chat/StreamingMessage'

describe('StreamingMessage Component', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('renders empty state initially', () => {
    render(<StreamingMessage content="" isStreaming={false} />)
    
    expect(screen.getByText('')).toBeInTheDocument()
  })

  it('shows streaming indicator when isStreaming', () => {
    render(<StreamingMessage content="Hello" isStreaming={true} />)
    
    expect(screen.getByTestId('streaming-indicator')).toBeInTheDocument()
    expect(screen.getByText('Streaming...')).toBeInTheDocument()
  })

  it('animates text character by character', async () => {
    const { rerender } = render(<StreamingMessage content="H" isStreaming={true} />)
    
    expect(screen.getByText('H')).toBeInTheDocument()
    
    act(() => {
      rerender(<StreamingMessage content="He" isStreaming={true} />)
    })
    
    expect(screen.getByText('He')).toBeInTheDocument()
    
    act(() => {
      rerender(<StreamingMessage content="Hel" isStreaming={true} />)
    })
    
    expect(screen.getByText('Hel')).toBeInTheDocument()
  })

  it('shows cursor during streaming', () => {
    render(<StreamingMessage content="Hello" isStreaming={true} />)
    
    expect(screen.getByTestId('streaming-cursor')).toBeInTheDocument()
    expect(screen.getByText('|')).toBeInTheDocument()
  })

  it('hides cursor when not streaming', () => {
    render(<StreamingMessage content="Hello" isStreaming={false} />)
    
    expect(screen.queryByTestId('streaming-cursor')).not.toBeInTheDocument()
  })

  it('handles markdown during streaming', async () => {
    const { rerender } = render(<StreamingMessage content="**Bold**" isStreaming={true} />)
    
    expect(screen.getByText('**Bold**')).toBeInTheDocument()
    
    act(() => {
      rerender(<StreamingMessage content="**Bold** and *italic*" isStreaming={true} />)
    })
    
    expect(screen.getByText('**Bold** and *italic*')).toBeInTheDocument()
  })

  it('handles code blocks during streaming', async () => {
    const { rerender } = render(<StreamingMessage content="```" isStreaming={true} />)
    
    act(() => {
      rerender(<StreamingMessage content="```python\nprint('hello')\n```" isStreaming={true} />)
    })
    
    expect(screen.getByText("print('hello')")).toBeInTheDocument()
    expect(screen.getByTestId('code-block')).toBeInTheDocument()
  })

  it('handles streaming completion', async () => {
    const { rerender } = render(<StreamingMessage content="Hello" isStreaming={true} />)
    
    act(() => {
      rerender(<StreamingMessage content="Hello world" isStreaming={false} />)
    })
    
    expect(screen.getByText('Hello world')).toBeInTheDocument()
    expect(screen.queryByTestId('streaming-indicator')).not.toBeInTheDocument()
    expect(screen.queryByTestId('streaming-cursor')).not.toBeInTheDocument()
  })

  it('handles streaming error', () => {
    render(<StreamingMessage content="Error occurred" isStreaming={false} error="Connection lost" />)
    
    expect(screen.getByText('Error: Connection lost')).toBeInTheDocument()
    expect(screen.getByTestId('error-icon')).toBeInTheDocument()
  })

  it('handles retry on error', () => {
    const onRetry = vi.fn()
    render(<StreamingMessage content="Error" isStreaming={false} error="Failed" onRetry={onRetry} />)
    
    const retryButton = screen.getByRole('button', { name: /retry/i })
    fireEvent.click(retryButton)
    
    expect(onRetry).toHaveBeenCalled()
  })

  it('handles long streaming content without performance issues', () => {
    const longContent = 'A'.repeat(10000)
    render(<StreamingMessage content={longContent} isStreaming={true} />)
    
    expect(screen.getByText(longContent)).toBeInTheDocument()
  })

  it('handles special characters during streaming', () => {
    const { rerender } = render(<StreamingMessage content="<script>" isStreaming={true} />)
    
    act(() => {
      rerender(<StreamingMessage content="<script>alert('xss')</script>" isStreaming={true} />)
    })
    
    // Should be escaped
    expect(screen.getByText("&lt;script&gt;alert('xss')&lt;/script&gt;")).toBeInTheDocument()
  })

  it('handles newlines during streaming', () => {
    const { rerender } = render(<StreamingMessage content="Line 1" isStreaming={true} />)
    
    act(() => {
      rerender(<StreamingMessage content="Line 1\nLine 2\nLine 3" isStreaming={true} />)
    })
    
    expect(screen.getByText('Line 1')).toBeInTheDocument()
    expect(screen.getByText('Line 2')).toBeInTheDocument()
    expect(screen.getByText('Line 3')).toBeInTheDocument()
  })

  it('shows typing speed indicator', () => {
    render(<StreamingMessage content="Hello" isStreaming={true} tokensPerSecond={15} />)
    
    expect(screen.getByText('15 tok/s')).toBeInTheDocument()
  })

  it('handles interruption and resume', async () => {
    const { rerender } = render(<StreamingMessage content="Hello" isStreaming={true} />)
    
    // Simulate interruption
    act(() => {
      rerender(<StreamingMessage content="Hello" isStreaming={false} />)
    })
    
    // Resume
    act(() => {
      rerender(<StreamingMessage content="Hello world" isStreaming={true} />)
    })
    
    expect(screen.getByText('Hello world')).toBeInTheDocument()
  })

  it('applies correct CSS classes for styling', () => {
    render(<StreamingMessage content="Test" isStreaming={true} />)
    
    const container = screen.getByTestId('streaming-message-container')
    expect(container).toHaveClass('streaming-message')
    expect(container).toHaveClass('is-streaming')
  })
})