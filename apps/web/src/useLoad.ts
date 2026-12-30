import { useCallback, useEffect, useState } from "react"
import { ApiError, request, type User } from "./api"

export function useLoad<T>(path: string, user: User, onSignedOut: () => void) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState("")

  const reload = useCallback(async () => {
    try {
      setData(await request<T>(path, user))
      setError("")
    } catch (problem) {
      if (problem instanceof ApiError && problem.status === 401) onSignedOut()
      else setError((problem as Error).message)
    }
  }, [path, user, onSignedOut])

  useEffect(() => {
    void reload()
  }, [reload])

  return { data, error, reload, setData }
}
