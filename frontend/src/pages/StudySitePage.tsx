import {
  Alert, Autocomplete, Box, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Link, MenuItem,
  Rating as Stars, Stack, Table, TableBody, TableCell, TableRow, TextField, Typography,
} from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import EditIcon from '@mui/icons-material/EditOutlined'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useParams } from 'react-router-dom'
import {
  DIMENSION_LABEL, ROLES, ROLE_LABEL, STATUSES, STATUS_LABEL, api, formatDate, pct, personName, studyApi,
  type PersonSearchItem, type Rating, type StudySiteDetail,
} from '../api'
import { useCanEdit } from '../auth'
import { DemoBadge, ErrorBox, Loading, RoleChip } from '../components/common'
import { RatingSummary, SourceBadge, StatusChip } from '../components/StudyBits'

const MILESTONES: [string, string][] = [
  ['feasibility_sent_on', 'Feasibility poslat'], ['feasibility_returned_on', 'Feasibility vraćen'], ['selected_on', 'Izabran'],
  ['activated_on', 'Aktiviran'], ['first_patient_on', 'Prvi pacijent'], ['last_patient_on', 'Poslednji pacijent'], ['closed_on', 'Zatvoren'],
]
const NUMBERS: [string, string][] = [
  ['target_enrollment', 'Plan uključivanja'], ['screened', 'Skrinirano'], ['randomized', 'Randomizovano'], ['screen_failed', 'Neuspeo skrining'],
  ['discontinued', 'Odustalo'], ['major_deviations', 'Važne devijacije'], ['avg_query_response_days', 'Odgovor na upite (dana)'],
]

export default function StudySitePage() {
  const id = Number(useParams().id)
  const [ss, setSs] = useState<StudySiteDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [modal, setModal] = useState<{ kind: 'edit' } | { kind: 'role' } | { kind: 'rate'; replaces?: Rating } | null>(null)
  const canEdit = useCanEdit()

  const load = () => studyApi.studySite(id).then(setSs).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  if (error && !ss) return <ErrorBox error={error} />
  if (!ss) return <Loading />
  const editable = canEdit(ss) && !ss.is_public
  const names = Object.fromEntries(ss.roles.map((r) => [r.person.id, personName(r.person)]))
  const d = ss.derived

  return (
    <Stack spacing={2} sx={{ maxWidth: 1000, mx: 'auto' }}>
      <Card>
        <CardContent>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
            <SourceBadge study={ss.study} />
            <StatusChip status={ss.status} source={ss.data_source} />
            {ss.data_source === 'DEMO' && ss.study.data_source !== 'DEMO' && <DemoBadge source="DEMO" />}
            <Box sx={{ flex: 1 }} />
            {editable && <IconButton onClick={() => setModal({ kind: 'edit' })}><EditIcon /></IconButton>}
          </Stack>
          <Typography variant="h6" sx={{ fontWeight: 700, mt: 0.5 }}>
            <Link component={RouterLink} to={`/sites/${ss.site.id}`} underline="hover">{ss.site.name}</Link>
          </Typography>
          <Typography color="text.secondary">{ss.employer.name}</Typography>
          <Typography variant="body2" sx={{ mt: 1 }}>
            Studija: <Link component={RouterLink} to={`/studies/${ss.study.id}`} underline="hover">{ss.study.title}</Link>
          </Typography>
          {ss.is_public && <Alert severity="info" sx={{ mt: 1.5 }}>Javni zapis: nema prekretnica, metrika ni ocena.</Alert>}
        </CardContent>
      </Card>

      {!ss.is_public && (
        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0,1fr)', md: 'repeat(2, minmax(0,1fr))' }, gap: 2 }}>
          <Card>
            <CardContent>
              <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Prekretnice</Typography>
              <Table size="small"><TableBody>
                {MILESTONES.map(([k, label]) => (
                  <TableRow key={k}><TableCell>{label}</TableCell><TableCell align="right">{formatDate(ss[k as keyof StudySiteDetail] as string | null) || '—'}</TableCell></TableRow>
                ))}
              </TableBody></Table>
            </CardContent>
          </Card>
          <Card>
            <CardContent>
              <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Učinak (zbirno, bez podataka o pacijentima)</Typography>
              <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1, mb: 1.5 }}>
                <Metric label="Uključeno / plan" value={pct(d.enrollment_ratio)} />
                <Metric label="Zadržavanje" value={pct(d.retention_rate)} />
                <Metric label="Devijacije po uključenom" value={d.deviation_rate == null ? '—' : d.deviation_rate.toFixed(2)} />
                <Metric label="Dana do aktivacije" value={d.days_to_activation ?? '—'} />
                <Metric label="Dana do prvog pacijenta" value={d.days_to_first_patient ?? '—'} />
                <Metric label="Odgovor na feasibility (dana)" value={d.feasibility_response_days ?? '—'} />
              </Stack>
              <Table size="small"><TableBody>
                {NUMBERS.map(([k, label]) => (
                  <TableRow key={k}><TableCell>{label}</TableCell><TableCell align="right">{(ss[k as keyof StudySiteDetail] as number | null) ?? '—'}</TableCell></TableRow>
                ))}
              </TableBody></Table>
            </CardContent>
          </Card>
        </Box>
      )}

      <Card>
        <CardContent>
          <Stack direction="row" sx={{ alignItems: 'center', mb: 1 }}>
            <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>Tim na studiji</Typography>
            <Button startIcon={<AddIcon />} onClick={() => setModal({ kind: 'role' })}>Dodaj</Button>
          </Stack>
          {ss.roles.length === 0 && <Typography color="text.secondary">Niko nije unet.</Typography>}
          <Stack spacing={1}>
            {ss.roles.map((r) => (
              <Stack key={r.id} direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                <RoleChip role={r.role} muted={!!r.end_date} />
                <Link component={RouterLink} to={`/people/${r.person.id}`} underline="hover">{personName(r.person)}</Link>
                <Typography variant="body2" color="text.secondary">
                  {r.start_date ? `${formatDate(r.start_date)} – ${r.end_date ? formatDate(r.end_date) : 'danas'}` : ''}
                </Typography>
              </Stack>
            ))}
          </Stack>
        </CardContent>
      </Card>

      {!ss.is_public && (
        <Card>
          <CardContent>
            <Stack direction="row" sx={{ alignItems: 'center', mb: 1 }}>
              <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>Ocene saradnje</Typography>
              <Button startIcon={<AddIcon />} onClick={() => setModal({ kind: 'rate' })}>Oceni</Button>
            </Stack>
            <RatingSummary summary={ss.ratings.summary} />
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5, mb: 1 }}>
              Prosek se prikazuje tek od 3 ocene. Ocena se ne briše; ispravka zamenjuje prethodnu u proseku.
            </Typography>
            <Table size="small"><TableBody>
              {ss.ratings.items.map((r) => (
                <TableRow key={r.id} sx={{ opacity: r.replaced ? 0.5 : 1 }}>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{r.person_id ? names[r.person_id] ?? 'Osoba' : 'Centar'}</TableCell>
                  <TableCell>{DIMENSION_LABEL[r.dimension]}</TableCell>
                  <TableCell><Stars size="small" value={r.score} readOnly /></TableCell>
                  <TableCell>{r.comment}{r.replaced && <Chip size="small" label="ispravljeno" sx={{ ml: 1, height: 18 }} />}</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{formatDate(r.created_at)}</TableCell>
                  <TableCell>{!r.replaced && <Button size="small" onClick={() => setModal({ kind: 'rate', replaces: r })}>Ispravi</Button>}</TableCell>
                </TableRow>
              ))}
            </TableBody></Table>
          </CardContent>
        </Card>
      )}

      <EditDialog open={modal?.kind === 'edit'} ss={ss} onClose={() => setModal(null)} onSaved={(x) => { setSs(x); setModal(null) }} />
      <RoleDialog open={modal?.kind === 'role'} ssId={ss.id} onClose={() => setModal(null)} onSaved={(x) => { setSs(x); setModal(null) }} />
      <RateDialog open={modal?.kind === 'rate'} ss={ss} replaces={modal?.kind === 'rate' ? modal.replaces : undefined}
        onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />
    </Stack>
  )
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <Box sx={{ border: '1px solid #e1e5ea', borderRadius: 1.5, px: 1.25, py: 0.75, minWidth: 120 }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography sx={{ fontWeight: 700 }}>{value}</Typography>
    </Box>
  )
}

function EditDialog({ open, ss, onClose, onSaved }: { open: boolean; ss: StudySiteDetail; onClose: () => void; onSaved: (x: StudySiteDetail) => void }) {
  const [f, setF] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (!open) return
    setError(null)
    const v: Record<string, string> = { status: ss.status }
    for (const [k] of [...MILESTONES, ...NUMBERS]) v[k] = (ss[k as keyof StudySiteDetail] as string | number | null)?.toString() ?? ''
    setF(v)
  }, [open, ss])

  const save = async () => {
    const body: Record<string, string | number | null> = { status: f.status }
    for (const [k] of MILESTONES) body[k] = f[k] || null
    for (const [k] of NUMBERS) body[k] = f[k] === '' ? null : Number(f[k])
    try { onSaved(await studyApi.updateStudySite(ss.id, body as never)) } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Centar na studiji: status, prekretnice, brojevi</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField select label="Status" value={f.status ?? ''} onChange={(e) => setF({ ...f, status: e.target.value })} sx={{ maxWidth: 260 }}>
            {STATUSES.map((s) => <MenuItem key={s} value={s}>{STATUS_LABEL[s]}</MenuItem>)}
          </TextField>
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'repeat(3, 1fr)' }, gap: 1.5 }}>
            {MILESTONES.map(([k, label]) => (
              <TextField key={k} label={label} type="date" value={f[k] ?? ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
            ))}
          </Box>
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr 1fr', sm: 'repeat(4, 1fr)' }, gap: 1.5 }}>
            {NUMBERS.map(([k, label]) => (
              <TextField key={k} label={label} type="number" value={f[k] ?? ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} slotProps={{ htmlInput: { min: 0 } }} />
            ))}
          </Box>
          <Typography variant="caption" color="text.secondary">Sve izmene se čuvaju u istoriji (ko, kada, stare i nove vrednosti).</Typography>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}

function RoleDialog({ open, ssId, onClose, onSaved }: { open: boolean; ssId: number; onClose: () => void; onSaved: (x: StudySiteDetail) => void }) {
  const [q, setQ] = useState('')
  const [people, setPeople] = useState<PersonSearchItem[]>([])
  const [person, setPerson] = useState<PersonSearchItem | null>(null)
  const [role, setRole] = useState('PI')
  const [start, setStart] = useState('')
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { if (open) { setPerson(null); setRole('PI'); setStart(''); setError(null) } }, [open])
  useEffect(() => {
    if (!open) return
    const t = setTimeout(() => api.search({ q, limit: 20 }).then((r) => setPeople(r.items)), 250)
    return () => clearTimeout(t)
  }, [q, open])
  const save = async () => {
    try { onSaved(await studyApi.addRole(ssId, { person_id: person!.id, role, start_date: start || null, end_date: null })) } catch (e) { setError((e as Error).message) }
  }
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Uloga na studiji</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Autocomplete options={people} value={person} onChange={(_, v) => setPerson(v)} inputValue={q} onInputChange={(_, v) => setQ(v)}
            filterOptions={(x) => x} getOptionLabel={(p) => personName(p)} isOptionEqualToValue={(a, b) => a.id === b.id}
            renderInput={(p) => <TextField {...p} label="Osoba" required />} />
          <TextField select label="Uloga" value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map((r) => <MenuItem key={r} value={r}>{ROLE_LABEL[r]}</MenuItem>)}
          </TextField>
          <TextField label="Od" type="date" value={start} onChange={(e) => setStart(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!person}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}

function RateDialog({ open, ss, replaces, onClose, onSaved }: {
  open: boolean; ss: StudySiteDetail; replaces?: Rating; onClose: () => void; onSaved: () => void
}) {
  const [target, setTarget] = useState<number | ''>('')
  const [dimension, setDimension] = useState('COMMUNICATION')
  const [score, setScore] = useState<number | null>(4)
  const [comment, setComment] = useState('')
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (!open) return
    setError(null)
    setTarget(replaces?.person_id ?? '')
    setDimension(replaces?.dimension ?? 'COMMUNICATION')
    setScore(replaces ? replaces.score : 4)
    setComment('')
  }, [open, replaces])
  const save = async () => {
    try {
      await studyApi.rate(ss.id, { person_id: target === '' ? null : target, dimension, score: score ?? 3, comment: comment.trim() || null,
        replaces_id: replaces?.id ?? null })
      onSaved()
    } catch (e) { setError((e as Error).message) }
  }
  const people = [...new Map(ss.roles.map((r) => [r.person.id, r.person])).values()]
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{replaces ? 'Ispravka ocene' : 'Nova ocena'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField select label="Koga ocenjujete" value={target} disabled={!!replaces} onChange={(e) => setTarget(e.target.value === '' ? '' : Number(e.target.value))}>
            <MenuItem value="">Centar</MenuItem>
            {people.map((p) => <MenuItem key={p.id} value={p.id}>{personName(p)}</MenuItem>)}
          </TextField>
          <TextField select label="Dimenzija" value={dimension} disabled={!!replaces} onChange={(e) => setDimension(e.target.value)}>
            {Object.entries(DIMENSION_LABEL).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <Box><Typography variant="caption" color="text.secondary">Ocena</Typography><Stars value={score} onChange={(_, v) => setScore(v)} /></Box>
          <TextField label="Komentar (činjenično, do 280 znakova)" multiline minRows={2} value={comment} onChange={(e) => setComment(e.target.value)}
            slotProps={{ htmlInput: { maxLength: 280 } }} helperText={`${comment.length}/280 · komentar vidi i osoba na koju se odnosi`} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!score}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
