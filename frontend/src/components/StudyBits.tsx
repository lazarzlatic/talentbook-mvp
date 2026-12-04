import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField, Tooltip, Typography,
} from '@mui/material'
import { useEffect, useState } from 'react'
import {
  COMPLIANCE_LABEL, DIMENSION_LABEL, SEVERITY_LABEL, STATUS_LABEL, formatDate, studyApi, type Compliance, type DimensionSummary, type Study,
} from '../api'

/** Public ALIMS rows: an agenda means "request submitted", not approval. */
export function StatusChip({ status, source }: { status: string; source?: string }) {
  const label = source === 'PUBLIC_ALIMS' ? 'Zahtev podnet ALIMS-u' : STATUS_LABEL[status] ?? status
  const color = ['ENROLLING', 'ACTIVATED'].includes(status) ? 'success'
    : ['START_UP', 'SELECTED'].includes(status) ? 'info'
      : ['NOT_SELECTED', 'HALTED'].includes(status) ? 'warning'
        : 'default'
  return <Chip size="small" color={color} variant={status === 'CLOSED' ? 'outlined' : 'filled'} label={label} sx={{ height: 22 }} />
}

export function SourceBadge({ study }: { study: Pick<Study, 'data_source' | 'is_confidential' | 'masked'> }) {
  const map: Record<string, { label: string; tip: string; sx: object }> = {
    PUBLIC_ALIMS: { label: 'ALIMS', tip: 'Javni podatak: dnevni red Komisije za klinička ispitivanja ALIMS-a', sx: { bgcolor: '#e8f1fd', color: '#1f5fbf' } },
    PUBLIC_CTGOV: { label: 'ClinicalTrials.gov', tip: 'Javni podatak sa ClinicalTrials.gov', sx: { bgcolor: '#e8f6f0', color: '#0d8a6a' } },
    DEMO: { label: 'DEMO', tip: 'Izmišljeni podaci za demonstraciju', sx: { bgcolor: '#fff4e5', color: '#b26a00' } },
    CRO: { label: 'Naša studija', tip: 'Uneo vaš CRO', sx: { bgcolor: '#f1f1f1', color: '#333' } },
  }
  const m = map[study.data_source] ?? map.CRO
  return (
    <Stack direction="row" spacing={0.5} component="span" sx={{ display: 'inline-flex' }}>
      <Tooltip title={m.tip}><Chip size="small" label={m.label} sx={{ height: 20, fontSize: 11, fontWeight: 700, ...m.sx }} /></Tooltip>
      {study.is_confidential && (
        <Tooltip title={study.masked ? 'Poverljiva studija: vidite samo oblast, fazu i godinu' : 'Poverljiva: drugi korisnici vide samo oblast, fazu i godinu'}>
          <Chip size="small" color="secondary" variant="outlined" label="Poverljivo" sx={{ height: 20, fontSize: 11 }} />
        </Tooltip>
      )}
    </Stack>
  )
}

export function StudyMeta({ study }: { study: Study }) {
  return (
    <Typography variant="body2" color="text.secondary">
      {[study.phase_label && `faza ${study.phase_label}`, study.indication ? `${study.indication.code} ${study.indication.name}` : study.therapeutic_area?.name,
        study.sponsor_name, study.year].filter(Boolean).join(' · ')}
    </Typography>
  )
}

/** FR-06: an average is shown only from 3 ratings up. */
export function RatingSummary({ summary }: { summary: DimensionSummary[] }) {
  const rated = summary.filter((d) => d.count > 0)
  if (rated.length === 0) return <Typography color="text.secondary">Još nema ocena.</Typography>
  return (
    <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.75 }}>
      {rated.map((d) => (
        <Tooltip key={d.dimension} title={d.average === null ? `Prosek se prikazuje od 3 ocene (sada ${d.count})` : `${d.count} ocena`}>
          <Chip size="small" variant="outlined"
            color={d.average === null ? 'default' : d.average >= 4 ? 'success' : d.average >= 3 ? 'info' : 'warning'}
            label={<>{DIMENSION_LABEL[d.dimension]}: <b>{d.average === null ? `${d.count}/3` : d.average.toFixed(1)}</b></>} />
        </Tooltip>
      ))}
    </Stack>
  )
}

export function ComplianceList({ flags, onAdd }: { flags: Compliance[]; onAdd?: () => void }) {
  return (
    <Box>
      {flags.length === 0 && <Typography color="text.secondary">Nema zabeleženih nalaza.</Typography>}
      <Stack spacing={1}>
        {flags.map((f) => (
          <Stack key={f.id} direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
            <Chip size="small" color={f.active ? (f.type === 'DEBARMENT' || f.severity === 'CRITICAL' ? 'error' : 'warning') : 'default'}
              variant={f.active ? 'filled' : 'outlined'} label={COMPLIANCE_LABEL[f.type]} sx={{ height: 22 }} />
            {f.severity && <Typography variant="body2">{SEVERITY_LABEL[f.severity]}</Typography>}
            <Typography variant="body2" color="text.secondary">
              {formatDate(f.found_on)}{f.resolved_on ? ` – rešeno ${formatDate(f.resolved_on)}` : ' · aktivno'}
            </Typography>
            {f.note && <Typography variant="body2">{f.note}</Typography>}
          </Stack>
        ))}
      </Stack>
      {onAdd && <Button size="small" sx={{ mt: 1 }} onClick={onAdd}>Dodaj nalaz</Button>}
    </Box>
  )
}

export function ComplianceDialog({ open, target, onClose, onSaved }: {
  open: boolean; target: { site_id?: number; person_id?: number }; onClose: () => void; onSaved: () => void
}) {
  const [type, setType] = useState('AUDIT_FINDING')
  const [severity, setSeverity] = useState('MAJOR')
  const [found, setFound] = useState('')
  const [resolved, setResolved] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null); setType(target.person_id ? 'DEBARMENT' : 'AUDIT_FINDING'); setSeverity('MAJOR')
    setFound(new Date().toISOString().slice(0, 10)); setResolved(''); setNote('')
  }, [open, target.person_id])

  const save = async () => {
    try {
      await studyApi.addFlag({ ...target, type, severity, found_on: found, resolved_on: resolved || null, note: note || null })
      onSaved()
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>Nalaz usklađenosti</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField select label="Vrsta" value={type} onChange={(e) => setType(e.target.value)}>
            {Object.entries(COMPLIANCE_LABEL).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <TextField select label="Težina" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            {Object.entries(SEVERITY_LABEL).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <Stack direction="row" spacing={2}>
            <TextField label="Utvrđeno" type="date" fullWidth value={found} onChange={(e) => setFound(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
            <TextField label="Rešeno" type="date" fullWidth value={resolved} onChange={(e) => setResolved(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
          </Stack>
          <TextField label="Napomena" multiline minRows={2} value={note} onChange={(e) => setNote(e.target.value)} slotProps={{ htmlInput: { maxLength: 500 } }} />
          {type === 'DEBARMENT' && <Alert severity="warning">Aktivna lista zabrana isključuje osobu iz pretrage.</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Otkaži</Button>
        <Button variant="contained" onClick={save} disabled={!found}>Sačuvaj</Button>
      </DialogActions>
    </Dialog>
  )
}
