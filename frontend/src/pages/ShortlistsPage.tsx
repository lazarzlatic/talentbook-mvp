import { Box, Card, CardActionArea, Paper, Stack, Typography } from '@mui/material'
import PlaylistIcon from '@mui/icons-material/PlaylistAddCheck'
import { useEffect, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { api, formatDate, type Shortlist } from '../api'
import { DemoBadge, ErrorBox, Loading } from '../components/common'

export default function ShortlistsPage() {
  const [lists, setLists] = useState<Shortlist[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { api.shortlists().then(setLists).catch((e) => setError(e.message)) }, [])

  return (
    <Stack spacing={2} sx={{ maxWidth: 900, mx: 'auto' }}>
      <Box>
        <Typography variant="h5" sx={{ fontWeight: 700 }}>Uži izbori</Typography>
        <Typography color="text.secondary">Sačuvani centri za studiju, sa profilom pretrage i izvozom u CSV za sponzora.</Typography>
      </Box>
      <ErrorBox error={error} />
      {!lists ? <Loading /> : lists.length === 0 ? (
        <Paper variant="outlined" sx={{ p: 4, textAlign: 'center', color: 'text.secondary' }}>
          <PlaylistIcon sx={{ fontSize: 48 }} />
          <Typography>Još nema užih izbora. Na stranici „Nađi tim” kliknite „Uži izbor” na kartici centra.</Typography>
        </Paper>
      ) : lists.map((l) => (
        <Card key={l.id}>
          <CardActionArea component={RouterLink} to={`/shortlists/${l.id}`} sx={{ p: 2 }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
              <Typography variant="h6" sx={{ wordBreak: 'break-word' }}>{l.name}</Typography>
              <DemoBadge source={l.data_source} />
            </Stack>
            <Typography variant="body2" color="text.secondary">
              {l.indication ? `${l.indication.code} ${l.indication.name}` : 'Indikacija obrisana'}
              {l.search_profile.phase ? ` · faza ${l.search_profile.phase}` : ''} · {l.item_count} {l.item_count === 1 ? 'centar' : 'centara'} · {formatDate(l.created_at.slice(0, 10))}
            </Typography>
            {l.note && <Typography variant="body2" sx={{ mt: 0.5 }}>{l.note}</Typography>}
          </CardActionArea>
        </Card>
      ))}
    </Stack>
  )
}
