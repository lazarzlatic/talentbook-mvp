import { Badge, Box, Chip, Paper, Stack, TextField, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, type SkillListItem } from '../api'
import { Loading } from '../components/common'

export default function SkillsPage() {
  const [skills, setSkills] = useState<SkillListItem[] | null>(null)
  const [filter, setFilter] = useState('')
  const navigate = useNavigate()

  useEffect(() => { api.skills().then(setSkills) }, [])
  if (!skills) return <Loading />

  const groups = skills
    .filter((s) => s.name.toLowerCase().includes(filter.toLowerCase()))
    .reduce<Record<string, SkillListItem[]>>((acc, s) => {
      ;(acc[s.category ?? 'ostalo'] ??= []).push(s)
      return acc
    }, {})

  return (
    <>
      <Typography variant="h5" sx={{ fontWeight: 700, mb: 2 }}>Veštine, procedure i sistemi</Typography>
      <TextField size="small" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} sx={{ mb: 2, width: 300 }} />
      <Stack spacing={2}>
        {Object.entries(groups).sort(([a], [b]) => a.localeCompare(b)).map(([cat, list]) => (
          <Paper key={cat} variant="outlined" sx={{ p: 2 }}>
            <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1.5, textTransform: 'uppercase' }}>{({ procedure: 'Procedure', system: 'Sistemi' } as Record<string, string>)[cat] ?? cat}</Typography>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
              {list.map((s) => (
                <Badge key={s.id} badgeContent={s.people_count} color="primary" max={999}>
                  <Chip label={s.name} clickable variant="outlined" onClick={() => navigate(`/people?skills=${encodeURIComponent(s.name)}`)} />
                </Badge>
              ))}
            </Box>
          </Paper>
        ))}
      </Stack>
    </>
  )
}
