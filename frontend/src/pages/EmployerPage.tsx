import {
  Box, Button, Chip, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography,
} from '@mui/material'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { api, formatMonths, formatPeriod, type EmployerDetail } from '../api'
import { DemoBadge, ErrorBox, Loading, OwnerBadge } from '../components/common'

export default function EmployerPage() {
  const id = Number(useParams().id)
  const [e, setE] = useState<EmployerDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()

  useEffect(() => { api.employer(id).then(setE).catch((x) => setError(x.message)) }, [id])
  if (error) return <ErrorBox error={error} />
  if (!e) return <Loading />

  const current = new Set(e.people.filter((p) => p.end_date === null).map((p) => p.person_id)).size

  return (
    <>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ alignItems: { sm: 'center' }, mb: 2 }}>
        <Box sx={{ flex: 1 }}>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
            <Typography variant="h5" sx={{ fontWeight: 700 }}>{e.name}</Typography>
            <DemoBadge source={e.data_source} />
            <OwnerBadge organizationId={e.organization_id} />
          </Stack>
          <Typography color="text.secondary">
            {[e.city, e.country, e.is_public === true ? 'javna ustanova' : e.is_public === false ? 'privatna ustanova' : null,
              `${current} trenutno zaposlenih`].filter(Boolean).join(' · ')}
          </Typography>
        </Box>
        <Button variant="outlined" component={RouterLink} to={`/people?employer_id=${e.id}&current_only=true`}>Pretraži zaposlene</Button>
      </Stack>

      {e.sites.length > 0 && (
        <Box sx={{ mb: 3 }}>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Centri</Typography>
          <Stack direction="row" sx={{ gap: 1, flexWrap: 'wrap' }}>
            {e.sites.map((s) => <Chip key={s.id} clickable label={s.name} onClick={() => navigate(`/sites/${s.id}`)} />)}
          </Stack>
        </Box>
      )}

      <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Ljudi</Typography>
      <TableContainer component={Paper} variant="outlined">
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>Osoba</TableCell>
              <TableCell>Pozicija</TableCell>
              <TableCell>Period</TableCell>
              <TableCell align="right">Trajanje</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {e.people.length === 0 && <TableRow><TableCell colSpan={4}>Nema unetih ljudi.</TableCell></TableRow>}
            {e.people.map((p, i) => (
              <TableRow key={i} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/people/${p.person_id}`)}>
                <TableCell sx={{ fontWeight: 600 }}>
                  {p.name} {p.end_date === null && <Chip size="small" color="success" label="Trenutno" sx={{ ml: 1, height: 20 }} />}
                </TableCell>
                <TableCell>{p.title}</TableCell>
                <TableCell>{formatPeriod(p.start_date, p.end_date)}</TableCell>
                <TableCell align="right">{formatMonths(p.months)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  )
}
