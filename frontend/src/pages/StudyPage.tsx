import {
  Alert, Autocomplete, Box, Button, Card, CardContent, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Link, MenuItem, Stack,
  Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import EditIcon from '@mui/icons-material/EditOutlined'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { STATUSES, STATUS_LABEL, api, formatDate, pct, studyApi, type SiteListItem, type StudyDetail } from '../api'
import { useCanEdit } from '../auth'
import { ErrorBox, Loading } from '../components/common'
import { SourceBadge, StatusChip, StudyMeta } from '../components/StudyBits'
import { StudyFormDialog } from './StudiesPage'

export default function StudyPage() {
  const id = Number(useParams().id)
  const [st, setSt] = useState<StudyDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [modal, setModal] = useState<'edit' | 'site' | null>(null)
  const canEdit = useCanEdit()
  const navigate = useNavigate()

  const load = () => studyApi.get(id).then(setSt).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  if (error && !st) return <ErrorBox error={error} />
  if (!st) return <Loading />
  const isPublic = st.data_source.startsWith('PUBLIC')

  return (
    <Stack spacing={2} sx={{ maxWidth: 1000, mx: 'auto' }}>
      <Card>
        <CardContent>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
            <SourceBadge study={st} />
            {st.public_id && <Typography variant="body2" color="text.secondary">{st.public_id}</Typography>}
            {st.protocol_code && <Typography variant="body2" color="text.secondary">· protokol {st.protocol_code}</Typography>}
            <Box sx={{ flex: 1 }} />
            {canEdit(st) && !st.masked && <IconButton onClick={() => setModal('edit')}><EditIcon /></IconButton>}
          </Stack>
          <Typography variant="h6" sx={{ fontWeight: 700, mt: 0.5 }}>{st.title}</Typography>
          <StudyMeta study={st} />
          {st.cro_name && <Typography variant="body2" color="text.secondary">CRO: {st.cro_name}</Typography>}
          {st.public_status && <Typography variant="body2" color="text.secondary">Status na ClinicalTrials.gov: {st.public_status}</Typography>}
          {st.data_source === 'PUBLIC_ALIMS' && (
            <Alert severity="info" sx={{ mt: 1.5 }}>
              Zahtev je podnet ALIMS-u (dnevni red sednice {formatDate(st.submitted_on)}). Dnevni red ne znači da je ispitivanje odobreno.
            </Alert>
          )}
          {st.masked && <Alert severity="info" sx={{ mt: 1.5 }}>Poverljiva studija: vidite samo oblast, fazu i godinu.</Alert>}
          {st.source_ref?.startsWith('http') && (
            <Link href={st.source_ref} target="_blank" rel="noreferrer" variant="body2" sx={{ mt: 1, display: 'inline-block' }}>Izvor</Link>
          )}
          {st.conditions.length > 0 && !st.indication && (
            <Typography variant="body2" sx={{ mt: 1 }}>Bolesti iz izvora: {st.conditions.join(', ')} (indikacija nije mapirana)</Typography>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <Stack direction="row" sx={{ alignItems: 'center', mb: 1 }}>
            <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>Centri na studiji</Typography>
            <Button startIcon={<AddIcon />} onClick={() => setModal('site')}>Dodaj centar</Button>
          </Stack>
          {isPublic && (
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
              Javni zapisi nemaju metrike ni ocene. Kada vaš CRO radi na ovoj studiji, dodajte centar: nastaje vaš zapis sa prekretnicama i brojevima.
            </Typography>
          )}
          <Box sx={{ overflowX: 'auto' }}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Centar</TableCell><TableCell>Status</TableCell><TableCell>Aktiviran</TableCell>
                  <TableCell align="right">Uključeno / plan</TableCell><TableCell align="right">Dana do aktivacije</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {st.sites.map((x) => (
                  <TableRow key={x.id} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/study-sites/${x.id}`)}>
                    <TableCell>
                      <Link component={RouterLink} to={`/sites/${x.site.id}`} onClick={(e) => e.stopPropagation()} underline="hover" sx={{ fontWeight: 600 }}>
                        {x.site.name}
                      </Link>
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>{x.employer.name}</Typography>
                    </TableCell>
                    <TableCell><StatusChip status={x.status} source={x.data_source} /></TableCell>
                    <TableCell>{formatDate(x.activated_on)}</TableCell>
                    <TableCell align="right">
                      {x.randomized != null ? `${x.randomized} / ${x.target_enrollment ?? '?'} (${pct(x.derived.enrollment_ratio)})` : '—'}
                    </TableCell>
                    <TableCell align="right">{x.derived.days_to_activation ?? '—'}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Box>
        </CardContent>
      </Card>

      <StudyFormDialog open={modal === 'edit'} study={st} onClose={() => setModal(null)} onSaved={(s) => { setSt(s); setModal(null) }} />
      <AddSiteDialog open={modal === 'site'} studyId={st.id} onClose={() => setModal(null)} onSaved={(ssId) => navigate(`/study-sites/${ssId}`)} />
    </Stack>
  )
}

function AddSiteDialog({ open, studyId, onClose, onSaved }: { open: boolean; studyId: number; onClose: () => void; onSaved: (id: number) => void }) {
  const [q, setQ] = useState('')
  const [options, setOptions] = useState<SiteListItem[]>([])
  const [site, setSite] = useState<SiteListItem | null>(null)
  const [status, setStatus] = useState('IDENTIFIED')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { if (open) { setSite(null); setStatus('IDENTIFIED'); setError(null) } }, [open])
  useEffect(() => {
    if (!open) return
    const t = setTimeout(() => api.sites(q).then(setOptions), 250)
    return () => clearTimeout(t)
  }, [q, open])

  const save = async () => {
    try { onSaved((await studyApi.addSite(studyId, { site_id: site!.id, status })).id) } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Dodaj centar na studiju</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Autocomplete options={options} value={site} onChange={(_, v) => setSite(v)} inputValue={q} onInputChange={(_, v) => setQ(v)}
            filterOptions={(x) => x} getOptionLabel={(o) => `${o.name} · ${o.employer.name}`} isOptionEqualToValue={(a, b) => a.id === b.id}
            renderInput={(p) => <TextField {...p} label="Centar" required />} />
          <TextField select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <MenuItem key={s} value={s}>{STATUS_LABEL[s]}</MenuItem>)}
          </TextField>
          <Typography variant="caption" color="text.secondary">Prekretnice i brojeve unosite na stranici centra na studiji.</Typography>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!site}>Dodaj</Button>
      </DialogActions>
    </Dialog>
  )
}
