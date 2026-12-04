import { Box, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, type EmployerListItem } from '../api'
import { DemoBadge, Loading, OwnerBadge } from '../components/common'

const KIND: Record<string, string> = { HEALTHCARE_INSTITUTION: 'Zdravstvena ustanova', COMPANY: 'Firma', OTHER: 'Ostalo' }

export default function EmployersPage() {
  const [rows, setRows] = useState<EmployerListItem[] | null>(null)
  const [filter, setFilter] = useState('')
  const navigate = useNavigate()

  useEffect(() => { api.employers().then(setRows) }, [])
  if (!rows) return <Loading />

  const shown = rows.filter((r) => r.name.toLowerCase().includes(filter.toLowerCase()))

  return (
    <>
      <Typography variant="h5" sx={{ fontWeight: 700, mb: 2 }}>Ustanove i poslodavci</Typography>
      <TextField size="small" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} sx={{ mb: 2, width: 300, maxWidth: '100%' }} />
      <TableContainer component={Paper} variant="outlined">
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>Naziv</TableCell>
              <TableCell>Vrsta</TableCell>
              <TableCell>Grad</TableCell>
              <TableCell align="right">Centara</TableCell>
              <TableCell align="right">Trenutno zaposlenih</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {shown.map((r) => (
              <TableRow key={r.id} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/employers/${r.id}`)}>
                <TableCell>
                  <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                    <Box sx={{ fontWeight: 600 }}>{r.name}</Box>
                    <DemoBadge source={r.data_source} />
                    <OwnerBadge organizationId={r.organization_id} />
                  </Stack>
                </TableCell>
                <TableCell>{KIND[r.kind] ?? r.kind}</TableCell>
                <TableCell>{r.city ?? r.location}</TableCell>
                <TableCell align="right">{r.site_count}</TableCell>
                <TableCell align="right">{r.current_count}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  )
}
