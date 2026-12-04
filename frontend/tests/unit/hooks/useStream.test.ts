import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import { useStream } from '@/lib/hooks/useStream'

describe('useStream hook', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.resetAllMocks()
  })

  it('should initialize with idle state', () => {
    const { result } = renderHook(() => useStream())
    
    expect(result.current.status).toBe('idle')
    expect(result.current.data).toBeNull()
    expect(result.current.error).toBeNull()
    expect(result.current.isStreaming).toBe(false)
  })

  it('should connect to SSE endpoint', async () => {
    const mockEventSource = {
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1, // OPEN
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const { result } = renderHook(() => useStream('/api/stream'))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    expect(global.EventSource).toHaveBeenCalledWith('/api/stream')
    expect(result.current.status).toBe('connecting')
    expect(mockEventSource.addEventListener).toHaveBeenCalledWith('message', expect.any(Function))
    expect(mockEventSource.addEventListener).toHaveBeenCalledWith('error', expect.any(Function))
    
    global.EventSource = OriginalEventSource
  })

  it('should handle incoming messages', async () => {
    const mockEventSource = {
      addEventListener: vi.fn((event, handler) => {
        if (event === 'message') {
          // Simulate incoming messages
          setTimeout(() => {
            handler({ data: JSON.stringify({ content: 'Hello' }) })
          }, 10)
          setTimeout(() => {
            handler({ data: JSON.stringify({ content: ' world' }) })
          }, 20)
          setTimeout(() => {
            handler({ data: '[DONE]' })
          }, 30)
        }
      }),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const onData = vi.fn()
    const { result } = renderHook(() => useStream('/api/stream', { onData }))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    expect(onData).toHaveBeenCalledTimes(3)
    expect(onData).toHaveBeenNthCalledWith(1, { content: 'Hello' })
    expect(onData).toHaveBeenNthCalledWith(2, { content: ' world' })
    expect(onData).toHaveBeenNthCalledWith(3, { content: '[DONE]' })
    expect(result.current.status).toBe('completed')
    
    global.EventSource = OriginalEventSource
  })

  it('should handle connection errors', async () => {
    const mockEventSource = {
      addEventListener: vi.fn((event, handler) => {
        if (event === 'error') {
          setTimeout(() => {
            handler(new Event('error'))
          }, 10)
        }
      }),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const onError = vi.fn()
    const { result } = renderHook(() => useStream('/api/stream', { onError }))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    expect(onError).toHaveBeenCalled()
    expect(result.current.status).toBe('error')
    expect(result.current.error).toBeDefined()
    
    global.EventSource = OriginalEventSource
  })

  it('should handle reconnection', async () => {
    let connectionCount = 0
    const mockEventSource = {
      addEventListener: vi.fn((event, handler) => {
        if (event === 'error') {
          setTimeout(() => {
            handler(new Event('error'))
          }, 10)
        }
      }),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => {
      connectionCount++
      return mockEventSource
    }) as any
    
    const { result } = renderHook(() => useStream('/api/stream', { 
      reconnect: true,
      reconnectInterval: 1000,
      maxReconnectAttempts: 3,
    }))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
      // Wait for reconnection attempts
      await vi.runAllTimersAsync()
      await vi.runAllTimersAsync()
    })
    
    expect(connectionCount).toBeGreaterThan(1)
    expect(result.current.reconnectAttempts).toBeGreaterThan(0)
    
    global.EventSource = OriginalEventSource
  })

  it('should disconnect cleanly', async () => {
    const mockEventSource = {
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const { result } = renderHook(() => useStream('/api/stream'))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    act(() => {
      result.current.disconnect()
    })
    
    expect(mockEventSource.close).toHaveBeenCalled()
    expect(result.current.status).toBe('idle')
    expect(result.current.data).toBeNull()
    
    global.EventSource = OriginalEventSource
  })

  it('should parse JSON data correctly', async () => {
    const mockEventSource = {
      addEventListener: vi.fn((event, handler) => {
        if (event === 'message') {
          handler({ data: '{"key": "value", "number": 42}' })
        }
      }),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const onData = vi.fn()
    const { result } = renderHook(() => useStream('/api/stream', { onData }))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    expect(onData).toHaveBeenCalledWith({ key: 'value', number: 42 })
    
    global.EventSource = OriginalEventSource
  })

  it('should handle malformed JSON gracefully', async () => {
    const mockEventSource = {
      addEventListener: vi.fn((event, handler) => {
        if (event === 'message') {
          handler({ data: 'not valid json' })
        }
      }),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const onData = vi.fn()
    const onError = vi.fn()
    const { result } = renderHook(() => useStream('/api/stream', { onData, onError }))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    // Should not call onData for malformed JSON
    // Should call onError or handle gracefully
    expect(onData).not.toHaveBeenCalled()
    
    global.EventSource = OriginalEventSource
  })

  it('should respect abort signal', async () => {
    const mockEventSource = {
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      close: vi.fn(),
      readyState: 1,
    }
    
    const OriginalEventSource = global.EventSource
    global.EventSource = vi.fn(() => mockEventSource) as any
    
    const controller = new AbortController()
    const { result } = renderHook(() => useStream('/api/stream', { 
      signal: controller.signal 
    }))
    
    await act(async () => {
      result.current.connect()
      await vi.runAllTimersAsync()
    })
    
    act(() => {
      controller.abort()
    })
    
    expect(mockEventSource.close).toHaveBeenCalled()
    expect(result.current.status).toBe('idle')
    
    global.EventSource = OriginalEventSource
  })
})