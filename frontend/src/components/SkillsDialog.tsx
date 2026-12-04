import {
  Alert, Autocomplete, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Rating, Stack, TextField, Typography,
} from '@mui/material'
import DeleteIcon from '@mui/icons-material/DeleteOutlined'
import { useEffect, useState } from 'react'
import { api, LEVELS, type PersonProfile, type PersonSkillInput } from '../api'

interface Props {
  open: boolean
  person: PersonProfile
  onClose: () => void
  onSaved: (p: PersonProfile) => void
}

export default function SkillsDialog({ open, person, onClose, onSaved }: Props) {
  const [items, setItems] = useState<PersonSkillInput[]>([])
  const [options, setOptions] = useState<string[]>([])
  const [input, setInput] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setItems(person.skills.map(({ name, level, years }) => ({ name, level, years })))
    api.skills().then((s) => setOptions(s.map((x) => x.name)))
  }, [open, person])

  const add = (name: string | null) => {
    const n = name?.trim()
    if (!n || items.some((i) => i.name.toLowerCase() === n.toLowerCase())) return
    setItems([...items, { name: n, level: 3, years: null }])
    setInput('')
  }
  const update = (idx: number, patch: Partial<PersonSkillInput>) =>
    setItems(items.map((it, i) => (i === idx ? { ...it, ...patch } : it)))

  const save = async () => {
    try {
      onSaved(await api.setSkills(person.id, items))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Veštine, procedure i sistemi</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Autocomplete
            freeSolo
            options={options.filter((o) => !items.some((i) => i.name.toLowerCase() === o.toLowerCase()))}
            inputValue={input}
            onInputChange={(_, v) => setInput(v)}
            onChange={(_, v) => add(v)}
            renderInput={(p) => <TextField {...p} label="Dodaj" helperText="Izaberite sa liste ili upišite novu i pritisnite Enter" />}
          />
          {items.length === 0 && <Typography color="text.secondary">Ništa nije uneto.</Typography>}
          {items.map((it, idx) => (
            <Stack key={it.name} direction="row" spacing={2} sx={{ alignItems: 'center' }}>
              <Typography sx={{ flex: 1, fontWeight: 500 }}>{it.name}</Typography>
              <Box sx={{ textAlign: 'center', minWidth: 120 }}>
                <Rating size="small" value={it.level} onChange={(_, v) => v && update(idx, { level: v })} />
                <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>{LEVELS[it.level]}</Typography>
              </Box>
              <TextField
                size="small" type="number" label="Godina" sx={{ width: 90 }}
                value={it.years ?? ''} onChange={(e) => update(idx, { years: e.target.value ? Number(e.target.value) : null })}
              />
              <IconButton onClick={() => setItems(items.filter((_, i) => i !== idx))}><DeleteIcon /></IconButton>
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
