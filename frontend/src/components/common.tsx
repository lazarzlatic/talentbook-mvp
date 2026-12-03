import { Alert, Avatar, Box, Chip, CircularProgress, Tooltip } from '@mui/material'
import { LEVELS } from '../api'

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
        size="small"
        clickable={!!onClick}
        onClick={onClick}
        color={highlighted ? 'primary' : 'default'}
        variant={highlighted ? 'filled' : 'outlined'}
        label={<>{name}<LevelDots level={level} /></>}
      />
    </Tooltip>
  )
}

export function Loading() {
  return <Box sx={{ display: 'flex', justifyContent: 'center', p: 6 }}><CircularProgress /></Box>
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert> : null
}
