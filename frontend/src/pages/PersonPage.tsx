import {
  Alert, Box, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, IconButton, Link, Stack, Tooltip, Typography,
} from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import BusinessIcon from '@mui/icons-material/Business'
import DeleteIcon from '@mui/icons-material/DeleteOutlined'
import DownloadIcon from '@mui/icons-material/DownloadOutlined'
import EditIcon from '@mui/icons-material/EditOutlined'
import LocalHospitalIcon from '@mui/icons-material/LocalHospitalOutlined'
import SchoolIcon from '@mui/icons-material/School'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import {
  QUAL_LABEL, api, formatDate, formatMonths, formatPeriod, personName, type Education, type Employment, type PersonProfile, type Qualification,
} from '../api'
import { useCanEdit } from '../auth'
import EducationDialog from '../components/EducationDialog'
import EmploymentDialog from '../components/EmploymentDialog'
import { AvailabilityDialog, PersonIndicationsDialog, QualificationDialog } from '../components/PersonDialogs'
import PersonFormDialog from '../components/PersonFormDialog'
import SkillsDialog from '../components/SkillsDialog'
import { ComplianceDialog, ComplianceList, RatingSummary, StatusChip, StudyMeta } from '../components/StudyBits'
import {
  AvailabilityChip, DemoBadge, ErrorBox, GcpChip, Loading, OwnerBadge, PersonAvatar, QualStatusChip, RoleChip, SkillChip,
} from '../components/common'

type Modal =
  | { kind: 'person' } | { kind: 'skills' } | { kind: 'delete' } | { kind: 'availability' } | { kind: 'indications' }
  | { kind: 'flag' } | { kind: 'employment'; item?: Employment } | { kind: 'education'; item?: Education } | { kind: 'qualification'; item?: Qualification }

const CATEGORY_LABEL: Record<string, string> = { procedure: 'Procedure', system: 'Sistemi' }
const LANG: Record<string, string> = { sr: 'srpski', en: 'engleski', de: 'nemački', fr: 'francuski', ru: 'ruski', hu: 'mađarski' }

export default function PersonPage() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const [p, setP] = useState<PersonProfile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [modal, setModal] = useState<Modal | null>(null)
  const canEditRow = useCanEdit()

  useEffect(() => {
    setP(null)
    api.person(id).then(setP).catch((e) => setError(e.message))
  }, [id])

  if (error && !p) return <ErrorBox error={error} />
  if (!p) return <Loading />

  const canEdit = canEditRow(p)
  const saved = (np: PersonProfile) => { setP(np); setModal(null) }
  const run = (fn: () => Promise<PersonProfile>) => fn().then(setP).catch((e) => setError(e.message))

  const groups: { employer: Employment['employer']; roles: Employment[] }[] = []
  for (const e of p.employments) {
    const g = groups.find((x) => x.employer.id === e.employer.id)
    if (g) g.roles.push(e)
    else groups.push({ employer: e.employer, roles: [e] })
  }
  const byCategory = p.skills.reduce<Record<string, typeof p.skills>>((acc, s) => {
    const k = s.category ?? 'other'
    ;(acc[k] ??= []).push(s)
    return acc
  }, {})

  return (
    <Stack spacing={2} sx={{ maxWidth: 900, mx: 'auto' }}>
      <ErrorBox error={error} />
      {p.debarred && <Alert severity="error">Osoba je na aktivnoj listi zabrana: isključena je iz pretrage.</Alert>}
      <Card>
        <Box sx={{ height: 90, background: 'linear-gradient(120deg, #1f5fbf 0%, #5aa0e6 100%)' }} />
        <CardContent sx={{ pt: 0 }}>
          <Stack direction="row" sx={{ alignItems: 'flex-end', mt: -5 }}>
            <Box sx={{ border: '4px solid white', borderRadius: '50%' }}>
              <PersonAvatar first={p.first_name} last={p.last_name} size={96} />
            </Box>
            <Box sx={{ flex: 1 }} />
            <Tooltip title="Izvoz svih podataka o osobi (JSON, GDPR/ZZPL)">
              <IconButton onClick={() => api.exportPerson(p.id).catch((e) => setError(e.message))}><DownloadIcon /></IconButton>
            </Tooltip>
            {canEdit && <IconButton onClick={() => setModal({ kind: 'person' })}><EditIcon /></IconButton>}
            {canEdit && <IconButton onClick={() => setModal({ kind: 'delete' })}><DeleteIcon /></IconButton>}
          </Stack>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mt: 1, flexWrap: 'wrap' }}>
            <Typography variant="h5" sx={{ fontWeight: 700 }}>{personName(p)}</Typography>
            <DemoBadge source={p.data_source} />
            <OwnerBadge organizationId={p.organization_id} />
          </Stack>
          {(p.specialty || p.subspecialty) && <Typography>{[p.specialty, p.subspecialty].filter(Boolean).join(' · ')}</Typography>}
          {p.headline && <Typography color="text.secondary">{p.headline}</Typography>}
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            {[p.location, p.email, p.languages.length ? `jezici: ${p.languages.map((l) => LANG[l] ?? l).join(', ')}` : null,
              `${formatMonths(p.total_experience_months)} radnog iskustva`].filter(Boolean).join(' · ')}
          </Typography>
          <Stack direction="row" sx={{ mt: 1.5, gap: 0.75, flexWrap: 'wrap', alignItems: 'center' }}>
            <GcpChip valid={p.gcp_valid} expiring={p.gcp_expiring} />
            <AvailabilityChip status={p.availability.status} unconfirmed={p.availability.unconfirmed} />
            {p.availability.max_new_studies != null && p.availability.status !== 'NOT_AVAILABLE' && (
              <Chip size="small" variant="outlined" label={`još ${p.availability.max_new_studies} studija`} sx={{ height: 22 }} />
            )}
            {canEdit && <Button size="small" onClick={() => setModal({ kind: 'availability' })}>Dostupnost</Button>}
          </Stack>
          {p.availability.updated_at && (
            <Typography variant="caption" color="text.secondary">Dostupnost potvrđena {formatDate(p.availability.updated_at)}</Typography>
          )}
          {p.summary && <Typography sx={{ mt: 2, whiteSpace: 'pre-line' }}>{p.summary}</Typography>}
        </CardContent>
      </Card>

      <Section title="Centri i uloge">
        {p.site_roles.length === 0 && <Empty />}
        {p.site_roles.map((r, i) => (
          <Box key={r.id}>
            {i > 0 && <Divider sx={{ my: 1.5 }} />}
            <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
              <IconBox><LocalHospitalIcon /></IconBox>
              <Box sx={{ flex: 1 }}>
                <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                  <RoleChip role={r.role} muted={r.end_date !== null} />
                  <Link component={RouterLink} to={`/sites/${r.site.id}`} underline="hover" sx={{ fontWeight: 600 }}>{r.site.name}</Link>
                  {r.is_backup && <Chip size="small" variant="outlined" label="zamena" sx={{ height: 20 }} />}
                </Stack>
                <Typography variant="body2" color="text.secondary">
                  {r.employer.name} · {formatPeriod(r.start_date, r.end_date)} · {formatMonths(r.tenure_months)}
                  {r.research_fte != null && ` · ${Math.round(r.research_fte * 100)}% istraživanje`}
                </Typography>
              </Box>
            </Stack>
          </Box>
        ))}
      </Section>

      <Section title={`Studije${p.active_studies ? ` · ${p.active_studies} aktivnih` : ''}`}>
        {p.studies.length === 0 && <Empty />}
        <Stack spacing={1.25}>
          {p.studies.map((x) => (
            <Stack key={x.id} direction="row" spacing={1.5} sx={{ alignItems: 'flex-start' }}>
              <RoleChip role={x.role} muted={!!x.end_date} />
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Link component={RouterLink} to={`/study-sites/${x.study_site_id}`} underline="hover"
                  sx={{ fontWeight: 600, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                  {x.study.title}
                </Link>
                <StudyMeta study={x.study} />
                <Typography variant="caption" color="text.secondary">{x.site.name}</Typography>
              </Box>
              <StatusChip status={x.status} />
            </Stack>
          ))}
        </Stack>
      </Section>

      <Section title="Ocene saradnje">
        <RatingSummary summary={p.ratings} />
      </Section>

      <Section title="Usklađenost">
        <ComplianceList flags={p.compliance} onAdd={canEdit ? () => setModal({ kind: 'flag' }) : undefined} />
      </Section>

      <Section title="Kvalifikacije" onAdd={canEdit ? () => setModal({ kind: 'qualification' }) : undefined}>
        {p.qualifications.length === 0 && <Empty />}
        {p.qualifications.map((q) => (
          <Stack key={q.id} direction="row" spacing={1.5} sx={{ alignItems: 'center', py: 0.75, flexWrap: 'wrap' }}>
            <Chip size="small" label={QUAL_LABEL[q.type]} sx={{ fontWeight: 700, minWidth: 64 }} />
            <Box sx={{ flex: 1, minWidth: 180 }}>
              <Typography variant="body2" sx={{ fontWeight: 500 }}>{q.name ?? QUAL_LABEL[q.type]}</Typography>
              {q.issuer && <Typography variant="caption" color="text.secondary">{q.issuer}{q.issued_on && `, izdato ${formatDate(q.issued_on)}`}</Typography>}
            </Box>
            <QualStatusChip status={q.status} expires={q.expires_on} />
            {canEdit && (
              <Box>
                <IconButton size="small" onClick={() => setModal({ kind: 'qualification', item: q })}><EditIcon fontSize="small" /></IconButton>
                <IconButton size="small" onClick={() => run(() => api.deleteQualification(p.id, q.id))}><DeleteIcon fontSize="small" /></IconButton>
              </Box>
            )}
          </Stack>
        ))}
      </Section>

      <Section title="Iskustvo po indikacijama (MKB-10)" onAdd={canEdit ? () => setModal({ kind: 'indications' }) : undefined} addIcon={<EditIcon />}>
        {p.indications.length === 0 && <Empty />}
        <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.75 }}>
          {p.indications.map((i) => (
            <Chip key={i.id} variant="outlined"
              label={<><b>{i.indication.code}</b> {i.indication.name}{i.years != null && ` · ${i.years} god.`}</>} />
          ))}
        </Stack>
      </Section>

      <Section title="Veštine, procedure i sistemi" onAdd={canEdit ? () => setModal({ kind: 'skills' }) : undefined} addIcon={<EditIcon />}>
        {p.skills.length === 0 && <Empty />}
        <Stack spacing={1.5}>
          {Object.entries(byCategory).map(([cat, list]) => (
            <Box key={cat}>
              <Typography variant="caption" color="text.secondary" sx={{ textTransform: 'uppercase', letterSpacing: 0.5 }}>{CATEGORY_LABEL[cat] ?? (cat === 'other' ? 'Ostalo' : cat)}</Typography>
              <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.75, mt: 0.5 }}>
                {list.map((s) => <SkillChip key={s.skill_id} name={s.name} level={s.level} onClick={() => navigate(`/people?skills=${encodeURIComponent(s.name)}`)} />)}
              </Stack>
            </Box>
          ))}
        </Stack>
      </Section>

      <Section title="Radno iskustvo" onAdd={canEdit ? () => setModal({ kind: 'employment' }) : undefined}>
        {groups.length === 0 && <Empty />}
        {groups.map((g, gi) => {
          const tenure = g.roles.reduce((s, r) => s + r.months, 0)
          return (
            <Box key={g.employer.id}>
              {gi > 0 && <Divider sx={{ my: 2 }} />}
              <Stack direction="row" spacing={2}>
                <IconBox><BusinessIcon /></IconBox>
                <Box sx={{ flex: 1 }}>
                  <Link component={RouterLink} to={`/employers/${g.employer.id}`} underline="hover" color="inherit">
                    <Typography sx={{ fontWeight: 700 }}>{g.employer.name}</Typography>
                  </Link>
                  <Typography variant="body2" color="text.secondary">{[g.employer.city, formatMonths(tenure)].filter(Boolean).join(' · ')}</Typography>
                  {g.roles.map((r) => (
                    <Stack key={r.id} direction="row" sx={{ mt: 1.5, pl: 1.5, borderLeft: '2px solid #e1e5ea' }}>
                      <Box sx={{ flex: 1 }}>
                        <Typography component="div" sx={{ fontWeight: 500 }}>
                          {r.title} {r.end_date === null && <Chip size="small" color="success" label="Trenutno" sx={{ ml: 1, height: 20 }} />}
                        </Typography>
                        <Typography variant="body2" color="text.secondary">{formatPeriod(r.start_date, r.end_date)} · {formatMonths(r.months)}</Typography>
                        {r.description && <Typography variant="body2" sx={{ mt: 0.5 }}>{r.description}</Typography>}
                      </Box>
                      {canEdit && (
                        <Box>
                          <IconButton size="small" onClick={() => setModal({ kind: 'employment', item: r })}><EditIcon fontSize="small" /></IconButton>
                          <IconButton size="small" onClick={() => run(() => api.deleteEmployment(r.id))}><DeleteIcon fontSize="small" /></IconButton>
                        </Box>
                      )}
                    </Stack>
                  ))}
                </Box>
              </Stack>
            </Box>
          )
        })}
      </Section>

      <Section title="Obrazovanje" onAdd={canEdit ? () => setModal({ kind: 'education' }) : undefined}>
        {p.educations.length === 0 && <Empty />}
        {p.educations.map((ed, i) => (
          <Box key={ed.id}>
            {i > 0 && <Divider sx={{ my: 2 }} />}
            <Stack direction="row" spacing={2}>
              <IconBox><SchoolIcon /></IconBox>
              <Box sx={{ flex: 1 }}>
                <Typography sx={{ fontWeight: 700 }}>{ed.school.name}</Typography>
                <Typography variant="body2">{[ed.degree, ed.field_of_study].filter(Boolean).join(', ')}</Typography>
                {(ed.start_year || ed.end_year) && <Typography variant="body2" color="text.secondary">{ed.start_year ?? '?'} – {ed.end_year ?? 'danas'}</Typography>}
              </Box>
              {canEdit && (
                <Box>
                  <IconButton size="small" onClick={() => setModal({ kind: 'education', item: ed })}><EditIcon fontSize="small" /></IconButton>
                  <IconButton size="small" onClick={() => run(() => api.deleteEducation(ed.id))}><DeleteIcon fontSize="small" /></IconButton>
                </Box>
              )}
            </Stack>
          </Box>
        ))}
      </Section>

      <ComplianceDialog open={modal?.kind === 'flag'} target={{ person_id: p.id }} onClose={() => setModal(null)}
        onSaved={() => { setModal(null); api.person(p.id).then(setP) }} />
      <PersonFormDialog open={modal?.kind === 'person'} person={p} onClose={() => setModal(null)} onSaved={saved} />
      <SkillsDialog open={modal?.kind === 'skills'} person={p} onClose={() => setModal(null)} onSaved={saved} />
      <AvailabilityDialog open={modal?.kind === 'availability'} person={p} onClose={() => setModal(null)} onSaved={saved} />
      <PersonIndicationsDialog open={modal?.kind === 'indications'} person={p} onClose={() => setModal(null)} onSaved={saved} />
      <QualificationDialog open={modal?.kind === 'qualification'} person={p} item={modal?.kind === 'qualification' ? modal.item : undefined}
        onClose={() => setModal(null)} onSaved={saved} />
      <EmploymentDialog open={modal?.kind === 'employment'} personId={p.id} employment={modal?.kind === 'employment' ? modal.item : undefined}
        onClose={() => setModal(null)} onSaved={saved} />
      <EducationDialog open={modal?.kind === 'education'} personId={p.id} education={modal?.kind === 'education' ? modal.item : undefined}
        onClose={() => setModal(null)} onSaved={saved} />
      <Dialog open={modal?.kind === 'delete'} onClose={() => setModal(null)}>
        <DialogTitle>Obrisati {personName(p)}?</DialogTitle>
        <DialogContent>
          Briše se profil i svi podaci o osobi: iskustvo, obrazovanje, veštine, kvalifikacije, pripadnosti centrima, uloge na studijama,
          ocene i nalazi. Zbirne metrike centra na studijama ostaju (ne sadrže ime). Pre brisanja možete preuzeti izvoz (ikonica za preuzimanje).
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setModal(null)}>Otkaži</Button>
          <Button color="error" variant="contained" onClick={() => api.deletePerson(p.id).then(() => navigate('/people'))}>Obriši</Button>
        </DialogActions>
      </Dialog>
    </Stack>
  )
}

function Section({ title, onAdd, addIcon, children }: { title: string; onAdd?: () => void; addIcon?: React.ReactNode; children: React.ReactNode }) {
  return (
    <Card>
      <CardContent>
        <Stack direction="row" sx={{ alignItems: 'center', mb: 1.5 }}>
          <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>{title}</Typography>
          {onAdd && <IconButton onClick={onAdd}>{addIcon ?? <AddIcon />}</IconButton>}
        </Stack>
        {children}
      </CardContent>
    </Card>
  )
}

function IconBox({ children }: { children: React.ReactNode }) {
  return (
    <Box sx={{ width: 44, height: 44, borderRadius: 1.5, bgcolor: '#eef2f7', color: '#5b6b7f', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
      {children}
    </Box>
  )
}

function Empty() {
  return <Typography color="text.secondary">Ništa nije uneto.</Typography>
}
