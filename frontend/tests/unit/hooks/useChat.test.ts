import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import { useChat } from '@/lib/hooks/useChat'

// Mock the API client
vi.mock('@/lib/api', () => ({
  api: {
    chat: {
      completions: vi.fn(),
    },
  },
}))

import { api } from '@/lib/api'

describe('useChat hook', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.resetAllMocks()
  })

  it('should initialize with empty state', () => {
    const { result } = renderHook(() => useChat())
    
    expect(result.current.messages).toEqual([])
    expect(result.current.isLoading).toBe(false)
    expect(result.current.error).toBeNull()
    expect(result.current.conversationId).toBeNull()
  })

  it('should send message and receive response', async () => {
    const mockResponse = {
      id: 'test-123',
      choices: [{
        message: { role: 'assistant', content: 'Hello!' },
        finish_reason: 'stop',
      }],
      usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
      conversation_id: 'conv-123',
    }
    
    api.chat.completions.mockResolvedValue(mockResponse)
    
    const { result } = renderHook(() => useChat())
    
    await act(async () => {
      await result.current.sendMessage('Hello', 'project-123')
    })
    
    expect(result.current.messages).toHaveLength(2)
    expect(result.current.messages[0]).toEqual({
      role: 'user',
      content: 'Hello',
    })
    expect(result.current.messages[1]).toEqual({
      role: 'assistant',
      content: 'Hello!',
    })
    expect(result.current.conversationId).toBe('conv-123')
    expect(result.current.isLoading).toBe(false)
  })

  it('should handle streaming response', async () => {
    const chunks = [
      { choices: [{ delta: { content: 'Hello' }, finish_reason: null }] },
      { choices: [{ delta: { content: ' world' }, finish_reason: null }] },
      { choices: [{ delta: {}, finish_reason: 'stop' }] },
    ]
    
    let resolveStream: (value: any) => void
    const streamPromise = new Promise((resolve) => {
      resolveStream = resolve
    })
    
    api.chat.completions.mockReturnValue({
      [Symbol.asyncIterator]: async function* () {
        for (const chunk of chunks) {
          yield chunk
        }
      },
    })
    
    const { result } = renderHook(() => useChat())
    
    await act(async () => {
      const promise = result.current.sendMessage('Hi', 'project-123', { stream: true })
      // Wait a bit for streaming to start
      await new Promise(r => setTimeout(r, 10))
      resolveStream!(undefined)
      await promise
    })
    
    expect(result.current.messages).toHaveLength(2)
    expect(result.current.messages[1].content).toBe('Hello world')
  })

  it('should handle API errors', async () => {
    api.chat.completions.mockRejectedValue(new Error('API Error'))
    
    const { result } = renderHook(() => useChat())
    
    await act(async () => {
      try {
        await result.current.sendMessage('Test', 'project-123')
      } catch (e) {
        // Expected to throw
      }
    })
    
    expect(result.current.error).toBe('API Error')
    expect(result.current.isLoading).toBe(false)
  })

  it('should clear messages', () => {
    const { result } = renderHook(() => useChat())
    
    // Add a message manually for testing
    act(() => {
      result.current.messages = [
        { role: 'user', content: 'Test' },
        { role: 'assistant', content: 'Response' },
      ]
      result.current.conversationId = 'conv-123'
    })
    
    act(() => {
      result.current.clearMessages()
    })
    
    expect(result.current.messages).toEqual([])
    expect(result.current.conversationId).toBeNull()
  })

  it('should retry failed message', async () => {
    api.chat.completions
      .mockRejectedValueOnce(new Error('Network error'))
      .mockResolvedValueOnce({
        id: 'test-123',
        choices: [{ message: { role: 'assistant', content: 'Retry success' }, finish_reason: 'stop' }],
        usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
        conversation_id: 'conv-123',
      })
    
    const { result } = renderHook(() => useChat())
    
    // First attempt fails
    await act(async () => {
      try {
        await result.current.sendMessage('Test', 'project-123')
      } catch (e) {}
    })
    
    expect(result.current.error).toBe('Network error')
    
    // Retry
    await act(async () => {
      await result.current.retryLastMessage()
    })
    
    expect(result.current.error).toBeNull()
    expect(result.current.messages[1].content).toBe('Retry success')
  })

  it('should handle model switching', async () => {
    api.chat.completions.mockResolvedValue({
      id: 'test-123',
      choices: [{ message: { role: 'assistant', content: 'Model response' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
      conversation_id: 'conv-123',
    })
    
    const { result } = renderHook(() => useChat({ model: 'gpt-3.5-turbo' }))
    
    await act(async () => {
      await result.current.sendMessage('Test', 'project-123')
    })
    
    expect(api.chat.completions).toHaveBeenCalledWith(
      expect.objectContaining({ model: 'gpt-3.5-turbo' })
    )
    
    // Switch model
    act(() => {
      result.current.setModel('gpt-4')
    })
    
    await act(async () => {
      await result.current.sendMessage('Test 2', 'project-123')
    })
    
    expect(api.chat.completions).toHaveBeenCalledWith(
      expect.objectContaining({ model: 'gpt-4' })
    )
  })

  it('should respect max tokens limit', async () => {
    api.chat.completions.mockResolvedValue({
      id: 'test-123',
      choices: [{ message: { role: 'assistant', content: 'Response' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
      conversation_id: 'conv-123',
    })
    
    const { result } = renderHook(() => useChat({ maxTokens: 100 }))
    
    await act(async () => {
      await result.current.sendMessage('Test', 'project-123')
    })
    
    expect(api.chat.completions).toHaveBeenCalledWith(
      expect.objectContaining({ max_tokens: 100 })
    )
  })

  it('should handle system prompt', async () => {
    api.chat.completions.mockResolvedValue({
      id: 'test-123',
      choices: [{ message: { role: 'assistant', content: 'Pirate response' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
      conversation_id: 'conv-123',
    })
    
    const { result } = renderHook(() => useChat({
      systemPrompt: 'You are a pirate',
    }))
    
    await act(async () => {
      await result.current.sendMessage('Hello', 'project-123')
    })
    
    expect(api.chat.completions).toHaveBeenCalledWith(
      expect.objectContaining({
        messages: expect.arrayContaining([
          expect.objectContaining({ role: 'system', content: 'You are a pirate' }),
        ]),
      })
    )
  })
})