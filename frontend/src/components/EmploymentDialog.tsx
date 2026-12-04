import {
  Alert, Autocomplete, Button, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Stack, TextField,
} from '@mui/material'
import { useEffect, useState } from 'react'
import { api, type Employer, type Employment, type PersonProfile } from '../api'

interface Props {
  open: boolean
  personId: number
  employment?: Employment
  onClose: () => void
  onSaved: (p: PersonProfile) => void
}

// <input type="month"> works with "YYYY-MM"; API wants full dates.
const toMonth = (d: string | null) => (d ? d.slice(0, 7) : '')
const fromMonth = (m: string) => `${m}-01`

export default function EmploymentDialog({ open, personId, employment, onClose, onSaved }: Props) {
  const [employers, setEmployers] = useState<Employer[]>([])
  const [employer, setEmployer] = useState('')
  const [title, setTitle] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [current, setCurrent] = useState(false)
  const [description, setDescription] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    api.employers().then(setEmployers)
    setError(null)
    setEmployer(employment?.employer.name ?? '')
    setTitle(employment?.title ?? '')
    setStart(toMonth(employment?.start_date ?? null))
    setEnd(toMonth(employment?.end_date ?? null))
    setCurrent(employment ? employment.end_date === null : false)
    setDescription(employment?.description ?? '')
  }, [open, employment])

  const save = async () => {
    const body = {
      employer_name: employer.trim(),
      title: title.trim(),
      start_date: fromMonth(start),
      end_date: current || !end ? null : fromMonth(end),
      description: description.trim() || null,
    }
    try {
      onSaved(employment ? await api.updateEmployment(employment.id, body) : await api.addEmployment(personId, body))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const valid = employer.trim() && title.trim() && start && (current || end)

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{employment ? 'Izmena radnog iskustva' : 'Novo radno iskustvo'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Autocomplete
            freeSolo
            options={employers.map((e) => e.name)}
            inputValue={employer}
            onInputChange={(_, v) => setEmployer(v)}
            renderInput={(p) => <TextField {...p} label="Poslodavac" required helperText="Izaberite postojećeg ili upišite novi naziv" />}
          />
          <TextField label="Pozicija" required value={title} onChange={(e) => setTitle(e.target.value)} />
          <Stack direction="row" spacing={2}>
            <TextField label="Od" type="month" required fullWidth value={start} onChange={(e) => setStart(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
            <TextField label="Do" type="month" fullWidth disabled={current} value={current ? '' : end} onChange={(e) => setEnd(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
          </Stack>
          <FormControlLabel control={<Checkbox checked={current} onChange={(e) => setCurrent(e.target.checked)} />} label="Trenutno radi ovde" />
          <TextField label="Opis" multiline minRows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!valid}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
