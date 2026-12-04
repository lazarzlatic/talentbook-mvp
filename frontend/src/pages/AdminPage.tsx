import { Box, Card, CardContent, Chip, Link, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { formatDate, studyApi, type ImportRun } from '../api'
import { ErrorBox, Loading } from '../components/common'
import IndicationPicker from '../components/IndicationPicker'

type Unmapped = Awaited<ReturnType<typeof studyApi.unmapped>>[number]

/** APP_ADMIN: import runs (FR-14) and manual MKB-10 mapping of public studies. */
export default function AdminPage() {
  const [runs, setRuns] = useState<ImportRun[] | null>(null)
  const [rows, setRows] = useState<Unmapped[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<Record<number, string>>({})

  useEffect(() => {
    studyApi.importRuns().then(setRuns).catch((e) => setError(e.message))
    studyApi.unmapped().then(setRows).catch((e) => setError(e.message))
  }, [])

  if (error) return <ErrorBox error={error} />
  if (!runs || !rows) return <Loading />

  return (
    <Stack spacing={2}>
      <Typography variant="h5" sx={{ fontWeight: 700 }}>Administracija javnih podataka</Typography>
      <Card>
        <CardContent>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Uvozi</Typography>
          <Box sx={{ overflowX: 'auto' }}>
            <Table size="small">
              <TableHead><TableRow><TableCell>Izvor</TableCell><TableCell>Fajlovi</TableCell><TableCell>Završeno</TableCell>
                <TableCell align="right">Novo</TableCell><TableCell align="right">Ažurirano</TableCell><TableCell align="right">Preskočeno</TableCell>
                <TableCell>Napomene</TableCell></TableRow></TableHead>
              <TableBody>
                {runs.map((r) => {
                  const newInst = r.errors.find((e) => 'new_institutions' in e)?.new_institutions as string[] | undefined
                  const anon = r.errors.find((e) => 'anonymous_locations_skipped' in e)?.anonymous_locations_skipped as number | undefined
                  return (
                    <TableRow key={r.id}>
                      <TableCell>{r.source}</TableCell>
                      <TableCell sx={{ maxWidth: 260, wordBreak: 'break-word' }}>{r.source_file}</TableCell>
                      <TableCell>{formatDate(r.finished_at)}</TableCell>
                      <TableCell align="right">{r.created}</TableCell>
                      <TableCell align="right">{r.updated}</TableCell>
                      <TableCell align="right">{r.skipped}</TableCell>
                      <TableCell>
                        {anon != null && <Typography variant="caption" sx={{ display: 'block' }}>Anonimnih lokacija preskočeno: {anon}</Typography>}
                        {newInst && <Typography variant="caption" sx={{ display: 'block' }}>Nove ustanove (proveriti nazive): {newInst.length}</Typography>}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </Box>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <Typography variant="h6" sx={{ fontWeight: 700 }}>Studije bez indikacije ({rows.length === 200 ? "prvih 200" : rows.length})</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            Uvoz mapira bolesti na MKB-10 preko rečnika ključnih reči. Ove studije treba mapirati ručno.
          </Typography>
          <Stack spacing={1.5}>
            {rows.map((r) => (
              <Box key={r.id} sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '1fr 360px' }, gap: 1.5, alignItems: 'center' }}>
                <Box>
                  <Link component={RouterLink} to={`/studies/${r.id}`} underline="hover" sx={{ fontWeight: 600 }}>{r.public_id ?? r.id}</Link>{' '}
                  <Typography component="span" variant="body2">{r.title}</Typography>
                  {r.conditions.length > 0 && <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>{r.conditions.join(', ')}</Typography>}
                </Box>
                {done[r.id] ? <Chip color="success" label={done[r.id]} /> : (
                  <IndicationPicker value={null} label="MKB-10"
                    onChange={(v) => v && studyApi.mapIndication(r.id, v.id).then(() => setDone({ ...done, [r.id]: `${v.code} ${v.name}` }))} />
                )}
              </Box>
            ))}
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  )
}
