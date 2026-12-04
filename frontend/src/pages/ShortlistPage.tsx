import {
  Alert, Box, Button, Card, CardContent, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Stack, TextField, Tooltip, Typography,
} from '@mui/material'
import DeleteIcon from '@mui/icons-material/DeleteOutlined'
import DownloadIcon from '@mui/icons-material/Download'
import EditIcon from '@mui/icons-material/EditOutlined'
import ReplayIcon from '@mui/icons-material/Replay'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { api, ROLE_LABEL, type ShortlistDetail, type ShortlistItem, type SiteSearchItem } from '../api'
import { DemoBadge, ErrorBox, Loading } from '../components/common'
import { BreakdownDialog, profileFrom, SiteCard } from './FindTeamPage'

export default function ShortlistPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [sl, setSl] = useState<ShortlistDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [breakdown, setBreakdown] = useState<SiteSearchItem | null>(null)
  const [editing, setEditing] = useState(false)
  const [noteFor, setNoteFor] = useState<ShortlistItem | null>(null)
  const [deleting, setDeleting] = useState(false)

  useEffect(() => { api.shortlist(Number(id)).then(setSl).catch((e) => setError(e.message)) }, [id])
  if (error && !sl) return <ErrorBox error={error} />
  if (!sl) return <Loading />

  const p = sl.search_profile
  const profileText = [
    sl.indication && `${sl.indication.code} ${sl.indication.name}`, p.phase && `faza ${p.phase}`, p.city, p.country,
    p.patients_needed && `${p.patients_needed} pacijenata po centru`, `uloge: ${p.required_roles.map((r) => ROLE_LABEL[r]).join(', ')}`,
    p.required_equipment.length > 0 && `oprema: ${p.required_equipment.join(', ')}`,
    p.required_skills.length > 0 && `veštine: ${p.required_skills.join(', ')}`, p.languages.length > 0 && `jezik: ${p.languages.join(', ')}`,
  ].filter(Boolean).join(' · ')

  const act = (fn: Promise<ShortlistDetail>) => fn.then(setSl).catch((e) => setError(e.message))

  return (
    <Stack spacing={2} sx={{ maxWidth: 900, mx: 'auto' }}>
      <ErrorBox error={error} />
      <Card>
        <CardContent>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'flex-start' }}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                <Typography variant="h5" sx={{ fontWeight: 700, wordBreak: 'break-word' }}>{sl.name}</Typography>
                <DemoBadge source={sl.data_source} />
              </Stack>
              {sl.note && <Typography sx={{ mt: 0.5, whiteSpace: 'pre-line' }}>{sl.note}</Typography>}
              <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>Profil pretrage: {profileText}</Typography>
            </Box>
            <IconButton onClick={() => setEditing(true)}><EditIcon /></IconButton>
            <IconButton onClick={() => setDeleting(true)}><DeleteIcon /></IconButton>
          </Stack>
          <Stack direction="row" spacing={1} sx={{ mt: 2, flexWrap: 'wrap', gap: 1 }}>
            <Button variant="contained" startIcon={<DownloadIcon />} disabled={!sl.items.length}
              onClick={() => api.exportShortlist(sl.id).catch((e) => setError(e.message))}>Izvezi CSV</Button>
            <Button variant="outlined" startIcon={<ReplayIcon />} disabled={!sl.indication}
              onClick={() => navigate('/', { state: { profile: profileFrom(p, sl.indication) } })}>Ponovi pretragu</Button>
          </Stack>
        </CardContent>
      </Card>

      {sl.items.length === 0 && <Alert severity="info">Lista je prazna. Dodajte centre iz rezultata „Nađi tim”.</Alert>}
      {sl.items.map((it) => (
        <Box key={it.id}>
          {!it.passes_filters && (
            <Alert severity="warning" sx={{ mb: 0.5 }}>
              Centar više ne prolazi obavezne uslove ovog profila{it.from_snapshot ? '; prikazan je snimak iz trenutka dodavanja.' : '.'}
            </Alert>
          )}
          {it.note && <Typography variant="body2" sx={{ mb: 0.5 }}><b>Beleška:</b> {it.note}</Typography>}
          {it.result ? (
            <SiteCard item={it.result} onScore={() => setBreakdown(it.result)} actions={<ItemActions it={it} onNote={() => setNoteFor(it)}
              onRemove={() => act(api.deleteShortlistItem(it.id))} />} />
          ) : (
            <Card><CardContent>
              <Typography component={RouterLink} to={`/sites/${it.site.id}`} sx={{ fontWeight: 700 }}>{it.site.name}</Typography>
              <Typography variant="body2" color="text.secondary">{it.employer.name}{it.site.city ? ` · ${it.site.city}` : ''}</Typography>
              <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
                <ItemActions it={it} onNote={() => setNoteFor(it)} onRemove={() => act(api.deleteShortlistItem(it.id))} />
              </Stack>
            </CardContent></Card>
          )}
        </Box>
      ))}

      <BreakdownDialog item={breakdown} onClose={() => setBreakdown(null)} />
      <EditDialog open={editing} title="Uži izbor" initial={{ name: sl.name, note: sl.note ?? '' }} withName
        onClose={() => setEditing(false)}
        onSave={(v) => act(api.updateShortlist(sl.id, { name: v.name, note: v.note || null })).then(() => setEditing(false))} />
      <EditDialog open={!!noteFor} title="Beleška o centru" initial={{ name: '', note: noteFor?.note ?? '' }}
        onClose={() => setNoteFor(null)}
        onSave={(v) => noteFor && act(api.updateShortlistItem(noteFor.id, v.note || null)).then(() => setNoteFor(null))} />
      <Dialog open={deleting} onClose={() => setDeleting(false)}>
        <DialogTitle>Obrisati „{sl.name}”?</DialogTitle>
        <DialogContent>Briše se lista i beleške. Centri i ljudi ostaju.</DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleting(false)}>Otkaži</Button>
          <Button color="error" variant="contained" onClick={() => api.deleteShortlist(sl.id).then(() => navigate('/shortlists'))}>Obriši</Button>
        </DialogActions>
      </Dialog>
    </Stack>
  )
}

function ItemActions({ it, onNote, onRemove }: { it: ShortlistItem; onNote: () => void; onRemove: () => void }) {
  return (
    <>
      <Button size="small" onClick={onNote}>{it.note ? 'Izmeni belešku' : 'Beleška'}</Button>
      <Tooltip title="Ukloni sa liste"><Button size="small" color="error" onClick={onRemove}>Ukloni</Button></Tooltip>
    </>
  )
}

function EditDialog({ open, title, initial, withName, onClose, onSave }: {
  open: boolean; title: string; initial: { name: string; note: string }; withName?: boolean
  onClose: () => void; onSave: (v: { name: string; note: string }) => void
}) {
  const [v, setV] = useState(initial)
  useEffect(() => { if (open) setV(initial) }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {withName && <TextField label="Naziv" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} required />}
          <TextField label="Beleška" value={v.note} onChange={(e) => setV({ ...v, note: e.target.value })} multiline minRows={3} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" disabled={withName && !v.name.trim()} onClick={() => onSave(v)}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
