import {
  Box, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, IconButton, Link, Stack, Typography,
} from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import BusinessIcon from '@mui/icons-material/Business'
import DeleteIcon from '@mui/icons-material/DeleteOutlined'
import EditIcon from '@mui/icons-material/EditOutlined'
import SchoolIcon from '@mui/icons-material/School'
import { useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { api, formatMonths, formatPeriod, type Education, type Employment, type PersonProfile } from '../api'
import EducationDialog from '../components/EducationDialog'
import EmploymentDialog from '../components/EmploymentDialog'
import PersonFormDialog from '../components/PersonFormDialog'
import SkillsDialog from '../components/SkillsDialog'
import { ErrorBox, Loading, PersonAvatar, SkillChip } from '../components/common'

type Modal =
  | { kind: 'person' } | { kind: 'skills' } | { kind: 'delete' }
  | { kind: 'employment'; item?: Employment } | { kind: 'education'; item?: Education }

export default function PersonPage() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const [p, setP] = useState<PersonProfile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [modal, setModal] = useState<Modal | null>(null)

  useEffect(() => {
    setP(null)
    api.person(id).then(setP).catch((e) => setError(e.message))
  }, [id])

  if (error) return <ErrorBox error={error} />
  if (!p) return <Loading />

  const saved = (np: PersonProfile) => { setP(np); setModal(null) }
  const run = (fn: () => Promise<PersonProfile>) => fn().then(setP).catch((e) => setError(e.message))

  // LinkedIn-style: roles at the same employer are grouped under it
  const groups: { employer: Employment['employer']; roles: Employment[] }[] = []
  for (const e of p.employments) {
    const g = groups.find((x) => x.employer.id === e.employer.id)
    if (g) g.roles.push(e)
    else groups.push({ employer: e.employer, roles: [e] })
  }

  const byCategory = p.skills.reduce<Record<string, typeof p.skills>>((acc, s) => {
    const k = s.category ?? 'Other'
    ;(acc[k] ??= []).push(s)
    return acc
  }, {})

  return (
    <Stack spacing={2} sx={{ maxWidth: 860, mx: 'auto' }}>
      <Card>
        <Box sx={{ height: 90, background: 'linear-gradient(120deg, #1f5fbf 0%, #5aa0e6 100%)' }} />
        <CardContent sx={{ pt: 0 }}>
          <Stack direction="row" sx={{ alignItems: 'flex-end', mt: -5 }}>
            <Box sx={{ border: '4px solid white', borderRadius: '50%' }}>
              <PersonAvatar first={p.first_name} last={p.last_name} size={96} />
            </Box>
            <Box sx={{ flex: 1 }} />
            <IconButton onClick={() => setModal({ kind: 'person' })}><EditIcon /></IconButton>
            <IconButton onClick={() => setModal({ kind: 'delete' })}><DeleteIcon /></IconButton>
          </Stack>
          <Typography variant="h5" sx={{ fontWeight: 700, mt: 1 }}>{p.first_name} {p.last_name}</Typography>
          {p.headline && <Typography>{p.headline}</Typography>}
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            {[p.location, p.email, `${formatMonths(p.total_experience_months)} total experience`].filter(Boolean).join(' · ')}
          </Typography>
          {p.summary && <Typography sx={{ mt: 2, whiteSpace: 'pre-line' }}>{p.summary}</Typography>}
        </CardContent>
      </Card>

      <Section title="Experience" onAdd={() => setModal({ kind: 'employment' })}>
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
                  <Typography variant="body2" color="text.secondary">
                    {[g.employer.industry, formatMonths(tenure)].filter(Boolean).join(' · ')}
                  </Typography>
                  {g.roles.map((r) => (
                    <Stack key={r.id} direction="row" sx={{ mt: 1.5, pl: 1.5, borderLeft: '2px solid #e1e5ea' }}>
                      <Box sx={{ flex: 1 }}>
                        <Typography component="div" sx={{ fontWeight: 500 }}>
                          {r.title} {r.end_date === null && <Chip size="small" color="success" label="Current" sx={{ ml: 1, height: 20 }} />}
                        </Typography>
                        <Typography variant="body2" color="text.secondary">
                          {formatPeriod(r.start_date, r.end_date)} · {formatMonths(r.months)}
                        </Typography>
                        {r.description && <Typography variant="body2" sx={{ mt: 0.5 }}>{r.description}</Typography>}
                      </Box>
                      <Box>
                        <IconButton size="small" onClick={() => setModal({ kind: 'employment', item: r })}><EditIcon fontSize="small" /></IconButton>
                        <IconButton size="small" onClick={() => run(() => api.deleteEmployment(r.id))}><DeleteIcon fontSize="small" /></IconButton>
                      </Box>
                    </Stack>
                  ))}
                </Box>
              </Stack>
            </Box>
          )
        })}
      </Section>

      <Section title="Education" onAdd={() => setModal({ kind: 'education' })}>
        {p.educations.length === 0 && <Empty />}
        {p.educations.map((ed, i) => (
          <Box key={ed.id}>
            {i > 0 && <Divider sx={{ my: 2 }} />}
            <Stack direction="row" spacing={2}>
              <IconBox><SchoolIcon /></IconBox>
              <Box sx={{ flex: 1 }}>
                <Typography sx={{ fontWeight: 700 }}>{ed.school.name}</Typography>
                <Typography variant="body2">{[ed.degree, ed.field_of_study].filter(Boolean).join(', ')}</Typography>
                {(ed.start_year || ed.end_year) && (
                  <Typography variant="body2" color="text.secondary">{ed.start_year ?? '?'} – {ed.end_year ?? 'present'}</Typography>
                )}
              </Box>
              <Box>
                <IconButton size="small" onClick={() => setModal({ kind: 'education', item: ed })}><EditIcon fontSize="small" /></IconButton>
                <IconButton size="small" onClick={() => run(() => api.deleteEducation(ed.id))}><DeleteIcon fontSize="small" /></IconButton>
              </Box>
            </Stack>
          </Box>
        ))}
      </Section>

      <Section title="Skills" onAdd={() => setModal({ kind: 'skills' })} addIcon={<EditIcon />}>
        {p.skills.length === 0 && <Empty />}
        <Stack spacing={1.5}>
          {Object.entries(byCategory).map(([cat, list]) => (
            <Box key={cat}>
              <Typography variant="caption" color="text.secondary" sx={{ textTransform: 'uppercase', letterSpacing: 0.5 }}>{cat}</Typography>
              <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.75, mt: 0.5 }}>
                {list.map((s) => (
                  <SkillChip key={s.skill_id} name={s.name} level={s.level} onClick={() => navigate(`/?skills=${encodeURIComponent(s.name)}`)} />
                ))}
              </Stack>
            </Box>
          ))}
        </Stack>
      </Section>

      <PersonFormDialog open={modal?.kind === 'person'} person={p} onClose={() => setModal(null)} onSaved={saved} />
      <SkillsDialog open={modal?.kind === 'skills'} person={p} onClose={() => setModal(null)} onSaved={saved} />
      <EmploymentDialog
        open={modal?.kind === 'employment'} personId={p.id}
        employment={modal?.kind === 'employment' ? modal.item : undefined}
        onClose={() => setModal(null)} onSaved={saved}
      />
      <EducationDialog
        open={modal?.kind === 'education'} personId={p.id}
        education={modal?.kind === 'education' ? modal.item : undefined}
        onClose={() => setModal(null)} onSaved={saved}
      />
      <Dialog open={modal?.kind === 'delete'} onClose={() => setModal(null)}>
        <DialogTitle>Delete {p.first_name} {p.last_name}?</DialogTitle>
        <DialogContent>The profile, its experience, education and skills will be removed.</DialogContent>
        <DialogActions>
          <Button onClick={() => setModal(null)}>Cancel</Button>
          <Button color="error" variant="contained" onClick={() => api.deletePerson(p.id).then(() => navigate('/'))}>Delete</Button>
        </DialogActions>
      </Dialog>
    </Stack>
  )
}

function Section({ title, onAdd, addIcon, children }: { title: string; onAdd: () => void; addIcon?: React.ReactNode; children: React.ReactNode }) {
  return (
    <Card>
      <CardContent>
        <Stack direction="row" sx={{ alignItems: 'center', mb: 1.5 }}>
          <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>{title}</Typography>
          <IconButton onClick={onAdd}>{addIcon ?? <AddIcon />}</IconButton>
        </Stack>
        {children}
      </CardContent>
    </Card>
  )
}

function IconBox({ children }: { children: React.ReactNode }) {
  return (
    <Box sx={{ width: 48, height: 48, borderRadius: 1.5, bgcolor: '#eef2f7', color: '#5b6b7f', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
      {children}
    </Box>
  )
}

function Empty() {
  return <Typography color="text.secondary">Nothing here yet.</Typography>
}
