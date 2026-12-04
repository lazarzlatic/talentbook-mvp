import {
  Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, MenuItem, Radio, RadioGroup, Stack, TextField,
} from '@mui/material'
import { useEffect, useState } from 'react'
import { api, type Shortlist, type SiteSearchInput, type SiteSearchItem } from '../api'

interface Props {
  item: SiteSearchItem | null
  profile: SiteSearchInput | null
  defaultName: string
  onClose: () => void
  onAdded: (shortlistId: number, name: string) => void
}

/** FR-10: put a site from the search results on an existing shortlist or on a new one (which stores the search profile). */
export default function AddToShortlistDialog({ item, profile, defaultName, onClose, onAdded }: Props) {
  const [lists, setLists] = useState<Shortlist[]>([])
  const [mode, setMode] = useState<'new' | 'existing'>('new')
  const [target, setTarget] = useState<number | ''>('')
  const [name, setName] = useState(defaultName)
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!item) return
    setError(null); setNote(''); setName(defaultName)
    api.shortlists().then((r) => {
      // lists for the same indication first
      const same = r.filter((x) => x.search_profile.indication_id === profile?.indication_id)
      setLists([...same, ...r.filter((x) => !same.includes(x))])
      setMode(same.length ? 'existing' : 'new')
      setTarget(same[0]?.id ?? r[0]?.id ?? '')
    }).catch(() => setLists([]))
  }, [item, profile, defaultName])

  const save = async () => {
    if (!item || !profile) return
    setBusy(true); setError(null)
    try {
      let id = target as number
      let listName = lists.find((x) => x.id === id)?.name ?? ''
      if (mode === 'new') {
        const sl = await api.createShortlist({ name: name.trim(), note: null, search_profile: { ...profile, offset: 0 } })
        id = sl.id; listName = sl.name
      }
      await api.addShortlistItem(id, { site_id: item.site.id, note: note.trim() || null })
      onAdded(id, listName)
    } catch (e) {
      setError((e as Error).message.includes('409') || (e as Error).message.includes('already') ? 'Centar je već na tom užem izboru.' : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={!!item} onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>Dodaj u uži izbor</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField label="Centar" value={item ? `${item.site.name}, ${item.employer.name}` : ''} disabled multiline />
          <RadioGroup row value={mode} onChange={(e) => setMode(e.target.value as 'new' | 'existing')}>
            <FormControlLabel value="existing" control={<Radio size="small" />} label="Postojeći" disabled={!lists.length} />
            <FormControlLabel value="new" control={<Radio size="small" />} label="Novi uži izbor" />
          </RadioGroup>
          {mode === 'existing' ? (
            <TextField select label="Uži izbor" value={target} onChange={(e) => setTarget(Number(e.target.value))}>
              {lists.map((l) => (
                <MenuItem key={l.id} value={l.id}>{l.name} ({l.item_count})</MenuItem>
              ))}
            </TextField>
          ) : (
            <TextField label="Naziv" value={name} onChange={(e) => setName(e.target.value)} required
              helperText="Čuva se i profil pretrage, da biste je mogli ponoviti." />
          )}
          <TextField label="Beleška (nije obavezno)" value={note} onChange={(e) => setNote(e.target.value)} multiline minRows={2} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={busy || (mode === 'new' ? !name.trim() : target === '')}>Dodaj</Button>
      </DialogActions>
    </Dialog>
  )
}
