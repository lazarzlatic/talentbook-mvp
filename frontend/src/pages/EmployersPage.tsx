import { Paper, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, type EmployerListItem } from '../api'
import { Loading } from '../components/common'

export default function EmployersPage() {
  const [rows, setRows] = useState<EmployerListItem[] | null>(null)
  const [filter, setFilter] = useState('')
  const navigate = useNavigate()

  useEffect(() => { api.employers().then(setRows) }, [])
  if (!rows) return <Loading />

  const shown = rows.filter((r) => r.name.toLowerCase().includes(filter.toLowerCase()))

  return (
    <>
      <Typography variant="h5" sx={{ fontWeight: 700, mb: 2 }}>Employers</Typography>
      <TextField size="small" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} sx={{ mb: 2, width: 300 }} />
      <TableContainer component={Paper} variant="outlined">
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>Name</TableCell>
              <TableCell>Industry</TableCell>
              <TableCell>Location</TableCell>
              <TableCell align="right">Current employees</TableCell>
              <TableCell align="right">All-time</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {shown.map((r) => (
              <TableRow key={r.id} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/employers/${r.id}`)}>
                <TableCell sx={{ fontWeight: 600 }}>{r.name}</TableCell>
                <TableCell>{r.industry}</TableCell>
                <TableCell>{r.location}</TableCell>
                <TableCell align="right">{r.current_count}</TableCell>
                <TableCell align="right">{r.people_count}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  )
}
