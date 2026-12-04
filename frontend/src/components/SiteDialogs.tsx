import {
  Alert, Autocomplete, Button, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton,
  MenuItem, Stack, TextField, Typography,
} from '@mui/material'
import DeleteIcon from '@mui/icons-material/DeleteOutlined'
import { useEffect, useState } from 'react'
import {
  ROLES, ROLE_LABEL, api, personName, type EmployerListItem, type Indication, type PersonSearchItem, type Role,
  type SiteProfile, type Staff,
} from '../api'
import IndicationPicker from './IndicationPicker'

const EQUIPMENT = ['-80°C zamrzivač', '-20°C zamrzivač', 'centrifuga sa hlađenjem', 'EKG', 'ehokardiografija', 'spirometar',
  'apoteka za ispitivani lek', 'infuzioni kabinet', 'laboratorija', 'CT', 'MR', 'EEG', 'endoskopija']

// ------------------------------------------------------------------ site form
export function SiteFormDialog({ open, site, onClose, onSaved }: {
  open: boolean; site?: SiteProfile; onClose: () => void; onSaved: (s: SiteProfile) => void
}) {
  const [employers, setEmployers] = useState<EmployerListItem[]>([])
  const [employer, setEmployer] = useState('')
  const [name, setName] = useState('')
  const [city, setCity] = useState('')
  const [equipment, setEquipment] = useState<string[]>([])
  const [ec, setEc] = useState('')
  const [contract, setContract] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    api.employers('HEALTHCARE_INSTITUTION').then(setEmployers)
    setError(null)
    setEmployer(site?.employer.name ?? '')
    setName(site?.name ?? '')
    setCity(site?.city ?? '')
    setEquipment(site?.equipment ?? [])
    setEc(site?.ec_turnaround_days?.toString() ?? '')
    setContract(site?.contract_turnaround_days?.toString() ?? '')
    setNotes(site?.notes ?? '')
  }, [open, site])

  const save = async () => {
    const existing = employers.find((e) => e.name.toLowerCase() === employer.trim().toLowerCase())
    const body = {
      employer_id: existing?.id ?? null, employer_name: existing ? null : employer.trim(), name: name.trim(),
      city: city.trim() || existing?.city || null, country: 'Srbija', equipment,
      ec_turnaround_days: ec ? Number(ec) : null, contract_turnaround_days: contract ? Number(contract) : null,
      notes: notes.trim() || null,
    }
    try {
      onSaved(site ? await api.updateSite(site.id, body) : await api.createSite(body))
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{site ? 'Izmena centra' : 'Novi centar'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Autocomplete
            freeSolo options={employers.map((e) => e.name)} inputValue={employer} onInputChange={(_, v) => setEmployer(v)}
            renderInput={(p) => <TextField {...p} label="Zdravstvena ustanova" required helperText="Izaberite postojeću ili upišite novu" />}
          />
          <TextField label="Klinika / odeljenje" required value={name} onChange={(e) => setName(e.target.value)} />
          <TextField label="Grad" value={city} onChange={(e) => setCity(e.target.value)} />
          <Autocomplete
            multiple freeSolo options={EQUIPMENT} value={equipment} onChange={(_, v) => setEquipment(v)}
            renderInput={(p) => <TextField {...p} label="Oprema" placeholder="Izaberite ili upišite" />}
          />
          <Stack direction="row" spacing={2}>
            <TextField label="Etički odbor (dana)" type="number" fullWidth value={ec} onChange={(e) => setEc(e.target.value)} />
            <TextField label="Ugovaranje (dana)" type="number" fullWidth value={contract} onChange={(e) => setContract(e.target.value)} />
          </Stack>
          <TextField label="Napomene" multiline minRows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!employer.trim() || !name.trim()}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}

// ------------------------------------------------------------------ site indications (patients per year)
interface IndRow { indication: Indication; patients_per_year: string; source: string }

export function SiteIndicationsDialog({ open, site, editableOrg, onClose, onSaved }: {
  open: boolean; site: SiteProfile; editableOrg: (o: number | null) => boolean; onClose: () => void; onSaved: (s: SiteProfile) => void
}) {
  const [rows, setRows] = useState<IndRow[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setRows(site.indications.filter((i) => editableOrg(i.organization_id)).map((i) => ({
      indication: i.indication, patients_per_year: i.patients_per_year?.toString() ?? '', source: i.source,
    })))
  }, [open, site, editableOrg])

  const save = async () => {
    try {
      onSaved(await api.setSiteIndications(site.id, rows.map((r) => ({
        indication_id: r.indication.id, patients_per_year: r.patients_per_year ? Number(r.patients_per_year) : null, source: r.source,
      }))))
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Indikacije i broj pacijenata godišnje</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <IndicationPicker
            value={null} label="Dodaj indikaciju (MKB-10)" exclude={rows.map((r) => r.indication.id)}
            onChange={(v) => v && setRows([...rows, { indication: v, patients_per_year: '', source: 'SELF_REPORTED' }])}
          />
          {rows.length === 0 && <Typography color="text.secondary">Nema unetih indikacija.</Typography>}
          {rows.map((r, idx) => (
            <Stack key={r.indication.id} direction={{ xs: 'column', sm: 'row' }} spacing={1.5} sx={{ alignItems: { sm: 'center' } }}>
              <Typography sx={{ flex: 1 }}><b>{r.indication.code}</b> {r.indication.name}</Typography>
              <TextField size="small" type="number" label="Pacijenata/god." sx={{ width: 140 }} value={r.patients_per_year}
                onChange={(e) => setRows(rows.map((x, i) => (i === idx ? { ...x, patients_per_year: e.target.value } : x)))} />
              <TextField select size="small" label="Izvor" sx={{ width: 150 }} value={r.source}
                onChange={(e) => setRows(rows.map((x, i) => (i === idx ? { ...x, source: e.target.value } : x)))}>
                <MenuItem value="SELF_REPORTED">Prijavio centar</MenuItem>
                <MenuItem value="VERIFIED">Provereno</MenuItem>
              </TextField>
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

// ------------------------------------------------------------------ staff
export function StaffDialog({ open, siteId, staff, onClose, onSaved }: {
  open: boolean; siteId: number; staff?: Staff; onClose: () => void; onSaved: (s: SiteProfile) => void
}) {
  const [people, setPeople] = useState<PersonSearchItem[]>([])
  const [q, setQ] = useState('')
  const [person, setPerson] = useState<PersonSearchItem | null>(null)
  const [role, setRole] = useState<Role>('PI')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [fte, setFte] = useState('')
  const [backup, setBackup] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    setPerson(null)
    setRole(staff?.role ?? 'PI')
    setStart(staff?.start_date ?? new Date().toISOString().slice(0, 10))
    setEnd(staff?.end_date ?? '')
    setFte(staff?.research_fte?.toString() ?? '')
    setBackup(staff?.is_backup ?? false)
  }, [open, staff])

  useEffect(() => {
    if (!open || staff) return
    const t = setTimeout(() => api.search({ q, limit: 20 }).then((r) => setPeople(r.items)), 250)
    return () => clearTimeout(t)
  }, [q, open, staff])

  const save = async () => {
    const body = { role, start_date: start, end_date: end || null, research_fte: fte ? Number(fte) : null, is_backup: backup }
    try {
      onSaved(staff ? await api.updateStaff(staff.id, body) : await api.addStaff(siteId, { ...body, person_id: person!.id }))
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{staff ? `${personName(staff.person)}: pripadnost centru` : 'Dodaj osobu u tim centra'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          {!staff && (
            <Autocomplete
              options={people} value={person} onChange={(_, v) => setPerson(v)} inputValue={q} onInputChange={(_, v) => setQ(v)}
              filterOptions={(x) => x} getOptionLabel={(p) => `${personName(p)}${p.specialty ? ` · ${p.specialty}` : ''}`}
              isOptionEqualToValue={(a, b) => a.id === b.id}
              renderInput={(p) => <TextField {...p} label="Osoba" required helperText="Osobu prvo dodajte preko „Dodaj osobu” ako ne postoji" />}
            />
          )}
          <TextField select label="Uloga" value={role} onChange={(e) => setRole(e.target.value as Role)}>
            {ROLES.map((r) => <MenuItem key={r} value={r}>{ROLE_LABEL[r]}</MenuItem>)}
          </TextField>
          <Stack direction="row" spacing={2}>
            <TextField label="Od" type="date" required fullWidth value={start} onChange={(e) => setStart(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
            <TextField label="Do" type="date" fullWidth value={end} onChange={(e) => setEnd(e.target.value)} helperText="Prazno = i dalje radi"
              slotProps={{ inputLabel: { shrink: true } }} />
          </Stack>
          <TextField label="Udeo radnog vremena za istraživanje (0–1)" type="number" value={fte} onChange={(e) => setFte(e.target.value)}
            slotProps={{ htmlInput: { min: 0, max: 1, step: 0.1 } }} />
          <FormControlLabel control={<Checkbox checked={backup} onChange={(e) => setBackup(e.target.checked)} />} label="Rezervna osoba (zamena) za ovu ulogu" />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={(!staff && !person) || !start}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
