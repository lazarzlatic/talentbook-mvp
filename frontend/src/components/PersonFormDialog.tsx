import {
  Alert, Autocomplete, Button, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, MenuItem, Stack, TextField,
} from '@mui/material'
import { useEffect, useState } from 'react'
import { api, type PersonInput, type PersonProfile } from '../api'

const EMPTY: PersonInput = {
  first_name: '', last_name: '', title: '', specialty: '', subspecialty: '', headline: '', email: '', location: '', summary: '',
  languages: ['sr'], consent_basis: 'LEGITIMATE_INTEREST', consent_date: null, visible_to_cro: true,
}
const TITLES = ['dr', 'prim. dr', 'prof. dr', 'doc. dr', 'mr ph.', 'VMS']
const LANGS = ['sr', 'en', 'de', 'fr', 'ru', 'hu']

interface Props {
  open: boolean
  person?: PersonProfile
  onClose: () => void
  onSaved: (p: PersonProfile) => void
}

export default function PersonFormDialog({ open, person, onClose, onSaved }: Props) {
  const [form, setForm] = useState<PersonInput>(EMPTY)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (open) {
      setError(null)
      setForm(person ? { ...EMPTY, ...person } : EMPTY)
    }
  }, [open, person])

  const set = (k: keyof PersonInput) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })
  const clean = (v: string | null) => (v ?? '').trim() || null

  const save = async () => {
    setSaving(true)
    setError(null)
    const body: PersonInput = {
      ...form,
      first_name: form.first_name.trim(), last_name: form.last_name.trim(), title: clean(form.title), specialty: clean(form.specialty),
      subspecialty: clean(form.subspecialty), headline: clean(form.headline), email: clean(form.email), location: clean(form.location),
      summary: clean(form.summary), consent_date: form.consent_date || null,
    }
    try {
      onSaved(person ? await api.updatePerson(person.id, body) : await api.createPerson(body))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{person ? 'Izmena profila' : 'Nova osoba'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Stack direction="row" spacing={2}>
            <Autocomplete freeSolo options={TITLES} inputValue={form.title ?? ''} sx={{ width: 140 }}
              onInputChange={(_, v) => setForm({ ...form, title: v })} renderInput={(p) => <TextField {...p} label="Titula" />} />
            <TextField label="Ime" required fullWidth value={form.first_name} onChange={set('first_name')} autoFocus />
            <TextField label="Prezime" required fullWidth value={form.last_name} onChange={set('last_name')} />
          </Stack>
          <Stack direction="row" spacing={2}>
            <TextField label="Specijalnost" fullWidth value={form.specialty ?? ''} onChange={set('specialty')} />
            <TextField label="Uža specijalnost" fullWidth value={form.subspecialty ?? ''} onChange={set('subspecialty')} />
          </Stack>
          <TextField label="Kratak opis" placeholder="npr. Glavni istraživač, KC Srbije" value={form.headline ?? ''} onChange={set('headline')} />
          <Stack direction="row" spacing={2}>
            <TextField label="Email" type="email" fullWidth value={form.email ?? ''} onChange={set('email')} />
            <TextField label="Grad" fullWidth value={form.location ?? ''} onChange={set('location')} />
          </Stack>
          <Autocomplete multiple freeSolo options={LANGS} value={form.languages} onChange={(_, v) => setForm({ ...form, languages: v })}
            renderInput={(p) => <TextField {...p} label="Jezici (ISO kodovi)" />} />
          <TextField label="Beleška" multiline minRows={2} value={form.summary ?? ''} onChange={set('summary')} />
          <Stack direction="row" spacing={2}>
            <TextField select label="Pravni osnov obrade" fullWidth value={form.consent_basis}
              onChange={(e) => setForm({ ...form, consent_basis: e.target.value as PersonInput['consent_basis'] })}>
              <MenuItem value="LEGITIMATE_INTEREST">Legitimni interes</MenuItem>
              <MenuItem value="CONSENT">Saglasnost</MenuItem>
            </TextField>
            <TextField label="Datum" type="date" fullWidth value={form.consent_date ?? ''} onChange={set('consent_date')} slotProps={{ inputLabel: { shrink: true } }} />
          </Stack>
          <FormControlLabel control={<Checkbox checked={form.visible_to_cro} onChange={(e) => setForm({ ...form, visible_to_cro: e.target.checked })} />}
            label="Vidljiv CRO korisnicima" />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={saving || !form.first_name.trim() || !form.last_name.trim()}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
