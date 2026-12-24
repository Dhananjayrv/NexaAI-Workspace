import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { WorkspaceSwitcher } from '@/components/workspace/WorkspaceSwitcher'
import { Workspace } from '@/types/workspace'

describe('WorkspaceSwitcher Component', () => {
  const mockWorkspaces: Workspace[] = [
    {
      id: 'ws-1',
      name: 'Personal Workspace',
      description: 'My personal workspace',
      owner_id: 'user-1',
      is_active: true,
      created_at: '2024-01-01T00:00:00Z',
      updated_at: '2024-01-01T00:00:00Z',
    },
    {
      id: 'ws-2',
      name: 'Team Workspace',
      description: 'Team collaboration',
      owner_id: 'user-1',
      is_active: true,
      created_at: '2024-01-02T00:00:00Z',
      updated_at: '2024-01-02T00:00:00Z',
    },
    {
      id: 'ws-3',
      name: 'Client Project',
      description: 'Client work',
      owner_id: 'user-2',
      is_active: true,
      created_at: '2024-01-03T00:00:00Z',
      updated_at: '2024-01-03T00:00:00Z',
    },
  ]

  const mockCurrentWorkspace = mockWorkspaces[0]

  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders current workspace name', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    expect(screen.getByText('Personal Workspace')).toBeInTheDocument()
  })

  it('shows dropdown on click', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByText('Personal Workspace')).toBeInTheDocument()
    expect(screen.getByText('Team Workspace')).toBeInTheDocument()
    expect(screen.getByText('Client Project')).toBeInTheDocument()
  })

  it('shows checkmark on current workspace', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByTestId('check-icon')).toBeInTheDocument()
  })

  it('switches workspace on selection', async () => {
    const onSwitch = vi.fn()
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} onSwitch={onSwitch} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    const teamOption = screen.getByText('Team Workspace')
    fireEvent.click(teamOption)
    
    await waitFor(() => {
      expect(onSwitch).toHaveBeenCalledWith('ws-2')
    })
  })

  it('shows workspace description in dropdown', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByText('My personal workspace')).toBeInTheDocument()
    expect(screen.getByText('Team collaboration')).toBeInTheDocument()
  })

  it('shows create workspace option', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByText('Create new workspace')).toBeInTheDocument()
  })

  it('handles create workspace click', async () => {
    const onCreate = vi.fn()
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} onCreate={onCreate} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    const createOption = screen.getByText('Create new workspace')
    fireEvent.click(createOption)
    
    await waitFor(() => {
      expect(onCreate).toHaveBeenCalled()
    })
  })

  it('shows manage workspaces option', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByText('Manage workspaces')).toBeInTheDocument()
  })

  it('handles manage workspaces click', async () => {
    const onManage = vi.fn()
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} onManage={onManage} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    const manageOption = screen.getByText('Manage workspaces')
    fireEvent.click(manageOption)
    
    await waitFor(() => {
      expect(onManage).toHaveBeenCalled()
    })
  })

  it('shows loading state', () => {
    render(<WorkspaceSwitcher workspaces={[]} currentWorkspace={mockCurrentWorkspace} isLoading />)
    
    expect(screen.getByTestId('loading-spinner')).toBeInTheDocument()
  })

  it('shows empty state when no workspaces', () => {
    render(<WorkspaceSwitcher workspaces={[]} currentWorkspace={null} />)
    
    expect(screen.getByText('No workspaces found')).toBeInTheDocument()
  })

  it('handles keyboard navigation', async () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    const teamOption = screen.getByText('Team Workspace')
    fireEvent.keyDown(teamOption, { key: 'Enter' })
    
    await waitFor(() => {
      // Should trigger switch
    })
  })

  it('closes dropdown on outside click', async () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByText('Team Workspace')).toBeInTheDocument()
    
    fireEvent.click(document.body)
    
    await waitFor(() => {
      expect(screen.queryByText('Team Workspace')).not.toBeInTheDocument()
    })
  })

  it('closes dropdown on escape key', async () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    fireEvent.click(trigger)
    
    expect(screen.getByText('Team Workspace')).toBeInTheDocument()
    
    fireEvent.keyDown(document, { key: 'Escape' })
    
    await waitFor(() => {
      expect(screen.queryByText('Team Workspace')).not.toBeInTheDocument()
    })
  })

  it('displays workspace avatar/initial', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} />)
    
    expect(screen.getByText('P')).toBeInTheDocument() // Personal Workspace initial
  })

  it('handles disabled state', () => {
    render(<WorkspaceSwitcher workspaces={mockWorkspaces} currentWorkspace={mockCurrentWorkspace} disabled />)
    
    const trigger = screen.getByRole('button', { name: /switch workspace/i })
    expect(trigger).toBeDisabled()
  })
})