"use client"

import { toast, type ToastOptions } from "sonner"

export function useCustomToast() {
  const showSuccessToast = (message: string, options?: ToastOptions) => {
    toast.success(message, options)
  }

  const showErrorToast = (message: string, options?: ToastOptions) => {
    toast.error(message, options)
  }

  const showInfoToast = (message: string, options?: ToastOptions) => {
    toast.info(message, options)
  }

  const showWarningToast = (message: string, options?: ToastOptions) => {
    toast.warning(message, options)
  }

  const showPromiseToast = <T>(
    promise: Promise<T>,
    messages: {
      loading: string
      success: string | ((data: T) => string)
      error: string | ((error: Error) => string)
    },
    options?: ToastOptions
  ) => {
    return toast.promise(promise, messages, options)
  }

  const dismissToast = (toastId?: string | number) => {
    toast.dismiss(toastId)
  }

  return {
    showSuccessToast,
    showErrorToast,
    showInfoToast,
    showWarningToast,
    showPromiseToast,
    dismissToast,
  }
}