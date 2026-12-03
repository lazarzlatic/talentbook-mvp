import { Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, Stack, TextField } from '@mui/material'
import { useEffect, useState } from 'react'
import { api, type PersonInput, type PersonProfile } from '../api'

const EMPTY: PersonInput = { first_name: '', last_name: '', headline: '', email: '', location: '', summary: '' }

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
      setForm(person ? { ...person } : EMPTY)
    }
  }, [open, person])

  const set = (k: keyof PersonInput) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })

  const save = async () => {
    setSaving(true)
    setError(null)
    const body: PersonInput = {
      first_name: form.first_name.trim(),
      last_name: form.last_name.trim(),
      headline: form.headline?.trim() || null,
      email: form.email?.trim() || null,
      location: form.location?.trim() || null,
      summary: form.summary?.trim() || null,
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
      <DialogTitle>{person ? 'Edit profile' : 'Add person'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Stack direction="row" spacing={2}>
            <TextField label="First name" required fullWidth value={form.first_name} onChange={set('first_name')} autoFocus />
            <TextField label="Last name" required fullWidth value={form.last_name} onChange={set('last_name')} />
          </Stack>
          <TextField label="Headline" placeholder="e.g. Senior Backend Developer" value={form.headline ?? ''} onChange={set('headline')} />
          <Stack direction="row" spacing={2}>
            <TextField label="Email" type="email" fullWidth value={form.email ?? ''} onChange={set('email')} />
            <TextField label="Location" fullWidth value={form.location ?? ''} onChange={set('location')} />
          </Stack>
          <TextField label="Summary" multiline minRows={3} value={form.summary ?? ''} onChange={set('summary')} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={save} disabled={saving || !form.first_name.trim() || !form.last_name.trim()}>
          Save
        </Button>
      </DialogActions>
    </Dialog>
  )
}
