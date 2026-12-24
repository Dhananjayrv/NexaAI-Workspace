import {
  createFileRoute,
  Link as RouterLink,
  redirect,
  useSearch,
} from "@tanstack/react-router"
import { AuthLayout } from "@/components/Common/AuthLayout"
import { Button } from "@/components/ui/button"
import { Loader2, CheckCircle, AlertCircle } from "lucide-react"
import { useAuth } from "@/lib/auth"
import { UsersService } from "@/client"
import { useCustomToast } from "@/hooks/useCustomToast"
import { handleError } from "@/lib/utils"
import { useEffect, useState } from "react"

export const Route = createFileRoute("/verify-email")({
  component: VerifyEmail,
  beforeLoad: async () => {
    const { isAuthenticated } = useAuth()
    if (isAuthenticated) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Verify Email - NexaAI Workspace",
      },
    ],
  }),
})

function VerifyEmail() {
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const search = useSearch({ strict: false })
  const token = search.token as string | undefined

  const [status, setStatus] = useState<"verifying" | "success" | "error">("verifying")
  const [message, setMessage] = useState("")

  useEffect(() => {
    const verify = async () => {
      if (!token) {
        setStatus("error")
        setMessage("Invalid or missing verification token")
        return
      }

      try {
        await UsersService.verifyEmail({ query: { token } })
        setStatus("success")
        setMessage("Email verified successfully! You can now log in.")
      } catch (error) {
        setStatus("error")
        setMessage("Verification failed. The link may have expired.")
        handleError.bind(showErrorToast)(error as Error)
      }
    }

    verify()
  }, [token, showErrorToast])

  return (
    <AuthLayout>
      <div className="flex flex-col items-center gap-6 text-center">
        {status === "verifying" && (
          <>
            <Loader2 className="h-12 w-12 animate-spin text-primary" />
            <h1 className="text-2xl font-bold">Verifying your email...</h1>
            <p className="text-muted-foreground">Please wait while we verify your email address</p>
          </>
        )}

        {status === "success" && (
          <>
            <CheckCircle className="h-12 w-12 text-green-500" />
            <h1 className="text-2xl font-bold">Email Verified!</h1>
            <p className="text-muted-foreground">{message}</p>
            <Button onClick={() => RouterLink.to("/login")} className="mt-4">
              Go to Login
            </Button>
          </>
        )}

        {status === "error" && (
          <>
            <AlertCircle className="h-12 w-12 text-destructive" />
            <h1 className="text-2xl font-bold">Verification Failed</h1>
            <p className="text-muted-foreground">{message}</p>
            <Button variant="outline" onClick={() => RouterLink.to("/login")} className="mt-4">
              Back to Login
            </Button>
          </>
        )}
      </div>
    </AuthLayout>
  )
}