import { Box, Button, Chip, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { api, formatMonths, formatPeriod, type EmployerDetail } from '../api'
import { Loading } from '../components/common'

export default function EmployerPage() {
  const id = Number(useParams().id)
  const [e, setE] = useState<EmployerDetail | null>(null)
  const navigate = useNavigate()

  useEffect(() => { api.employer(id).then(setE) }, [id])
  if (!e) return <Loading />

  const current = new Set(e.people.filter((p) => p.end_date === null).map((p) => p.person_id)).size
  const alumni = new Set(e.people.map((p) => p.person_id)).size

  return (
    <>
      <Stack direction="row" sx={{ alignItems: 'center', mb: 2 }}>
        <Box sx={{ flex: 1 }}>
          <Typography variant="h5" sx={{ fontWeight: 700 }}>{e.name}</Typography>
          <Typography color="text.secondary">
            {[e.industry, e.location, `${current} current · ${alumni} all-time`].filter(Boolean).join(' · ')}
          </Typography>
        </Box>
        <Button variant="outlined" component={RouterLink} to={`/?employer_id=${e.id}&current_only=true`}>
          Search current employees
        </Button>
      </Stack>
      <TableContainer component={Paper} variant="outlined">
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>Person</TableCell>
              <TableCell>Title</TableCell>
              <TableCell>Period</TableCell>
              <TableCell align="right">Tenure</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {e.people.map((p, i) => (
              <TableRow key={i} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/people/${p.person_id}`)}>
                <TableCell sx={{ fontWeight: 600 }}>
                  {p.name} {p.end_date === null && <Chip size="small" color="success" label="Current" sx={{ ml: 1, height: 20 }} />}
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
