import {
  Autocomplete, Box, Button, Card, CardActionArea, Checkbox, Chip, Divider, FormControlLabel, InputAdornment, MenuItem, Pagination,
  Paper, Slider, Stack, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material'
import BusinessIcon from '@mui/icons-material/BusinessOutlined'
import PlaceIcon from '@mui/icons-material/PlaceOutlined'
import SearchIcon from '@mui/icons-material/Search'
import WorkHistoryIcon from '@mui/icons-material/WorkHistoryOutlined'
import { useEffect, useMemo, useState } from 'react'
import { Link as RouterLink, useSearchParams } from 'react-router-dom'
import {
  api, formatMonths, LEVELS, personName, ROLE_LABEL, ROLES, type Area, type EmployerListItem, type Indication, type Role, type School,
  type SearchParams, type SearchResult, type SkillListItem,
} from '../api'
import { AvailabilityChip, DemoBadge, ErrorBox, GcpChip, Loading, PersonAvatar, SkillChip } from '../components/common'
import IndicationPicker from '../components/IndicationPicker'

const PAGE = 10

function fromUrl(sp: URLSearchParams): SearchParams {
  const num = (k: string) => (sp.get(k) ? Number(sp.get(k)) : null)
  return {
    skills: sp.getAll('skills'),
    mode: sp.get('mode') === 'any' ? 'any' : 'all',
    min_level: num('min_level') ?? 1,
    q: sp.get('q') ?? '',
    employer_id: num('employer_id'),
    current_only: sp.get('current_only') === 'true',
    school_id: num('school_id'),
    min_years: num('min_years'),
    location: sp.get('location') ?? '',
    role: (sp.get('role') as Role) ?? '',
    city: sp.get('city') ?? '',
    therapeutic_area_id: num('therapeutic_area_id'),
    indication_id: num('indication_id'),
    gcp_valid: sp.get('gcp_valid') === 'true',
    available_only: sp.get('available_only') === 'true',
    min_tenure_months: num('min_tenure_months'),
    limit: PAGE,
    offset: num('offset') ?? 0,
  }
}

export default function SearchPage() {
  const [sp, setSp] = useSearchParams()
  const params = useMemo(() => fromUrl(sp), [sp])
  const [draft, setDraft] = useState(params) // text inputs are debounced through this
  const [result, setResult] = useState<SearchResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [skills, setSkills] = useState<SkillListItem[]>([])
  const [employers, setEmployers] = useState<EmployerListItem[]>([])
  const [schools, setSchools] = useState<School[]>([])
  const [areas, setAreas] = useState<Area[]>([])
  const [indication, setIndication] = useState<Indication | null>(null)

  useEffect(() => {
    api.skills().then(setSkills)
    api.employers().then(setEmployers)
    api.schools().then(setSchools)
    api.areas().then(setAreas)
  }, [])

  useEffect(() => setDraft(params), [params])

  useEffect(() => {
    let live = true
    setError(null)
    api.search(params).then((r) => live && setResult(r)).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [params])

  const apply = (patch: Partial<SearchParams>) => {
    const next = { ...params, ...patch, offset: patch.offset ?? 0 }
    const qs = new URLSearchParams()
    next.skills.forEach((s) => qs.append('skills', s))
    if (next.mode !== 'all') qs.set('mode', next.mode)
    if (next.min_level > 1) qs.set('min_level', String(next.min_level))
    if (next.q) qs.set('q', next.q)
    if (next.employer_id) qs.set('employer_id', String(next.employer_id))
    if (next.current_only) qs.set('current_only', 'true')
    if (next.school_id) qs.set('school_id', String(next.school_id))
    if (next.min_years) qs.set('min_years', String(next.min_years))
    if (next.location) qs.set('location', next.location)
    if (next.role) qs.set('role', next.role)
    if (next.city) qs.set('city', next.city)
    if (next.therapeutic_area_id) qs.set('therapeutic_area_id', String(next.therapeutic_area_id))
    if (next.indication_id) qs.set('indication_id', String(next.indication_id))
    if (next.gcp_valid) qs.set('gcp_valid', 'true')
    if (next.available_only) qs.set('available_only', 'true')
    if (next.min_tenure_months) qs.set('min_tenure_months', String(next.min_tenure_months))
    if (next.offset) qs.set('offset', String(next.offset))
    setSp(qs, { replace: true })
  }

  // debounce free-text fields
  useEffect(() => {
    if (draft.q === params.q && draft.location === params.location && draft.min_years === params.min_years
      && draft.city === params.city && draft.min_tenure_months === params.min_tenure_months) return
    const t = setTimeout(() => apply({
      q: draft.q, location: draft.location, min_years: draft.min_years, city: draft.city, min_tenure_months: draft.min_tenure_months,
    }), 350)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft.q, draft.location, draft.min_years, draft.city, draft.min_tenure_months])

  const skillNames = skills.map((s) => s.name)
  const skillCount = Object.fromEntries(skills.map((s) => [s.name, s.people_count]))
  const page = Math.floor(params.offset / PAGE) + 1
  const selectedLower = new Set(params.skills.map((s) => s.toLowerCase()))

  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: '320px minmax(0, 1fr)' }, gap: 3, alignItems: 'start' }}>
      <Paper variant="outlined" sx={{ p: 2.5, position: { md: 'sticky' }, top: { md: 88 } }}>
        <Stack spacing={2.5}>
          <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>Pretraga ljudi</Typography>
          <Typography variant="caption" color="text.secondary" sx={{ mt: '4px !important' }}>
            Po ulozi, za zamenu u timu: npr. iskusan CRC u Beogradu, onkologija, Medidata Rave.
          </Typography>
          <Stack direction="row" spacing={1.5}>
            <TextField select label="Uloga u centru" value={params.role} sx={{ minWidth: 140 }}
              onChange={(e) => apply({ role: e.target.value as Role | '' })}>
              <MenuItem value="">Bilo koja</MenuItem>
              {ROLES.map((r) => <MenuItem key={r} value={r}>{ROLE_LABEL[r]}</MenuItem>)}
            </TextField>
            <TextField label="Grad centra" value={draft.city} onChange={(e) => setDraft({ ...draft, city: e.target.value })} fullWidth />
          </Stack>
          <TextField select label="Terapijska oblast" value={params.therapeutic_area_id ?? ''}
            onChange={(e) => apply({ therapeutic_area_id: e.target.value === '' ? null : Number(e.target.value) })}>
            <MenuItem value="">Bilo koja</MenuItem>
            {areas.map((a) => <MenuItem key={a.id} value={a.id}>{a.name}</MenuItem>)}
          </TextField>
          <IndicationPicker
            value={indication && indication.id === params.indication_id ? indication : null}
            onChange={(v) => { setIndication(v); apply({ indication_id: v?.id ?? null }) }}
          />
          {params.indication_id && !(indication && indication.id === params.indication_id) && (
            <Chip size="small" label="Filter po indikaciji je uključen" onDelete={() => apply({ indication_id: null })} />
          )}
          <TextField
            label="Min. meseci u trenutnoj ulozi" type="number" value={draft.min_tenure_months ?? ''}
            onChange={(e) => setDraft({ ...draft, min_tenure_months: e.target.value ? Number(e.target.value) : null })}
            slotProps={{ htmlInput: { min: 0 } }}
          />
          <Box>
            <FormControlLabel
              control={<Checkbox size="small" checked={params.gcp_valid} onChange={(e) => apply({ gcp_valid: e.target.checked })} />}
              label={<Typography variant="body2">Samo sa važećim GCP-om</Typography>}
            />
            <FormControlLabel
              control={<Checkbox size="small" checked={params.available_only} onChange={(e) => apply({ available_only: e.target.checked })} />}
              label={<Typography variant="body2">Samo dostupni za nove studije</Typography>}
            />
          </Box>
          <Divider />
          <Autocomplete
            multiple
            options={skillNames}
            value={params.skills}
            onChange={(_, v) => apply({ skills: v })}
            renderOption={(props, opt) => (
              <li {...props} key={opt}>
                <Box sx={{ flex: 1 }}>{opt}</Box>
                <Typography variant="caption" color="text.secondary">{skillCount[opt]}</Typography>
              </li>
            )}
            renderInput={(p) => <TextField {...p} label="Veštine, procedure, sistemi" placeholder={params.skills.length ? '' : 'npr. Medidata Rave'} />}
          />
          <Box>
            <Typography variant="caption" color="text.secondary">Mora da ima</Typography>
            <ToggleButtonGroup
              fullWidth size="small" exclusive value={params.mode}
              onChange={(_, v) => v && apply({ mode: v })}
            >
              <ToggleButton value="all">Sve</ToggleButton>
              <ToggleButton value="any">Bar jednu</ToggleButton>
            </ToggleButtonGroup>
          </Box>
          <Box sx={{ px: 1 }}>
            <Typography variant="caption" color="text.secondary">
              Minimalni nivo: <b>{LEVELS[draft.min_level]}</b>
            </Typography>
            <Slider
              min={1} max={5} step={1} marks value={draft.min_level}
              onChange={(_, v) => setDraft({ ...draft, min_level: v as number })}
              onChangeCommitted={(_, v) => apply({ min_level: v as number })}
            />
          </Box>
          <TextField
            label="Ključna reč" placeholder="Ime, specijalnost, opis…" value={draft.q}
            onChange={(e) => setDraft({ ...draft, q: e.target.value })}
            slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }}
          />
          <Box>
            <Autocomplete
              options={employers}
              getOptionLabel={(e) => e.name}
              value={employers.find((e) => e.id === params.employer_id) ?? null}
              onChange={(_, v) => apply({ employer_id: v?.id ?? null, current_only: v ? params.current_only : false })}
              renderInput={(p) => <TextField {...p} label="Radio/la u ustanovi" />}
            />
            <FormControlLabel
              disabled={!params.employer_id}
              control={<Checkbox size="small" checked={params.current_only} onChange={(e) => apply({ current_only: e.target.checked })} />}
              label={<Typography variant="body2">Trenutno radi tamo</Typography>}
            />
          </Box>
          <Autocomplete
            options={schools}
            getOptionLabel={(s) => s.name}
            value={schools.find((s) => s.id === params.school_id) ?? null}
            onChange={(_, v) => apply({ school_id: v?.id ?? null })}
            renderInput={(p) => <TextField {...p} label="Škola / fakultet" />}
          />
          <Stack direction="row" spacing={1.5}>
            <TextField
              label="Min. godina iskustva" type="number" value={draft.min_years ?? ''}
              onChange={(e) => setDraft({ ...draft, min_years: e.target.value ? Number(e.target.value) : null })}
              slotProps={{ htmlInput: { min: 0 } }}
            />
            <TextField label="Grad" value={draft.location} onChange={(e) => setDraft({ ...draft, location: e.target.value })} />
          </Stack>
          <Button onClick={() => setSp(new URLSearchParams(), { replace: true })}>Poništi filtere</Button>
        </Stack>
      </Paper>

      <Box>
        <ErrorBox error={error} />
        {!result ? <Loading /> : (
          <>
            <Typography color="text.secondary" sx={{ mb: 1.5 }}>
              Pronađeno: <b>{result.total}</b>
            </Typography>
            <Stack spacing={1.5}>
              {result.items.map((p) => (
                <Card key={p.id}>
                  <CardActionArea component={RouterLink} to={`/people/${p.id}`} sx={{ p: 2 }}>
                    <Stack direction="row" spacing={2}>
                      <PersonAvatar first={p.first_name} last={p.last_name} size={56} />
                      <Box sx={{ flex: 1, minWidth: 0 }}>
                        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                          <Typography variant="h6" sx={{ lineHeight: 1.2 }}>{personName(p)}</Typography>
                          <DemoBadge source={p.data_source} />
                        </Stack>
                        {p.specialty && <Typography variant="body2">{p.specialty}</Typography>}
                        {p.headline && <Typography color="text.secondary" variant="body2">{p.headline}</Typography>}
                        {(p.current_roles.length > 0 || p.areas.length > 0) && (
                          <Stack direction="row" sx={{ mt: 0.75, flexWrap: 'wrap', gap: 0.75 }}>
                            {p.current_roles.map((r) => (
                              <Chip key={`${r.site_id}-${r.role}`} size="small" color="primary" variant="outlined" sx={{ maxWidth: '100%', height: 22 }}
                                label={`${ROLE_LABEL[r.role]}${r.is_backup ? ' (zamena)' : ''} · ${r.site_name}${r.city ? `, ${r.city}` : ''} · ${formatMonths(r.tenure_months)}`} />
                            ))}
                            {p.areas.map((a) => <Chip key={a} size="small" label={a} sx={{ height: 22 }} />)}
                          </Stack>
                        )}
                        <Stack direction="row" sx={{ mt: 0.75, flexWrap: 'wrap', gap: 0.75 }}>
                          <GcpChip valid={p.gcp_valid} expiring={p.gcp_expiring} />
                          <AvailabilityChip status={p.availability} unconfirmed={p.availability_unconfirmed} />
                        </Stack>
                        <Stack direction="row" spacing={2} sx={{ mt: 0.5, color: 'text.secondary', flexWrap: 'wrap' }}>
                          {p.current_employer && (
                            <Meta icon={<BusinessIcon fontSize="inherit" />}>{p.current_title}, {p.current_employer}</Meta>
                          )}
                          {p.location && <Meta icon={<PlaceIcon fontSize="inherit" />}>{p.location}</Meta>}
                          <Meta icon={<WorkHistoryIcon fontSize="inherit" />}>{formatMonths(p.total_experience_months)} iskustva</Meta>
                        </Stack>
                        <Stack direction="row" sx={{ mt: 1.25, flexWrap: 'wrap', gap: 0.75 }}>
                          {p.matched_skills.map((s) => <SkillChip key={s.name} {...s} highlighted />)}
                          {p.top_skills.filter((s) => !selectedLower.has(s.name.toLowerCase())).slice(0, 5).map((s) => <SkillChip key={s.name} {...s} />)}
                        </Stack>
                      </Box>
                    </Stack>
                  </CardActionArea>
                </Card>
              ))}
            </Stack>
            {result.total > PAGE && (
              <Pagination
                sx={{ mt: 3, display: 'flex', justifyContent: 'center' }}
                count={Math.ceil(result.total / PAGE)} page={page}
                onChange={(_, pg) => { apply({ offset: (pg - 1) * PAGE }); window.scrollTo({ top: 0 }) }}
              />
            )}
          </>
        )}
      </Box>
    </Box>
  )
}

function Meta({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <Typography variant="body2" sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5 }}>
      {icon}{children}
    </Typography>
  )
}
