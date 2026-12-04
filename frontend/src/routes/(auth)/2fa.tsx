import { zodResolver } from "@hookform/resolvers/zod"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"
import { AuthLayout } from "@/components/Common/AuthLayout"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { useAuth } from "@/lib/auth"
import { UsersService } from "@/client"
import { useCustomToast } from "@/hooks/useCustomToast"
import { handleError } from "@/lib/utils"
import { Shield, Loader2 } from "lucide-react"

const formSchema = z.object({
  code: z
    .string()
    .length(6, { message: "Code must be 6 digits" })
    .regex(/^\d+$/, { message: "Code must be numeric" }),
})

type FormData = z.infer<typeof formSchema>

export const Route = createFileRoute("/2fa")({
  component: TwoFactorAuth,
  beforeLoad: async () => {
    const { isAuthenticated } = useAuth()
    if (isAuthenticated) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Two-Factor Authentication - NexaAI Workspace",
      },
    ],
  }),
})

function TwoFactorAuth() {
  const { showErrorToast } = useCustomToast()
  const [isLoading, setIsLoading] = useState(false)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      code: "",
    },
  })

  const onSubmit = async (data: FormData) => {
    setIsLoading(true)
    try {
      await UsersService.verify2FA({ body: { code: data.code } })
      // Redirect will be handled by the auth system
    } catch (error) {
      handleError.bind(showErrorToast)(error as Error)
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <AuthLayout>
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit(onSubmit)}
          className="flex flex-col gap-6"
        >
          <div className="flex flex-col items-center gap-2 text-center">
            <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center">
              <Shield className="h-6 w-6 text-primary" />
            </div>
            <h1 className="text-2xl font-bold">Two-Factor Authentication</h1>
            <p className="text-muted-foreground">
              Enter the 6-digit code from your authenticator app
            </p>
          </div>

          <div className="grid gap-4">
            <FormField
              control={form.control}
              name="code"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Authentication Code</FormLabel>
                  <FormControl>
                    <Input
                      data-testid="2fa-code-input"
                      placeholder="123456"
                      type="text"
                      inputMode="numeric"
                      maxLength={6}
                      autoComplete="one-time-code"
                      {...field}
                    />
                  </FormControl>
                  <FormMessage className="text-xs" />
                </FormItem>
              )}
            />

            <LoadingButton
              type="submit"
              loading={isLoading}
              className="w-full"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin mr-2" />
                  Verifying...
                </>
              ) : (
                "Verify"
              )}
            </LoadingButton>
          </div>

          <div className="text-center text-sm">
            <RouterLink to="/login" className="underline underline-offset-4">
              Back to login
            </RouterLink>
          </div>
        </form>
      </Form>
    </AuthLayout>
  )
}

import { useState } from "react"