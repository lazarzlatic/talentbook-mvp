import {
  Alert, Box, Button, Card, CardActionArea, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, InputAdornment,
  MenuItem, Pagination, Stack, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import SearchIcon from '@mui/icons-material/Search'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate } from 'react-router-dom'
import { api, studyApi, type Area, type Indication, type StudyDetail, type StudyListItem } from '../api'
import { ErrorBox, Loading } from '../components/common'
import IndicationPicker from '../components/IndicationPicker'
import { SourceBadge, StudyMeta } from '../components/StudyBits'

const PAGE = 25

export default function StudiesPage() {
  const [q, setQ] = useState('')
  const [source, setSource] = useState<'all' | 'public' | 'own'>('all')
  const [phase, setPhase] = useState('')
  const [area, setArea] = useState<number | ''>('')
  const [page, setPage] = useState(1)
  const [areas, setAreas] = useState<Area[]>([])
  const [data, setData] = useState<{ total: number; items: StudyListItem[] } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()

  useEffect(() => { api.areas().then(setAreas) }, [])
  useEffect(() => { setPage(1) }, [q, source, phase, area])
  useEffect(() => {
    const t = setTimeout(() => {
      studyApi.list({ q, source: source === 'all' ? undefined : source, phase: phase || undefined, area_id: area || undefined,
        limit: PAGE, offset: (page - 1) * PAGE })
        .then(setData).catch((e) => setError(e.message))
    }, 250)
    return () => clearTimeout(t)
  }, [q, source, phase, area, page])

  return (
    <>
      <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} sx={{ mb: 2, alignItems: { md: 'center' } }}>
        <Typography variant="h5" sx={{ fontWeight: 700, flex: 1 }}>Studije</Typography>
        <TextField size="small" placeholder="Naziv, protokol, NCT, sponzor…" value={q} onChange={(e) => setQ(e.target.value)}
          slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => setCreating(true)}>Nova studija</Button>
      </Stack>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} sx={{ mb: 2 }}>
        <ToggleButtonGroup size="small" exclusive value={source} onChange={(_, v) => v && setSource(v)}>
          <ToggleButton value="all">Sve</ToggleButton>
          <ToggleButton value="own">Naše</ToggleButton>
          <ToggleButton value="public">Javne</ToggleButton>
        </ToggleButtonGroup>
        <TextField select size="small" label="Faza" value={phase} onChange={(e) => setPhase(e.target.value)} sx={{ minWidth: 110 }}>
          <MenuItem value="">Sve</MenuItem>
          {['I', 'II', 'III', 'IV'].map((p) => <MenuItem key={p} value={p}>{p}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Oblast" value={area} onChange={(e) => setArea(e.target.value === '' ? '' : Number(e.target.value))} sx={{ minWidth: 200 }}>
          <MenuItem value="">Sve</MenuItem>
          {areas.map((a) => <MenuItem key={a.id} value={a.id}>{a.name}</MenuItem>)}
        </TextField>
      </Stack>
      <ErrorBox error={error} />
      {!data ? <Loading /> : (
        <>
          <Typography color="text.secondary" sx={{ mb: 1 }}>Pronađeno: <b>{data.total}</b></Typography>
          <Stack spacing={1}>
            {data.items.map((s) => (
              <Card key={s.id}>
                <CardActionArea component={RouterLink} to={`/studies/${s.id}`} sx={{ p: 1.75 }}>
                  <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 0.25, flexWrap: 'wrap' }}>
                    <SourceBadge study={s} />
                    {s.public_id && <Typography variant="caption" color="text.secondary">{s.public_id}</Typography>}
                  </Stack>
                  <Typography sx={{ fontWeight: 600, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                    {s.title}
                  </Typography>
                  <StudyMeta study={s} />
                  <Typography variant="caption" color="text.secondary">{s.site_count} centara</Typography>
                </CardActionArea>
              </Card>
            ))}
          </Stack>
          {data.total > PAGE && (
            <Pagination sx={{ mt: 2, display: 'flex', justifyContent: 'center' }} count={Math.ceil(data.total / PAGE)} page={page}
              onChange={(_, p) => { setPage(p); window.scrollTo({ top: 0 }) }} />
          )}
        </>
      )}
      <StudyFormDialog open={creating} onClose={() => setCreating(false)} onSaved={(s) => navigate(`/studies/${s.id}`)} />
    </>
  )
}

export function StudyFormDialog({ open, study, onClose, onSaved }: {
  open: boolean; study?: StudyDetail; onClose: () => void; onSaved: (s: StudyDetail) => void
}) {
  const [f, setF] = useState({ title: '', protocol_code: '', sponsor_name: '', cro_name: '', phase: '', start_date: '', end_date: '', is_confidential: false })
  const [ind, setInd] = useState<Indication | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setF({
      title: study?.title ?? '', protocol_code: study?.protocol_code ?? '', sponsor_name: study?.sponsor_name ?? '',
      cro_name: study?.cro_name ?? '', phase: study?.phase ?? '', start_date: study?.start_date ?? '', end_date: study?.end_date ?? '',
      is_confidential: study?.is_confidential ?? false,
    })
    setInd(study?.indication ?? null)
  }, [open, study])

  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
  const save = async () => {
    const body = {
      title: f.title.trim(), protocol_code: f.protocol_code || null, public_id: study?.public_id ?? null, sponsor_name: f.sponsor_name || null,
      cro_name: f.cro_name || null, phase: f.phase || null, indication_id: ind?.id ?? null, submitted_on: study?.submitted_on ?? null,
      start_date: f.start_date || null, end_date: f.end_date || null, is_confidential: f.is_confidential,
    }
    try { onSaved(study ? await studyApi.update(study.id, body) : await studyApi.create(body)) } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{study ? 'Izmena studije' : 'Nova studija'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField label="Naziv" required multiline value={f.title} onChange={set('title')} />
          <Stack direction="row" spacing={2}>
            <TextField label="Protokol" fullWidth value={f.protocol_code} onChange={set('protocol_code')} />
            <TextField select label="Faza" value={f.phase} onChange={set('phase')} sx={{ width: 120 }}>
              <MenuItem value="">—</MenuItem>
              {['I', 'II', 'III', 'IV'].map((p) => <MenuItem key={p} value={p}>{p}</MenuItem>)}
            </TextField>
          </Stack>
          <IndicationPicker value={ind} onChange={setInd} />
          <Stack direction="row" spacing={2}>
            <TextField label="Sponzor" fullWidth value={f.sponsor_name} onChange={set('sponsor_name')} />
            <TextField label="CRO" fullWidth value={f.cro_name} onChange={set('cro_name')} />
          </Stack>
          <Stack direction="row" spacing={2}>
            <TextField label="Početak" type="date" fullWidth value={f.start_date} onChange={set('start_date')} slotProps={{ inputLabel: { shrink: true } }} />
            <TextField label="Kraj" type="date" fullWidth value={f.end_date} onChange={set('end_date')} slotProps={{ inputLabel: { shrink: true } }} />
          </Stack>
          <Box>
            <FormControlLabel control={<Checkbox checked={f.is_confidential} onChange={(e) => setF({ ...f, is_confidential: e.target.checked })} />}
              label="Poverljiva studija" />
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
              Drugi korisnici vide samo oblast, fazu i godinu, bez naziva i sponzora.
            </Typography>
          </Box>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!f.title.trim()}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
