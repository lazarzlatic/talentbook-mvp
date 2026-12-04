import {
  Alert, Box, Button, Card, CardContent, Chip, IconButton, Link, Stack, Table, TableBody, TableCell, TableHead, TableRow,
  Tooltip, Typography,
} from '@mui/material'
import AddIcon from '@mui/icons-material/Add'
import EditIcon from '@mui/icons-material/EditOutlined'
import { useCallback, useEffect, useState } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { ROLE_LABEL, api, formatMonths, formatPeriod, personName, type SiteProfile, type Staff } from '../api'
import { useAuth, useCanEdit } from '../auth'
import { DemoBadge, ErrorBox, GcpChip, Loading, OwnerBadge, RoleChip } from '../components/common'
import { SiteFormDialog, SiteIndicationsDialog, StaffDialog } from '../components/SiteDialogs'
import { ComplianceDialog, ComplianceList, RatingSummary, SourceBadge, StatusChip, StudyMeta } from '../components/StudyBits'

type Modal = { kind: 'site' } | { kind: 'indications' } | { kind: 'staff'; item?: Staff }

export default function SitePage() {
  const id = Number(useParams().id)
  const [site, setSite] = useState<SiteProfile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [modal, setModal] = useState<Modal | null>(null)
  const [flagOpen, setFlagOpen] = useState(false)
  const [showAll, setShowAll] = useState(false)
  const navigate = useNavigate()
  const canEdit = useCanEdit()
  const { me, orgFilter } = useAuth()
  // whose rows the current user writes: CRO_ADMIN -> own CRO; APP_ADMIN -> selected org or shared (null)
  const myOwner = me?.role === 'APP_ADMIN' ? orgFilter : me?.organization_id ?? null
  const editableOrg = useCallback((o: number | null) => o === myOwner, [myOwner])

  useEffect(() => { api.site(id).then(setSite).catch((e) => setError(e.message)) }, [id])

  if (error && !site) return <ErrorBox error={error} />
  if (!site) return <Loading />
  const saved = (s: SiteProfile) => { setSite(s); setModal(null) }

  return (
    <Stack spacing={2} sx={{ maxWidth: 980, mx: 'auto' }}>
      <ErrorBox error={error} />
      <Card>
        <CardContent>
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
            <Typography variant="h5" sx={{ fontWeight: 700 }}>{site.name}</Typography>
            <DemoBadge source={site.data_source} />
            <OwnerBadge organizationId={site.organization_id} />
            <Box sx={{ flex: 1 }} />
            {canEdit(site) && <IconButton onClick={() => setModal({ kind: 'site' })}><EditIcon /></IconButton>}
          </Stack>
          <Typography>
            <Link component={RouterLink} to={`/employers/${site.employer.id}`} underline="hover">{site.employer.name}</Link>
            {site.city && ` · ${site.city}`}{site.country && `, ${site.country}`}
          </Typography>
          <Stack direction="row" sx={{ mt: 1.5, gap: 0.75, flexWrap: 'wrap' }}>
            {site.equipment.map((e) => <Chip key={e} size="small" variant="outlined" label={e} />)}
            {site.equipment.length === 0 && <Typography variant="body2" color="text.secondary">Oprema nije uneta.</Typography>}
          </Stack>
          {(site.ec_turnaround_days || site.contract_turnaround_days) && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              Rokovi: etički odbor {site.ec_turnaround_days ?? '?'} dana · ugovaranje {site.contract_turnaround_days ?? '?'} dana
            </Typography>
          )}
          {site.notes && <Typography sx={{ mt: 1, whiteSpace: 'pre-line' }}>{site.notes}</Typography>}
          {!canEdit(site) && (
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
              Zajednički centar: osnovne podatke menja administrator aplikacije. Tim i broj pacijenata su podaci vašeg CRO-a.
            </Typography>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <Stack direction="row" sx={{ alignItems: 'center', mb: 1 }}>
            <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>Tim centra</Typography>
            <Button startIcon={<AddIcon />} onClick={() => setModal({ kind: 'staff' })}>Dodaj</Button>
          </Stack>
          {site.missing_roles.length > 0 && (
            <Alert severity={site.missing_roles.includes('PI') || site.missing_roles.includes('CRC') ? 'warning' : 'info'} sx={{ mb: 1.5 }}>
              Nedostaje uloga: {site.missing_roles.map((r) => ROLE_LABEL[r]).join(', ')}
            </Alert>
          )}
          <StaffTable rows={site.staff_current} onEdit={(s) => setModal({ kind: 'staff', item: s })} canEdit={canEdit} />
          {site.staff_past.length > 0 && (
            <>
              <Typography variant="subtitle2" color="text.secondary" sx={{ mt: 2 }}>Ranije u timu</Typography>
              <StaffTable rows={site.staff_past} past onEdit={(s) => setModal({ kind: 'staff', item: s })} canEdit={canEdit} />
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <Stack direction="row" sx={{ alignItems: 'center', mb: 1 }}>
            <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>Indikacije i pacijenti godišnje</Typography>
            <IconButton onClick={() => setModal({ kind: 'indications' })}><EditIcon /></IconButton>
          </Stack>
          {site.indications.length === 0 ? <Typography color="text.secondary">Nema unetih indikacija.</Typography> : (
            <Box sx={{ overflowX: 'auto' }}>
              <Table size="small">
                <TableHead><TableRow><TableCell>MKB-10</TableCell><TableCell>Oblast</TableCell><TableCell align="right">Pacijenata/god.</TableCell><TableCell>Izvor</TableCell></TableRow></TableHead>
                <TableBody>
                  {site.indications.map((i) => (
                    <TableRow key={i.id}>
                      <TableCell><b>{i.indication.code}</b> {i.indication.name}</TableCell>
                      <TableCell>{i.indication.therapeutic_area?.name}</TableCell>
                      <TableCell align="right">{i.patients_per_year ?? '—'}</TableCell>
                      <TableCell>
                        <Stack direction="row" spacing={0.5}>
                          <span>{i.source === 'VERIFIED' ? 'Provereno' : 'Prijavio centar'}</span>
                          <DemoBadge source={i.data_source} />
                        </Stack>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Box>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Studije u centru</Typography>
          {site.experience.length > 0 && (
            <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.75, mb: 1.5 }}>
              {site.experience.map((e) => (
                <Tooltip key={e.area ?? '-'} title={`${e.public_studies} javnih (ALIMS, ClinicalTrials.gov) · ${e.own_studies} vaših`}>
                  <Chip size="small" variant="outlined" label={`${e.area ?? 'Nemapirano'}: ${e.public_studies + e.own_studies}`} />
                </Tooltip>
              ))}
            </Stack>
          )}
          {site.studies.length === 0 ? <Typography color="text.secondary">Centar nema istoriju studija.</Typography> : (
            <Box sx={{ overflowX: 'auto' }}>
              <Table size="small">
                <TableHead><TableRow><TableCell>Studija</TableCell><TableCell>Status</TableCell>
                  <TableCell align="right">Uključeno / plan</TableCell><TableCell align="right">Dana do aktivacije</TableCell></TableRow></TableHead>
                <TableBody>
                  {site.studies.slice(0, showAll ? undefined : 15).map((x) => (
                    <TableRow key={x.id} hover sx={{ cursor: 'pointer' }} onClick={() => navigate(`/study-sites/${x.id}`)}>
                      <TableCell>
                        <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', mb: 0.25 }}><SourceBadge study={x.study} /></Stack>
                        <Typography variant="body2" sx={{ display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{x.study.title}</Typography>
                        <StudyMeta study={x.study} />
                      </TableCell>
                      <TableCell><StatusChip status={x.status} source={x.data_source} /></TableCell>
                      <TableCell align="right">{x.randomized != null ? `${x.randomized} / ${x.target_enrollment ?? '?'}` : '—'}</TableCell>
                      <TableCell align="right">{x.derived.days_to_activation ?? '—'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {site.studies.length > 15 && !showAll && <Button onClick={() => setShowAll(true)}>Prikaži sve ({site.studies.length})</Button>}
            </Box>
          )}
        </CardContent>
      </Card>

      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0,1fr)', md: 'repeat(2, minmax(0,1fr))' }, gap: 2 }}>
        <Card><CardContent>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Saradnja sa centrom</Typography>
          <RatingSummary summary={site.ratings} />
        </CardContent></Card>
        <Card><CardContent>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>Usklađenost</Typography>
          <ComplianceList flags={site.compliance} onAdd={() => setFlagOpen(true)} />
        </CardContent></Card>
      </Box>

      <ComplianceDialog open={flagOpen} target={{ site_id: site.id }} onClose={() => setFlagOpen(false)}
        onSaved={() => { setFlagOpen(false); api.site(id).then(setSite) }} />
      <SiteFormDialog open={modal?.kind === 'site'} site={site} onClose={() => setModal(null)} onSaved={saved} />
      <SiteIndicationsDialog open={modal?.kind === 'indications'} site={site} editableOrg={editableOrg} onClose={() => setModal(null)} onSaved={saved} />
      <StaffDialog open={modal?.kind === 'staff'} siteId={site.id} staff={modal?.kind === 'staff' ? modal.item : undefined}
        onClose={() => setModal(null)} onSaved={saved} />
    </Stack>
  )
}

function StaffTable({ rows, past, onEdit, canEdit }: { rows: Staff[]; past?: boolean; onEdit: (s: Staff) => void; canEdit: (r: Staff) => boolean }) {
  if (rows.length === 0) return <Typography color="text.secondary">Niko nije unet.</Typography>
  return (
    <Box sx={{ overflowX: 'auto' }}>
      <Table size="small">
        <TableBody>
          {rows.map((s) => (
            <TableRow key={s.id}>
              <TableCell sx={{ width: 110 }}><RoleChip role={s.role} muted={past} /></TableCell>
              <TableCell>
                <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                  <Link component={RouterLink} to={`/people/${s.person.id}`} underline="hover" sx={{ fontWeight: 600 }}>{personName(s.person)}</Link>
                  <DemoBadge source={s.data_source} />
                  {s.is_backup && <Chip size="small" variant="outlined" label="zamena" sx={{ height: 20 }} />}
                </Stack>
                {s.person.specialty && <Typography variant="caption" color="text.secondary">{s.person.specialty}</Typography>}
              </TableCell>
              <TableCell sx={{ whiteSpace: 'nowrap' }}>
                <Typography variant="body2">{formatPeriod(s.start_date, s.end_date)}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {formatMonths(s.tenure_months)}{s.research_fte != null && ` · ${Math.round(s.research_fte * 100)}% istraživanje`}
                </Typography>
              </TableCell>
              <TableCell>
                {!past && (
                  <Stack direction="row" spacing={0.5} sx={{ flexWrap: 'wrap' }}>
                    <GcpChip valid={s.gcp_valid} />
                    {!s.has_backup && (
                      <Tooltip title="Nema drugog aktivnog člana tima u istoj ulozi">
                        <Chip size="small" variant="outlined" label="bez zamene" sx={{ height: 22 }} />
                      </Tooltip>
                    )}
                  </Stack>
                )}
              </TableCell>
              <TableCell align="right">
                {canEdit(s) && <IconButton size="small" onClick={() => onEdit(s)}><EditIcon fontSize="small" /></IconButton>}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Box>
  )
}
