import {
  Alert, Autocomplete, Box, Button, ButtonBase, Card, CardContent, Checkbox, Chip, Dialog, DialogActions, DialogContent,
  DialogTitle, Drawer, FormControlLabel, FormGroup, IconButton, LinearProgress, Link, MenuItem, Pagination, Paper, Slider,
  Snackbar, Stack, TextField, Tooltip, Typography,
} from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import GroupsIcon from '@mui/icons-material/GroupsOutlined'
import PlaylistAddIcon from '@mui/icons-material/PlaylistAdd'
import TuneIcon from '@mui/icons-material/Tune'
import { useEffect, useMemo, useState } from 'react'
import { Link as RouterLink, useLocation, useNavigate } from 'react-router-dom'
import {
  api, formatMonths, ROLE_LABEL, ROLES, type Indication, type Role, type SearchOptions, type SiteSearchInput,
  type SiteSearchItem, type SiteSearchResult, type WeightKey,
} from '../api'
import { DemoBadge, ErrorBox } from '../components/common'
import AddToShortlistDialog from '../components/AddToShortlistDialog'
import IndicationPicker from '../components/IndicationPicker'

const PAGE = 10
const PHASES = ['I', 'II', 'III', 'IV']
const DEFAULT_WEIGHTS: Record<WeightKey, number> = { patients: 30, experience: 20, performance: 20, capacity: 10, startup: 10, cooperation: 10 }
const WEIGHT_LABELS: Record<WeightKey, string> = {
  patients: 'Pacijenti', experience: 'Iskustvo PI-ja u oblasti i fazi', performance: 'Istorija učinka',
  capacity: 'Kapacitet i stabilnost tima', startup: 'Brz start i zalaganje', cooperation: 'Saradnja i kvalitet podataka',
}
const STORE_KEY = 'tb.findTeam'

export interface Profile {
  indication: Indication | null; phase: string; country: string; city: string; patients_needed: number | null
  required_roles: Role[]; required_equipment: string[]; required_skills: string[]; languages: string[]
  weights: Record<WeightKey, number>
}
const EMPTY: Profile = {
  indication: null, phase: '', country: '', city: '', patients_needed: null, required_roles: ['PI', 'CRC'],
  required_equipment: [], required_skills: [], languages: [], weights: DEFAULT_WEIGHTS,
}

export function toInput(p: Profile, offset = 0): SiteSearchInput {
  return {
    indication_id: p.indication!.id, phase: p.phase || null, country: p.country.trim() || null, city: p.city.trim() || null,
    patients_needed: p.patients_needed, required_roles: p.required_roles, required_equipment: p.required_equipment,
    required_skills: p.required_skills, languages: p.languages, weights: p.weights, limit: PAGE, offset,
  }
}

export function profileFrom(input: SiteSearchInput, indication: Indication | null): Profile {
  return {
    indication, phase: input.phase ?? '', country: input.country ?? '', city: input.city ?? '', patients_needed: input.patients_needed,
    required_roles: input.required_roles, required_equipment: input.required_equipment, required_skills: input.required_skills,
    languages: input.languages, weights: { ...DEFAULT_WEIGHTS, ...(input.weights ?? {}) },
  }
}

function loadProfile(): Profile {
  try { return { ...EMPTY, ...JSON.parse(localStorage.getItem(STORE_KEY) ?? '{}') } } catch { return EMPTY }
}
function saveProfile(p: Profile) {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(p)) } catch { /* storage unavailable */ }
}

export default function FindTeamPage() {
  const location = useLocation()
  const incoming = (location.state as { profile?: Profile } | null)?.profile
  const [profile, setProfile] = useState<Profile>(() => incoming ?? loadProfile())
  const [options, setOptions] = useState<SearchOptions | null>(null)
  const [skills, setSkills] = useState<string[]>([])
  const [result, setResult] = useState<SiteSearchResult | null>(null)
  const [ran, setRan] = useState<Profile | null>(null)
  const [offset, setOffset] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [weightsOpen, setWeightsOpen] = useState(false)
  const [breakdown, setBreakdown] = useState<SiteSearchItem | null>(null)
  const [adding, setAdding] = useState<SiteSearchItem | null>(null)
  const [added, setAdded] = useState<{ id: number; name: string } | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    api.searchOptions().then(setOptions).catch(() => {})
    api.skills().then((r) => setSkills(r.map((s) => s.name))).catch(() => {})
  }, [])

  const run = (p: Profile, off = 0) => {
    if (!p.indication) { setError('Izaberite indikaciju (MKB-10).'); return }
    setBusy(true); setError(null)
    saveProfile(p)
    api.searchSites(toInput(p, off))
      .then((r) => { setResult(r); setRan(p); setOffset(off) })
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false))
  }

  useEffect(() => {
    if (incoming?.indication) { run(incoming); navigate('.', { replace: true, state: null }) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const set = (patch: Partial<Profile>) => setProfile((p) => ({ ...p, ...patch }))
  const weightsChanged = useMemo(() => (Object.keys(DEFAULT_WEIGHTS) as WeightKey[]).some((k) => profile.weights[k] !== DEFAULT_WEIGHTS[k]), [profile.weights])

  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: '340px minmax(0, 1fr)' }, gap: 3, alignItems: 'start' }}>
      <Paper variant="outlined" sx={{ p: 2.5, position: { md: 'sticky' }, top: { md: 88 } }}>
        <Stack spacing={2} component="form" onSubmit={(e) => { e.preventDefault(); run(profile) }}>
          <Box>
            <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>Nađi tim za studiju</Typography>
            <Typography variant="body2" color="text.secondary">Opišite studiju. Dobićete centre sa PI-jem i timom, rangirane po skoru.</Typography>
          </Box>
          <IndicationPicker value={profile.indication} onChange={(v) => set({ indication: v })} label="Indikacija (MKB-10) *" />
          <Stack direction="row" spacing={1.5}>
            <TextField select label="Faza" value={profile.phase} onChange={(e) => set({ phase: e.target.value })} sx={{ minWidth: 110 }}>
              <MenuItem value="">Bilo koja</MenuItem>
              {PHASES.map((p) => <MenuItem key={p} value={p}>{p}</MenuItem>)}
            </TextField>
            <TextField
              label="Pacijenata po centru" type="number" value={profile.patients_needed ?? ''} fullWidth
              onChange={(e) => set({ patients_needed: e.target.value ? Math.max(1, Number(e.target.value)) : null })}
              slotProps={{ htmlInput: { min: 1 } }}
            />
          </Stack>
          <Stack direction="row" spacing={1.5}>
            <TextField label="Grad" value={profile.city} onChange={(e) => set({ city: e.target.value })} fullWidth />
            <TextField label="Zemlja" value={profile.country} onChange={(e) => set({ country: e.target.value })} fullWidth />
          </Stack>
          <Box>
            <Typography variant="caption" color="text.secondary">Potrebne uloge u timu</Typography>
            <FormGroup row>
              {ROLES.map((r) => (
                <FormControlLabel
                  key={r} sx={{ mr: 1.5 }}
                  control={<Checkbox size="small" checked={profile.required_roles.includes(r)} disabled={r === 'PI'}
                    onChange={(e) => set({ required_roles: e.target.checked ? [...profile.required_roles, r] : profile.required_roles.filter((x) => x !== r) })} />}
                  label={<Typography variant="body2">{ROLE_LABEL[r]}</Typography>}
                />
              ))}
            </FormGroup>
          </Box>
          <Autocomplete
            multiple freeSolo options={options?.equipment ?? []} value={profile.required_equipment}
            onChange={(_, v) => set({ required_equipment: v })}
            renderInput={(p) => <TextField {...p} label="Obavezna oprema" helperText="Centar bez ove opreme se ne prikazuje" />}
          />
          <Autocomplete
            multiple freeSolo options={skills} value={profile.required_skills}
            onChange={(_, v) => set({ required_skills: v })}
            renderInput={(p) => <TextField {...p} label="Veštine tima" placeholder={profile.required_skills.length ? '' : 'npr. Medidata Rave'} />}
          />
          <Autocomplete
            multiple freeSolo options={['en', 'sr', 'de', 'fr', 'hu', 'ru']} value={profile.languages}
            onChange={(_, v) => set({ languages: v.map((x) => x.toLowerCase()) })}
            renderInput={(p) => <TextField {...p} label="Jezik PI-ja" />}
          />
          <Button variant="outlined" startIcon={<TuneIcon />} onClick={() => setWeightsOpen(true)}>
            Težine skora{weightsChanged ? ' (izmenjene)' : ''}
          </Button>
          <Stack direction="row" spacing={1}>
            <Button type="submit" variant="contained" fullWidth disabled={busy || !profile.indication}>Traži</Button>
            <Button onClick={() => { setProfile(EMPTY); setResult(null); setRan(null) }}>Poništi</Button>
          </Stack>
        </Stack>
      </Paper>

      <Box sx={{ minWidth: 0 }}>
        <ErrorBox error={error} />
        {busy && <LinearProgress sx={{ mb: 1 }} />}
        {!result && !busy && (
          <Paper variant="outlined" sx={{ p: 4, textAlign: 'center', color: 'text.secondary' }}>
            <GroupsIcon sx={{ fontSize: 48 }} />
            <Typography>Izaberite indikaciju i kliknite „Traži”.</Typography>
            <Typography variant="body2">Na primer C34 (rak pluća) ili C50 (rak dojke).</Typography>
          </Paper>
        )}
        {result && ran && (
          <>
            <Typography color="text.secondary" sx={{ mb: 1 }}>
              <b>{result.total}</b> {result.total === 1 ? 'centar' : 'centara'} za {ran.indication?.code} {ran.indication?.name}
            </Typography>
            {result.excluded.length > 0 && (
              <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                Izostavljeno: {result.excluded.map((x) => `${x.label} (${x.count})`).join(', ')}
              </Typography>
            )}
            {result.total === 0 && (
              <Alert severity="info">Nijedan centar ne prolazi obavezne uslove. Probajte drugu indikaciju iz iste oblasti, bez grada ili bez opreme.</Alert>
            )}
            <Stack spacing={1.5}>
              {result.items.map((item) => (
                <SiteCard key={item.site.id} item={item} onScore={() => setBreakdown(item)} actions={
                  <Button size="small" startIcon={<PlaylistAddIcon />} onClick={() => setAdding(item)}>Uži izbor</Button>
                } />
              ))}
            </Stack>
            {result.total > PAGE && (
              <Pagination
                sx={{ mt: 3, display: 'flex', justifyContent: 'center' }}
                count={Math.ceil(result.total / PAGE)} page={Math.floor(offset / PAGE) + 1}
                onChange={(_, pg) => { run(ran, (pg - 1) * PAGE); window.scrollTo({ top: 0 }) }}
              />
            )}
          </>
        )}
      </Box>

      <WeightsDrawer
        open={weightsOpen} weights={profile.weights} onClose={() => setWeightsOpen(false)}
        onChange={(w) => set({ weights: w })}
        onApply={(w) => { const next = { ...profile, weights: w }; setProfile(next); setWeightsOpen(false); if (next.indication) run(next) }}
      />
      <BreakdownDialog item={breakdown} onClose={() => setBreakdown(null)} />
      <AddToShortlistDialog
        item={adding} profile={ran?.indication ? toInput(ran) : null}
        defaultName={ran?.indication ? `${ran.indication.code}${ran.phase ? ` faza ${ran.phase}` : ''} – ${new Date().toLocaleDateString('sr-RS')}` : ''}
        onClose={() => setAdding(null)}
        onAdded={(id, name) => { setAdding(null); setAdded({ id, name }) }}
      />
      <Snackbar
        open={!!added} autoHideDuration={5000} onClose={() => setAdded(null)}
        message={added ? `Dodato u „${added.name}”` : ''}
        action={<Button color="inherit" size="small" onClick={() => added && navigate(`/shortlists/${added.id}`)}>Otvori</Button>}
      />
    </Box>
  )
}

// ---------------------------------------------------------------- result card
export function ScoreButton({ score, onClick }: { score: number; onClick: () => void }) {
  const color = score >= 75 ? 'success.main' : score >= 50 ? 'warning.main' : 'error.main'
  return (
    <Tooltip title="Prikaži razbijen skor">
      <ButtonBase onClick={onClick} sx={{ borderRadius: '50%', flexShrink: 0 }}>
        <Box sx={{ width: 64, height: 64, borderRadius: '50%', border: 4, borderColor: color, display: 'flex', flexDirection: 'column',
          alignItems: 'center', justifyContent: 'center' }}>
          <Typography sx={{ fontWeight: 800, fontSize: 20, lineHeight: 1 }}>{Math.round(score)}</Typography>
          <Typography variant="caption" sx={{ lineHeight: 1, color: 'text.secondary' }}>skor</Typography>
        </Box>
      </ButtonBase>
    </Tooltip>
  )
}

export function SiteCard({ item, onScore, actions }: { item: SiteSearchItem; onScore: () => void; actions?: React.ReactNode }) {
  const pi = item.pi
  const team = item.team.filter((m) => !(m.role === 'PI' && m.person_id === pi.id))
  return (
    <Card>
      <CardContent sx={{ '&:last-child': { pb: 2 } }}>
        <Stack direction="row" spacing={2} sx={{ alignItems: 'flex-start' }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Link component={RouterLink} to={`/sites/${item.site.id}`} underline="hover" sx={{ fontWeight: 700, fontSize: 17, wordBreak: 'break-word' }}>
              {item.site.name}
            </Link>
            <Typography variant="body2" color="text.secondary" sx={{ wordBreak: 'break-word' }}>
              {item.employer.name}{item.site.city ? ` · ${item.site.city}` : ''}
            </Typography>
          </Box>
          <ScoreButton score={item.score} onClick={onScore} />
        </Stack>

        <Box sx={{ mt: 1.5 }}>
          <Typography variant="body2" component="div" sx={{ wordBreak: 'break-word' }}>
            <Chip size="small" color="primary" label="PI" sx={{ height: 20, mr: 0.75, fontWeight: 700 }} />
            <Link component={RouterLink} to={`/people/${pi.id}`} underline="hover" sx={{ fontWeight: 600 }}>{pi.name}</Link>
            {pi.specialty ? `, ${pi.specialty}` : ''} <DemoBadge source={pi.data_source} />
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {pi.studies_in_indication} studija u indikaciji · {pi.studies_in_area} u oblasti · {pi.active_studies} aktivnih
            {item.patients_per_year != null && ` · ${item.patients_per_year} pacijenata godišnje`}
          </Typography>
        </Box>

        {team.length > 0 && (
          <Stack direction="row" sx={{ mt: 1, flexWrap: 'wrap', gap: 0.75 }}>
            {team.map((m) => (
              <Chip
                key={`${m.role}-${m.person_id}`} size="small" variant="outlined" component={RouterLink} to={`/people/${m.person_id}`} clickable
                label={`${ROLE_LABEL[m.role]}${m.is_backup ? ' (zamena)' : ''}: ${m.name}, ${formatMonths(m.tenure_months)}`}
                sx={{ maxWidth: '100%' }}
              />
            ))}
          </Stack>
        )}

        <Stack direction="row" sx={{ mt: 1, flexWrap: 'wrap', gap: 0.75 }}>
          {item.badges.map((b, i) => (
            <Chip key={`${b.code}-${i}`} size="small" label={b.label} color={b.tone === 'default' ? 'default' : b.tone}
              variant={b.tone === 'success' || b.tone === 'info' ? 'outlined' : 'filled'} sx={{ height: 22, maxWidth: '100%' }} />
          ))}
        </Stack>
        {item.missing_parts.length > 0 && (
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.75 }}>
            Nema podataka za: {item.missing_parts.map((k) => WEIGHT_LABELS[k].toLowerCase()).join(', ')} (skor računat iz ostalih delova)
          </Typography>
        )}
        <Stack direction="row" spacing={1} sx={{ mt: 1, flexWrap: 'wrap' }}>
          <Button size="small" component={RouterLink} to={`/sites/${item.site.id}`}>Profil centra</Button>
          <Button size="small" component={RouterLink} to={`/people/${pi.id}`}>Profil PI-ja</Button>
          {actions}
        </Stack>
      </CardContent>
    </Card>
  )
}

// ---------------------------------------------------------------- breakdown
export function BreakdownDialog({ item, onClose }: { item: SiteSearchItem | null; onClose: () => void }) {
  return (
    <Dialog open={!!item} onClose={onClose} fullWidth maxWidth="sm">
      {item && (
        <>
          <DialogTitle sx={{ pr: 6 }}>
            Skor {Math.round(item.score)} / 100
            <Typography variant="body2" color="text.secondary">{item.site.name}, {item.employer.name}</Typography>
            <IconButton onClick={onClose} sx={{ position: 'absolute', right: 8, top: 8 }}><CloseIcon /></IconButton>
          </DialogTitle>
          <DialogContent dividers>
            <Stack spacing={2}>
              {item.parts.map((p) => (
                <Box key={p.key}>
                  <Stack direction="row" sx={{ justifyContent: 'space-between', gap: 1 }}>
                    <Typography variant="body2" sx={{ fontWeight: 600 }}>{p.label}</Typography>
                    <Typography variant="body2" sx={{ whiteSpace: 'nowrap' }}>
                      {p.points == null ? <i>nema podataka</i> : <><b>{p.points.toFixed(1)}</b> poena</>}
                    </Typography>
                  </Stack>
                  <LinearProgress variant="determinate" value={(p.score ?? 0) * 100} color={p.has_data ? 'primary' : 'inherit'}
                    sx={{ height: 8, borderRadius: 4, my: 0.5, opacity: p.has_data ? 1 : 0.3 }} />
                  <Typography variant="caption" color="text.secondary">
                    Težina {p.weight}{p.has_data ? ` · ocena dela ${Math.round((p.score ?? 0) * 100)}/100` : ''}. {p.detail}
                  </Typography>
                </Box>
              ))}
              {item.missing_parts.length > 0 && (
                <Alert severity="info">
                  Delovi bez podataka se ne računaju kao nula: izostavljeni su, a težine ostalih delova su srazmerno uvećane.
                </Alert>
              )}
            </Stack>
          </DialogContent>
          <DialogActions><Button onClick={onClose}>Zatvori</Button></DialogActions>
        </>
      )}
    </Dialog>
  )
}

// ---------------------------------------------------------------- weights
function WeightsDrawer({ open, weights, onClose, onChange, onApply }: {
  open: boolean; weights: Record<WeightKey, number>; onClose: () => void
  onChange: (w: Record<WeightKey, number>) => void; onApply: (w: Record<WeightKey, number>) => void
}) {
  const total = Object.values(weights).reduce((a, b) => a + b, 0)
  return (
    <Drawer anchor="right" open={open} onClose={onClose} slotProps={{ paper: { sx: { width: { xs: '100%', sm: 380 }, p: 3 } } }}>
      <Stack spacing={2.5}>
        <Stack direction="row" sx={{ alignItems: 'center', justifyContent: 'space-between' }}>
          <Typography variant="h6">Težine skora</Typography>
          <IconButton onClick={onClose}><CloseIcon /></IconButton>
        </Stack>
        <Typography variant="body2" color="text.secondary">
          Važnost svakog dela skora. Zbir ne mora biti 100: računa se udeo svakog dela u zbiru ({total}).
        </Typography>
        {(Object.keys(DEFAULT_WEIGHTS) as WeightKey[]).map((k) => (
          <Box key={k} sx={{ px: 1 }}>
            <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
              <Typography variant="body2">{WEIGHT_LABELS[k]}</Typography>
              <Typography variant="body2" sx={{ fontWeight: 700 }}>{weights[k]}{total > 0 ? ` (${Math.round((100 * weights[k]) / total)}%)` : ''}</Typography>
            </Stack>
            <Slider min={0} max={50} step={5} value={weights[k]} onChange={(_, v) => onChange({ ...weights, [k]: v as number })} />
          </Box>
        ))}
        <Stack direction="row" spacing={1}>
          <Button variant="contained" fullWidth onClick={() => onApply(weights)}>Primeni</Button>
          <Button onClick={() => onChange(DEFAULT_WEIGHTS)} sx={{ whiteSpace: "nowrap", flexShrink: 0 }}>Podrazumevano</Button>
        </Stack>
      </Stack>
    </Drawer>
  )
}
