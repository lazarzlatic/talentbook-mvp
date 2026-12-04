import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, session, type Me, type Organization } from './api'

interface AuthState {
  me: Me | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => void
  // APP_ADMIN only: "Sve" (null) or one CRO
  orgFilter: number | null
  setOrgFilter: (id: number | null) => void
  organizations: Organization[]
  version: number // bumps when the visible data changes (org switch) so pages reload
}

const Ctx = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(!!session.token)
  const [orgFilter, setOrgFilterState] = useState<number | null>(session.orgFilter)
  const [organizations, setOrganizations] = useState<Organization[]>([])
  const [version, setVersion] = useState(0)

  const logout = useCallback(() => {
    session.token = null
    session.orgFilter = null
    setOrgFilterState(null)
    setMe(null)
  }, [])

  useEffect(() => {
    session.onUnauthorized = logout
    if (!session.token) return
    api.me().then(setMe).catch(logout).finally(() => setLoading(false))
  }, [logout])

  useEffect(() => {
    if (me?.role === 'APP_ADMIN') api.organizations().then(setOrganizations)
    else setOrganizations([])
  }, [me])

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.login(email, password)
    session.token = r.access_token
    session.orgFilter = null
    setOrgFilterState(null)
    setMe(r.user)
  }, [])

  const setOrgFilter = useCallback((id: number | null) => {
    session.orgFilter = id
    setOrgFilterState(id)
    setVersion((v) => v + 1)
  }, [])

  const value = useMemo(
    () => ({ me, loading, login, logout, orgFilter, setOrgFilter, organizations, version }),
    [me, loading, login, logout, orgFilter, setOrgFilter, organizations, version],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): AuthState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth outside AuthProvider')
  return v
}

/** Can the current user change this row? Shared rows (organization_id null) only APP_ADMIN. */
export function useCanEdit() {
  const { me } = useAuth()
  return (row: { organization_id: number | null }) => me?.role === 'APP_ADMIN' || row.organization_id !== null
}
