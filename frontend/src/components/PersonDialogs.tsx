import {
  Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Stack, TextField, Typography,
} from '@mui/material'
import DeleteIcon from '@mui/icons-material/DeleteOutlined'
import { useEffect, useState } from 'react'
import { AVAILABILITY_LABEL, QUAL_LABEL, api, type Indication, type PersonProfile, type Qualification } from '../api'
import IndicationPicker from './IndicationPicker'

// ------------------------------------------------------------------ qualification
export function QualificationDialog({ open, person, item, onClose, onSaved }: {
  open: boolean; person: PersonProfile; item?: Qualification; onClose: () => void; onSaved: (p: PersonProfile) => void
}) {
  const [type, setType] = useState('GCP')
  const [name, setName] = useState('')
  const [issued, setIssued] = useState('')
  const [expires, setExpires] = useState('')
  const [issuer, setIssuer] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setType(item?.type ?? 'GCP')
    setName(item?.name ?? '')
    setIssued(item?.issued_on ?? '')
    setExpires(item?.expires_on ?? '')
    setIssuer(item?.issuer ?? '')
  }, [open, item])

  const save = async () => {
    const body = { type, name: name.trim() || null, issued_on: issued || null, expires_on: expires || null, issuer: issuer.trim() || null }
    try {
      onSaved(item ? await api.updateQualification(person.id, item.id, body) : await api.addQualification(person.id, body))
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{item ? 'Izmena kvalifikacije' : 'Nova kvalifikacija'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField select label="Vrsta" value={type} onChange={(e) => setType(e.target.value)}>
            {Object.entries(QUAL_LABEL).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <TextField label="Naziv" placeholder="npr. ICH GCP E6(R3)" value={name} onChange={(e) => setName(e.target.value)} />
          <Stack direction="row" spacing={2}>
            <TextField label="Izdato" type="date" fullWidth value={issued} onChange={(e) => setIssued(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
            <TextField label="Ističe" type="date" fullWidth value={expires} onChange={(e) => setExpires(e.target.value)} slotProps={{ inputLabel: { shrink: true } }}
              helperText={type === 'GCP' ? 'GCP važi samo sa datumom isteka' : undefined} />
          </Stack>
          <TextField label="Izdavač" value={issuer} onChange={(e) => setIssuer(e.target.value)} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}

// ------------------------------------------------------------------ availability
export function AvailabilityDialog({ open, person, onClose, onSaved }: {
  open: boolean; person: PersonProfile; onClose: () => void; onSaved: (p: PersonProfile) => void
}) {
  const [status, setStatus] = useState('AVAILABLE')
  const [max, setMax] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setStatus(person.availability.status ?? 'AVAILABLE')
    setMax(person.availability.max_new_studies?.toString() ?? '')
  }, [open, person])

  const save = async () => {
    try {
      onSaved(await api.setAvailability(person.id, { availability_status: status, max_new_studies: max === '' ? null : Number(max) }))
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>Dostupnost za nove studije</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            {Object.entries(AVAILABILITY_LABEL).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <TextField label="Koliko još studija može da primi" type="number" value={max} onChange={(e) => setMax(e.target.value)} />
          <Typography variant="caption" color="text.secondary">Čuvanjem se dostupnost potvrđuje sa današnjim datumom.</Typography>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save}>Sačuvaj i potvrdi</Button>
      </DialogActions>
    </Dialog>
  )
}

// ------------------------------------------------------------------ experience by indication
export function PersonIndicationsDialog({ open, person, onClose, onSaved }: {
  open: boolean; person: PersonProfile; onClose: () => void; onSaved: (p: PersonProfile) => void
}) {
  const [rows, setRows] = useState<{ indication: Indication; years: string }[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setRows(person.indications.map((i) => ({ indication: i.indication, years: i.years?.toString() ?? '' })))
  }, [open, person])

  const save = async () => {
    try {
      onSaved(await api.setPersonIndications(person.id, rows.map((r) => ({ indication_id: r.indication.id, years: r.years ? Number(r.years) : null }))))
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Iskustvo po indikacijama</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <IndicationPicker value={null} label="Dodaj indikaciju (MKB-10)" exclude={rows.map((r) => r.indication.id)}
            onChange={(v) => v && setRows([...rows, { indication: v, years: '' }])} />
          {rows.length === 0 && <Typography color="text.secondary">Nema unetih indikacija.</Typography>}
          {rows.map((r, idx) => (
            <Stack key={r.indication.id} direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
              <Typography sx={{ flex: 1 }}><b>{r.indication.code}</b> {r.indication.name}</Typography>
              <TextField size="small" type="number" label="Godina" sx={{ width: 90 }} value={r.years}
                onChange={(e) => setRows(rows.map((x, i) => (i === idx ? { ...x, years: e.target.value } : x)))} />
              <IconButton onClick={() => setRows(rows.filter((_, i) => i !== idx))}><DeleteIcon /></IconButton>
            </Stack>
          ))}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
