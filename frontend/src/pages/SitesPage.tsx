import { Box, Button, Card, CardActionArea, Chip, InputAdornment, Stack, TextField, Typography } from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import SearchIcon from '@mui/icons-material/Search'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate } from 'react-router-dom'
import { ROLES, ROLE_LABEL, api, type SiteListItem } from '../api'
import { DemoBadge, ErrorBox, Loading, OwnerBadge } from '../components/common'
import { SiteFormDialog } from '../components/SiteDialogs'

export default function SitesPage() {
  const [sites, setSites] = useState<SiteListItem[] | null>(null)
  const [q, setQ] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    const t = setTimeout(() => api.sites(q).then(setSites).catch((e) => setError(e.message)), 250)
    return () => clearTimeout(t)
  }, [q])

  return (
    <>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 2, alignItems: { sm: 'center' } }}>
        <Typography variant="h5" sx={{ fontWeight: 700, flex: 1 }}>Centri</Typography>
        <TextField size="small" placeholder="Centar ili ustanova…" value={q} onChange={(e) => setQ(e.target.value)}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => setCreating(true)}>Novi centar</Button>
      </Stack>
      <ErrorBox error={error} />
      {!sites ? <Loading /> : (
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: 'repeat(2, minmax(0, 1fr))' }, gap: 1.5 }}>
          {sites.length === 0 && <Typography color="text.secondary">Nema centara.</Typography>}
          {[...sites].sort((a, b) => Number(b.current_staff > 0) - Number(a.current_staff > 0)).map((s) => (
            <Card key={s.id}>
              <CardActionArea component={RouterLink} to={`/sites/${s.id}`} sx={{ p: 2, height: '100%' }}>
                <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                  <Typography sx={{ fontWeight: 700 }}>{s.name}</Typography>
                  <DemoBadge source={s.data_source} />
                  <OwnerBadge organizationId={s.organization_id} />
                </Stack>
                <Typography variant="body2" color="text.secondary">{s.employer.name} · {s.city}</Typography>
                <Stack direction="row" sx={{ mt: 1, gap: 0.5, flexWrap: 'wrap' }}>
                  {ROLES.map((r) => (
                    <Chip key={r} size="small" label={ROLE_LABEL[r]} sx={{ height: 22 }}
                      color={s.roles_present.includes(r) ? 'primary' : 'default'} variant={s.roles_present.includes(r) ? 'filled' : 'outlined'} />
                  ))}
                </Stack>
                <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
                  {s.current_staff} u timu · {s.indication_count} indikacija{s.equipment.length ? ` · ${s.equipment.length} stavki opreme` : ''}
                </Typography>
              </CardActionArea>
            </Card>
          ))}
        </Box>
      )}
      <SiteFormDialog open={creating} onClose={() => setCreating(false)} onSaved={(s) => navigate(`/sites/${s.id}`)} />
    </>
  )
}
