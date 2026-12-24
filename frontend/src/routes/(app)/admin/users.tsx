import { createFileRoute } from "@tanstack/react-router"
import { Search, MoreVertical, Trash2, Edit2, Shield, UserCheck, UserX, Plus, Loader2 } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { UsersService } from "@/client"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu"
import { Label } from "@/components/ui/label"
import { useState } from "react"
import { useCustomToast } from "@/hooks/useCustomToast"
import { cn, formatRelativeTime, getInitials } from "@/lib/utils"
import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { z } from "zod"

export const Route = createFileRoute("/(app)/admin/users")({
  component: AdminUsers,
  head: () => ({
    meta: [
      {
        title: "User Management - NexaAI Workspace",
      },
    ],
  }),
})

function AdminUsers() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [searchQuery, setSearchQuery] = useState("")
  const [editingUser, setEditingUser] = useState<any>(null)

  const { data: users, isLoading, refetch } = useQuery({
    queryKey: ["adminUsers"],
    queryFn: async () => {
      const response = await UsersService.readUsers({ query: { skip: 0, limit: 200 } })
      return response.data.data
    },
  })

  const createUserMutation = useMutation({
    mutationFn: (data: any) => UsersService.createUser({ body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminUsers"] })
      showSuccessToast("User created successfully")
    },
    onError: () => showErrorToast("Failed to create user"),
  })

  const updateUserMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: any }) => UsersService.updateUser({ id, body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminUsers"] })
      showSuccessToast("User updated successfully")
      setEditingUser(null)
    },
    onError: () => showErrorToast("Failed to update user"),
  })

  const deleteUserMutation = useMutation({
    mutationFn: (id: string) => UsersService.deleteUser({ id }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminUsers"] })
      showSuccessToast("User deleted successfully")
    },
    onError: () => showErrorToast("Failed to delete user"),
  })

  const filteredUsers = users?.filter((user: any) =>
    user.email.toLowerCase().includes(searchQuery.toLowerCase()) ||
    user.full_name?.toLowerCase().includes(searchQuery.toLowerCase())
  ) ?? []

  const userSchema = z.object({
    email: z.email({ message: "Invalid email address" }),
    full_name: z.string().min(1, { message: "Full name is required" }),
    password: z.string().min(8, { message: "Password must be at least 8 characters" }).optional(),
    is_active: z.boolean().default(true),
    is_superuser: z.boolean().default(false),
  })

  const handleCreateUser = (data: any) => {
    createUserMutation.mutate(data)
  }

  const handleUpdateUser = (data: any) => {
    if (editingUser) {
      updateUserMutation.mutate({ id: editingUser.id, data })
    }
  }

  const handleDeleteUser = (id: string) => {
    if (confirm("Are you sure you want to delete this user?")) {
      deleteUserMutation.mutate(id)
    }
  }

  const handleEditClick = (user: any) => {
    setEditingUser(user)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">User Management</h1>
          <p className="text-muted-foreground mt-1">
            Manage user accounts and permissions
          </p>
        </div>
        <Dialog>
          <DialogTrigger asChild>
            <Button>
              <Plus className="h-4 w-4 mr-2" />
              Add User
            </Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Create New User</DialogTitle>
            </DialogHeader>
            <UserForm onSubmit={handleCreateUser} />
          </DialogContent>
        </Dialog>
      </div>

      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search users..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="pl-9 max-w-md"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Users ({filteredUsers.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="h-16 animate-pulse bg-muted rounded-lg" />
              ))}
            </div>
          ) : filteredUsers.length === 0 ? (
            <div className="text-center py-12">
              <Search className="h-12 w-12 mx-auto mb-4 text-muted-foreground/50" />
              <h3 className="text-lg font-medium mb-2">No users found</h3>
              <p className="text-muted-foreground">Try adjusting your search</p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredUsers.map((user: any) => (
                <UserRow
                  key={user.id}
                  user={user}
                  onEdit={handleEditClick}
                  onDelete={handleDeleteUser}
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {editingUser && (
        <Dialog open onOpenChange={() => setEditingUser(null)}>
          <DialogContent className="sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Edit User</DialogTitle>
            </DialogHeader>
            <UserForm
              initialData={editingUser}
              onSubmit={handleUpdateUser}
              isEditing
            />
          </DialogContent>
        </Dialog>
      )}
    </div>
  )
}

function UserRow({ user, onEdit, onDelete }: { user: any; onEdit: (user: any) => void; onDelete: (id: string) => void }) {
  return (
    <div className="flex items-center gap-4 p-3 rounded-lg border border-border hover:bg-accent/50">
      <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary font-medium flex-shrink-0">
        {getInitials(user.full_name ?? user.email)}
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <p className="font-medium truncate">{user.full_name ?? user.email}</p>
          {user.is_superuser && (
            <Badge variant="secondary" className="gap-1">
              <Shield className="h-3 w-3" />
              Admin
            </Badge>
          )}
        </div>
        <p className="text-sm text-muted-foreground truncate">{user.email}</p>
      </div>

      <div className="flex items-center gap-3">
        <Badge variant={user.is_active ? "default" : "secondary"}>
          {user.is_active ? "Active" : "Inactive"}
        </Badge>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8">
              <MoreVertical className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" side="right">
            <DropdownMenuItem onClick={() => onEdit(user)} inset>
              <Edit2 className="h-4 w-4 mr-2" />
              Edit
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => onDelete(user.id)} inset className="text-destructive">
              <Trash2 className="h-4 w-4 mr-2" />
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

function UserForm({ initialData, onSubmit, isEditing = false }: { initialData?: any; onSubmit: (data: any) => void; isEditing?: boolean }) {
  const form = useForm({
    resolver: zodResolver(userSchema),
    defaultValues: {
      email: initialData?.email ?? "",
      full_name: initialData?.full_name ?? "",
      password: "",
      is_active: initialData?.is_active ?? true,
      is_superuser: initialData?.is_superuser ?? false,
    },
  })

  const handleSubmit = (data: any) => {
    if (isEditing && !data.password) {
      delete data.password
    }
    onSubmit(data)
  }

  return (
    <form onSubmit={form.handleSubmit(handleSubmit)}>
      <div className="grid gap-4 py-4">
        <div className="grid gap-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            placeholder="user@example.com"
            {...form.register("email")}
            disabled={isEditing}
          />
          {form.formState.errors.email && (
            <p className="text-sm text-destructive">{form.formState.errors.email.message}</p>
          )}
        </div>

        <div className="grid gap-2">
          <Label htmlFor="full_name">Full Name</Label>
          <Input
            id="full_name"
            placeholder="John Doe"
            {...form.register("full_name")}
          />
          {form.formState.errors.full_name && (
            <p className="text-sm text-destructive">{form.formState.errors.full_name.message}</p>
          )}
        </div>

        <div className="grid gap-2">
          <Label htmlFor="password">Password {isEditing ? "(leave blank to keep current)" : ""}</Label>
          <Input
            id="password"
            type="password"
            placeholder={isEditing ? "••••••••" : "Password"}
            {...form.register("password")}
          />
          {form.formState.errors.password && (
            <p className="text-sm text-destructive">{form.formState.errors.password.message}</p>
          )}
        </div>

        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <Input
              id="is_active"
              type="checkbox"
              {...form.register("is_active")}
            />
            <Label htmlFor="is_active">Active</Label>
          </div>
          <div className="flex items-center gap-2">
            <Input
              id="is_superuser"
              type="checkbox"
              {...form.register("is_superuser")}
            />
            <Label htmlFor="is_superuser">Superuser</Label>
          </div>
        </div>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={() => {}}>
          Cancel
        </Button>
        <Button type="submit" disabled={form.formState.isSubmitting}>
          {form.formState.isSubmitting ? "Saving..." : isEditing ? "Update" : "Create"}
        </Button>
      </DialogFooter>
    </form>
  )
}

import { DialogFooter } from "@/components/ui/dialog"