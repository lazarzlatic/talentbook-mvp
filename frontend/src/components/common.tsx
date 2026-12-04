import { Alert, Avatar, Box, Chip, CircularProgress, Tooltip } from '@mui/material'
import { AVAILABILITY_LABEL, LEVELS, ROLE_LABEL, formatDate } from '../api'

const COLORS = ['#1f5fbf', '#0d8a6a', '#8e44ad', '#c0392b', '#d35400', '#2c3e50', '#16a085', '#7f8c8d']

export function PersonAvatar({ first, last, size = 48 }: { first: string; last: string; size?: number }) {
  const idx = (first.charCodeAt(0) + last.charCodeAt(0)) % COLORS.length
  return (
    <Avatar sx={{ width: size, height: size, bgcolor: COLORS[idx], fontSize: size * 0.4, fontWeight: 700 }}>
      {first[0]}{last[0]}
    </Avatar>
  )
}

export function LevelDots({ level }: { level: number }) {
  return (
    <Box component="span" sx={{ display: 'inline-flex', gap: '2px', ml: 0.75, verticalAlign: 'middle' }}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Box key={i} sx={{ width: 6, height: 6, borderRadius: '50%', bgcolor: i <= level ? 'currentColor' : 'action.disabled', opacity: i <= level ? 0.9 : 0.5 }} />
      ))}
    </Box>
  )
}

export function SkillChip({ name, level, highlighted, onClick }: { name: string; level: number; highlighted?: boolean; onClick?: () => void }) {
  return (
    <Tooltip title={`${LEVELS[level]} (${level}/5)`}>
      <Chip
        size="small" clickable={!!onClick} onClick={onClick}
        color={highlighted ? 'primary' : 'default'} variant={highlighted ? 'filled' : 'outlined'}
        label={<>{name}<LevelDots level={level} /></>}
      />
    </Tooltip>
  )
}

/** FR-12: every fictional row is labelled; fictional numbers are never shown as real facts. */
export function DemoBadge({ source }: { source: string }) {
  if (source !== 'DEMO') return null
  return (
    <Tooltip title="Izmišljeni podaci za demonstraciju (data_source = DEMO)">
      <Chip size="small" label="DEMO" sx={{ height: 20, fontSize: 11, fontWeight: 700, bgcolor: '#fff4e5', color: '#b26a00' }} />
    </Tooltip>
  )
}

export function OwnerBadge({ organizationId }: { organizationId: number | null }) {
  if (organizationId !== null) return null
  return (
    <Tooltip title="Zajednički podatak: vide ga svi CRO-ovi, menja ga samo administrator aplikacije">
      <Chip size="small" variant="outlined" label="Zajedničko" sx={{ height: 20, fontSize: 11 }} />
    </Tooltip>
  )
}

export function RoleChip({ role, muted }: { role: string; muted?: boolean }) {
  return <Chip size="small" label={ROLE_LABEL[role] ?? role} color={muted ? 'default' : 'primary'} variant={muted ? 'outlined' : 'filled'} sx={{ height: 22, fontWeight: 600 }} />
}

export function GcpChip({ valid, expiring }: { valid: boolean; expiring?: boolean }) {
  if (!valid) return <Chip size="small" color="error" label="GCP ne važi" sx={{ height: 22 }} />
  if (expiring) return <Chip size="small" color="warning" label="GCP ističe" sx={{ height: 22 }} />
  return <Chip size="small" color="success" variant="outlined" label="GCP važi" sx={{ height: 22 }} />
}

export function QualStatusChip({ status, expires }: { status: string; expires: string | null }) {
  const map: Record<string, { label: string; color: 'success' | 'warning' | 'error' | 'default' }> = {
    VALID: { label: `važi do ${formatDate(expires)}`, color: 'success' },
    EXPIRING: { label: `ističe ${formatDate(expires)}`, color: 'warning' },
    EXPIRED: { label: `isteklo ${formatDate(expires)}`, color: 'error' },
    NO_EXPIRY: { label: 'bez datuma isteka', color: 'default' },
  }
  const m = map[status]
  return <Chip size="small" variant="outlined" color={m.color} label={m.label} sx={{ height: 22 }} />
}

export function AvailabilityChip({ status, unconfirmed }: { status: string | null; unconfirmed: boolean }) {
  const color = status === 'AVAILABLE' ? 'success' : status === 'LIMITED' ? 'warning' : status === 'NOT_AVAILABLE' ? 'error' : 'default'
  return (
    <Box component="span" sx={{ display: 'inline-flex', gap: 0.5 }}>
      <Chip size="small" color={color} label={status ? AVAILABILITY_LABEL[status] : 'Dostupnost nije uneta'} sx={{ height: 22 }} />
      {unconfirmed && status && (
        <Tooltip title="Dostupnost nije potvrđena u poslednjih 90 dana">
          <Chip size="small" variant="outlined" color="warning" label="nepotvrđeno" sx={{ height: 22 }} />
        </Tooltip>
      )}
    </Box>
  )
}

export function Loading() {
  return <Box sx={{ display: 'flex', justifyContent: 'center', p: 6 }}><CircularProgress /></Box>
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert> : null
}
