import { test, expect } from '@playwright/test'

test.describe('Chat functionality', () => {
  test.beforeEach(async ({ page }) => {
    // Login before each test
    await page.goto('/login')
    await page.fill('[name="email"]', 'test@example.com')
    await page.fill('[name="password"]', 'password123')
    await page.click('button[type="submit"]')
    await expect(page).toHaveURL(/\/workspaces/)
  })

  test('should create new conversation and send message', async ({ page }) => {
    // Navigate to a workspace
    await page.click('[data-testid="workspace-card"]:first-child')
    await expect(page).toHaveURL(/\/workspaces\/.*\/projects/)
    
    // Navigate to a project
    await page.click('[data-testid="project-card"]:first-child')
    await expect(page).toHaveURL(/\/chat/)
    
    // Should see chat interface
    await expect(page.locator('[data-testid="chat-interface"]')).toBeVisible()
    await expect(page.locator('[data-testid="message-composer"]')).toBeVisible()
    
    // Send a message
    await page.fill('[data-testid="message-input"]', 'Hello, this is a test message')
    await page.click('[data-testid="send-button"]')
    
    // Should see user message
    await expect(page.locator('[data-testid="message-bubble"]').first()).toContainText('Hello, this is a test message')
    
    // Should see streaming response
    await expect(page.locator('[data-testid="streaming-indicator"]')).toBeVisible()
    
    // Wait for response to complete
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    
    // Should have assistant response
    const assistantMessage = page.locator('[data-testid="message-bubble"]').nth(1)
    await expect(assistantMessage).not.toBeEmpty()
  })

  test('should switch models', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Open model selector
    await page.click('[data-testid="model-selector"]')
    
    // Select different model
    await page.click('[data-testid="model-option-gpt-3.5-turbo"]')
    
    // Verify model changed
    await expect(page.locator('[data-testid="current-model"]')).toContainText('gpt-3.5-turbo')
    
    // Send message with new model
    await page.fill('[data-testid="message-input"]', 'Test with GPT-3.5')
    await page.click('[data-testid="send-button"]')
    
    await expect(page.locator('[data-testid="message-bubble"]').first()).toContainText('Test with GPT-3.5')
  })

  test('should show citations in response', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Send message that should trigger RAG
    await page.fill('[data-testid="message-input"]', 'What does the document say about machine learning?')
    await page.click('[data-testid="send-button"]')
    
    // Wait for response
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    
    // Check for citations
    await expect(page.locator('[data-testid="source-citations"]')).toBeVisible()
    
    // Click citation to expand
    await page.click('[data-testid="citation-toggle"]:first-child')
    await expect(page.locator('[data-testid="citation-content"]')).toBeVisible()
  })

  test('should maintain conversation history', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Send multiple messages
    for (let i = 1; i <= 3; i++) {
      await page.fill('[data-testid="message-input"]', `Message ${i}`)
      await page.click('[data-testid="send-button"]')
      await expect(page.locator('[data-testid="message-bubble"]').last()).toBeVisible({ timeout: 30000 })
    }
    
    // Should have 6 message bubbles (3 user + 3 assistant)
    await expect(page.locator('[data-testid="message-bubble"]')).toHaveCount(6)
    
    // Check conversation sidebar
    await expect(page.locator('[data-testid="conversation-sidebar"]')).toBeVisible()
    await expect(page.locator('[data-testid="conversation-item"]')).toHaveCount(1)
  })

  test('should create new conversation', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Send a message
    await page.fill('[data-testid="message-input"]', 'First conversation')
    await page.click('[data-testid="send-button"]')
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    
    // Create new conversation
    await page.click('[data-testid="new-conversation-button"]')
    
    // Should clear messages
    await expect(page.locator('[data-testid="message-bubble"]')).toHaveCount(0)
    
    // Send message in new conversation
    await page.fill('[data-testid="message-input"]', 'Second conversation')
    await page.click('[data-testid="send-button"]')
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    
    // Should have 2 conversations in sidebar
    await expect(page.locator('[data-testid="conversation-item"]')).toHaveCount(2)
  })

  test('should switch between conversations', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Create first conversation
    await page.fill('[data-testid="message-input"]', 'Conv 1 message')
    await page.click('[data-testid="send-button"]')
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    
    // Create second conversation
    await page.click('[data-testid="new-conversation-button"]')
    await page.fill('[data-testid="message-input"]', 'Conv 2 message')
    await page.click('[data-testid="send-button"]')
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    
    // Switch back to first conversation
    await page.click('[data-testid="conversation-item"]:first-child')
    
    // Should show first conversation messages
    await expect(page.locator('[data-testid="message-bubble"]')).toHaveCount(2)
    await expect(page.locator('[data-testid="message-bubble"]').first()).toContainText('Conv 1 message')
  })

  test('should handle streaming interruption', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Send message
    await page.fill('[data-testid="message-input"]', 'Long response please')
    await page.click('[data-testid="send-button"]')
    
    // Wait for streaming to start
    await expect(page.locator('[data-testid="streaming-indicator"]')).toBeVisible()
    
    // Navigate away (simulate interruption)
    await page.click('[data-testid="workspace-switcher"]')
    await page.click('[data-testid="workspace-option"]:first-child')
    
    // Navigate back
    await page.click('[data-testid="project-card"]:first-child')
    
    // Should handle gracefully
    await expect(page.locator('[data-testid="chat-interface"]')).toBeVisible()
  })

  test('should show typing indicator', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Send message
    await page.fill('[data-testid="message-input"]', 'Test typing')
    await page.click('[data-testid="send-button"]')
    
    // Should show typing indicator while streaming
    await expect(page.locator('[data-testid="typing-indicator"]')).toBeVisible()
    
    // Should disappear when done
    await expect(page.locator('[data-testid="message-bubble"]').nth(1)).toBeVisible({ timeout: 30000 })
    await expect(page.locator('[data-testid="typing-indicator"]')).not.toBeVisible()
  })

  test('should handle empty message', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    // Try to send empty message
    await page.click('[data-testid="send-button"]')
    
    // Should not send
    await expect(page.locator('[data-testid="message-bubble"]')).toHaveCount(0)
  })

  test('should handle very long message', async ({ page }) => {
    await page.goto('/workspaces/test-workspace/projects/test-project/chat')
    
    const longMessage = 'A'.repeat(5000)
    await page.fill('[data-testid="message-input"]', longMessage)
    await page.click('[data-testid="send-button"]')
    
    // Should handle gracefully (either truncate or show error)
    await expect(page.locator('[data-testid="message-bubble"]').first()).toBeVisible({ timeout: 10000 })
  })
})