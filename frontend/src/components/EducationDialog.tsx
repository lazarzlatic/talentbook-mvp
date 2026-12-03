import { Alert, Autocomplete, Button, Dialog, DialogActions, DialogContent, DialogTitle, Stack, TextField } from '@mui/material'
import { useEffect, useState } from 'react'
import { api, type Education, type PersonProfile, type School } from '../api'

interface Props {
  open: boolean
  personId: number
  education?: Education
  onClose: () => void
  onSaved: (p: PersonProfile) => void
}

export default function EducationDialog({ open, personId, education, onClose, onSaved }: Props) {
  const [schools, setSchools] = useState<School[]>([])
  const [school, setSchool] = useState('')
  const [degree, setDegree] = useState('')
  const [field, setField] = useState('')
  const [startYear, setStartYear] = useState('')
  const [endYear, setEndYear] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    api.schools().then(setSchools)
    setError(null)
    setSchool(education?.school.name ?? '')
    setDegree(education?.degree ?? '')
    setField(education?.field_of_study ?? '')
    setStartYear(education?.start_year?.toString() ?? '')
    setEndYear(education?.end_year?.toString() ?? '')
  }, [open, education])

  const save = async () => {
    const body = {
      school_name: school.trim(),
      degree: degree.trim() || null,
      field_of_study: field.trim() || null,
      start_year: startYear ? Number(startYear) : null,
      end_year: endYear ? Number(endYear) : null,
    }
    try {
      onSaved(education ? await api.updateEducation(education.id, body) : await api.addEducation(personId, body))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{education ? 'Edit education' : 'Add education'}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Autocomplete
            freeSolo
            options={schools.map((s) => s.name)}
            inputValue={school}
            onInputChange={(_, v) => setSchool(v)}
            renderInput={(p) => <TextField {...p} label="School" required />}
          />
          <Stack direction="row" spacing={2}>
            <Autocomplete
              freeSolo fullWidth options={['BSc', 'MSc', 'PhD', 'BA', 'MBA', 'High school', 'Certificate']}
              inputValue={degree} onInputChange={(_, v) => setDegree(v)}
              renderInput={(p) => <TextField {...p} label="Degree" />}
            />
            <TextField label="Field of study" fullWidth value={field} onChange={(e) => setField(e.target.value)} />
          </Stack>
          <Stack direction="row" spacing={2}>
            <TextField label="Start year" type="number" fullWidth value={startYear} onChange={(e) => setStartYear(e.target.value)} />
            <TextField label="End year" type="number" fullWidth value={endYear} onChange={(e) => setEndYear(e.target.value)} />
          </Stack>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={save} disabled={!school.trim()}>Save</Button>
      </DialogActions>
    </Dialog>
  )
}
