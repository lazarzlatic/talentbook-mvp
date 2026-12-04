// Types mirror backend/app/schemas.py
export type Role = 'PI' | 'SUB_I' | 'CRC' | 'STUDY_NURSE' | 'PHARMACIST'
export const ROLES: Role[] = ['PI', 'SUB_I', 'CRC', 'STUDY_NURSE', 'PHARMACIST']
export const ROLE_LABEL: Record<string, string> = {
  PI: 'PI', SUB_I: 'Sub-I', CRC: 'CRC', STUDY_NURSE: 'Study Nurse', PHARMACIST: 'Farmaceut',
}
export const AVAILABILITY_LABEL: Record<string, string> = {
  AVAILABLE: 'Prima nove studije', LIMITED: 'Ograničeno', NOT_AVAILABLE: 'Ne prima nove studije',
}
export const QUAL_LABEL: Record<string, string> = { GCP: 'GCP', LICENSE: 'Licenca', IATA: 'IATA', OTHER: 'Ostalo' }

export interface Owned { organization_id: number | null; data_source: string }

export interface Organization { id: number; name: string; kind: string; country: string | null; is_active: boolean }
export interface Me {
  id: number; email: string; full_name: string; role: 'APP_ADMIN' | 'CRO_ADMIN'
  organization_id: number | null; organization: Organization | null
}

export interface AreaRef { id: number; name: string }
export interface Area extends AreaRef { mkb_ranges: string[]; indication_count: number }
export interface Indication { id: number; code: string; name: string; name_sr: string; chapter: string | null; therapeutic_area: AreaRef | null }

export interface EmployerRef { id: number; name: string; kind: string; city: string | null }
export interface Employer extends Owned {
  id: number; name: string; kind: string; industry: string | null; location: string | null
  city: string | null; country: string | null; is_public: boolean | null; website: string | null
}
export interface EmployerListItem extends Employer { people_count: number; current_count: number; site_count: number }
export interface SiteRef { id: number; name: string; city: string | null }
export interface EmployerDetail extends Employer {
  people: { person_id: number; name: string; title: string; start_date: string; end_date: string | null; months: number }[]
  sites: SiteRef[]
}
export interface School { id: number; name: string; location: string | null }
export interface SkillListItem { id: number; name: string; category: string | null; people_count: number }

export interface PersonRef { id: number; first_name: string; last_name: string; title: string | null; specialty: string | null; data_source: string }
export interface Staff extends Owned {
  id: number; site_id: number; person: PersonRef; role: Role; start_date: string; end_date: string | null
  research_fte: number | null; is_backup: boolean; tenure_months: number; has_backup: boolean; gcp_valid: boolean
}
export interface SiteIndication extends Owned { id: number; indication: Indication; patients_per_year: number | null; source: string }
export interface Site extends Owned {
  id: number; name: string; employer: EmployerRef; city: string | null; country: string | null; equipment: string[]
  ec_turnaround_days: number | null; contract_turnaround_days: number | null; notes: string | null
}
export interface SiteListItem extends Site { current_staff: number; roles_present: Role[]; indication_count: number }
export interface SiteProfile extends Site {
  indications: SiteIndication[]; staff_current: Staff[]; staff_past: Staff[]; missing_roles: Role[]
  studies: SiteStudyRow[]; experience: AreaExperience[]; compliance: Compliance[]; ratings: DimensionSummary[]
}
export interface SiteInput {
  employer_id?: number | null; employer_name?: string | null; name: string; city: string | null; country: string | null
  equipment: string[]; ec_turnaround_days: number | null; contract_turnaround_days: number | null; notes: string | null
}
export interface StaffInput { person_id: number; role: Role; start_date: string; end_date: string | null; research_fte: number | null; is_backup: boolean }

export interface Employment { id: number; employer: EmployerRef; title: string; start_date: string; end_date: string | null; description: string | null; months: number }
export interface Education { id: number; school: School; degree: string | null; field_of_study: string | null; start_year: number | null; end_year: number | null }
export interface PersonSkill { skill_id: number; name: string; category: string | null; level: number; years: number | null }
export interface Qualification extends Owned {
  id: number; type: string; name: string | null; issued_on: string | null; expires_on: string | null; issuer: string | null
  status: 'VALID' | 'EXPIRING' | 'EXPIRED' | 'NO_EXPIRY'
}
export interface SiteRole {
  id: number; site: SiteRef; employer: EmployerRef; role: Role; start_date: string; end_date: string | null
  research_fte: number | null; is_backup: boolean; tenure_months: number
}

export interface PersonInput {
  first_name: string; last_name: string; title: string | null; specialty: string | null; subspecialty: string | null
  headline: string | null; email: string | null; location: string | null; summary: string | null; languages: string[]
  consent_basis: 'CONSENT' | 'LEGITIMATE_INTEREST'; consent_date: string | null; visible_to_cro: boolean
}
export interface Person extends PersonInput, Owned { id: number }
export interface PersonProfile extends Person {
  employments: Employment[]; educations: Education[]; skills: PersonSkill[]; qualifications: Qualification[]
  indications: { id: number; indication: Indication; years: number | null }[]
  site_roles: SiteRole[]
  availability: { status: string | null; max_new_studies: number | null; updated_at: string | null; unconfirmed: boolean }
  gcp_valid: boolean; gcp_expiring: boolean; total_experience_months: number
  studies: StudyParticipation[]; active_studies: number; compliance: Compliance[]; ratings: DimensionSummary[]; debarred: boolean
}

export interface EmploymentInput { employer_id?: number | null; employer_name?: string | null; title: string; start_date: string; end_date: string | null; description: string | null }
export interface EducationInput { school_id?: number | null; school_name?: string | null; degree: string | null; field_of_study: string | null; start_year: number | null; end_year: number | null }
export interface PersonSkillInput { name: string; level: number; years: number | null }
export interface QualificationInput { type: string; name: string | null; issued_on: string | null; expires_on: string | null; issuer: string | null }

export interface MatchedSkill { name: string; level: number }
export interface PersonSearchItem extends Owned {
  id: number; first_name: string; last_name: string; title: string | null; specialty: string | null; headline: string | null
  location: string | null; current_title: string | null; current_employer: string | null; total_experience_months: number
  matched_skills: MatchedSkill[]; top_skills: MatchedSkill[]; score: number
  current_roles: { site_id: number; site_name: string; city: string | null; role: Role; is_backup: boolean; tenure_months: number }[]
  areas: string[]; gcp_valid: boolean; gcp_expiring: boolean; availability: string | null; availability_unconfirmed: boolean
}
export interface SearchResult { total: number; items: PersonSearchItem[] }
export interface SearchParams {
  skills: string[]; mode: 'all' | 'any'; min_level: number; q: string
  employer_id: number | null; current_only: boolean; school_id: number | null
  min_years: number | null; location: string; limit: number; offset: number
  role: Role | ''; city: string; therapeutic_area_id: number | null; indication_id: number | null
  gcp_valid: boolean; available_only: boolean; min_tenure_months: number | null
}

// ---------------------------------------------------------------- FR-08 "Nađi tim"
export type WeightKey = 'patients' | 'experience' | 'performance' | 'capacity' | 'startup' | 'cooperation'
export interface SiteSearchInput {
  indication_id: number; phase: string | null; country: string | null; city: string | null; patients_needed: number | null
  required_roles: Role[]; required_equipment: string[]; required_skills: string[]; languages: string[]
  weights: Record<WeightKey, number>; limit: number; offset: number
}
export interface ScorePart { key: WeightKey; label: string; weight: number; score: number | null; has_data: boolean; points: number | null; detail: string }
export interface SearchBadge { code: string; label: string; tone: 'success' | 'warning' | 'error' | 'info' | 'default' }
export interface SiteSearchItem {
  site: SiteRef; employer: EmployerRef
  pi: { id: number; name: string; specialty: string | null; data_source: string; studies_in_indication: number; studies_in_area: number
    active_studies: number; availability: string | null; gcp_valid: boolean; gcp_expiring: boolean }
  team: { role: Role; person_id: number; name: string; is_backup: boolean; tenure_months: number; gcp_valid: boolean; data_source: string }[]
  patients_per_year: number | null; score: number; parts: ScorePart[]; missing_parts: WeightKey[]; missing_roles: Role[]; badges: SearchBadge[]
}
export interface SiteSearchResult {
  total: number; weights: Record<WeightKey, number>; excluded: { code: string; label: string; count: number }[]; items: SiteSearchItem[]
}
export interface Shortlist extends Owned {
  id: number; name: string; note: string | null; indication: Indication | null; search_profile: SiteSearchInput
  created_at: string; item_count: number
}
export interface ShortlistItem extends Owned {
  id: number; site: SiteRef; employer: EmployerRef; position: number; note: string | null
  passes_filters: boolean; result: SiteSearchItem | null; from_snapshot: boolean
}
export interface ShortlistDetail extends Shortlist { items: ShortlistItem[] }
export interface SearchOptions { equipment: string[]; weights: Record<WeightKey, number>; weight_labels: Record<WeightKey, string> }

// ---------------------------------------------------------------- session (token + APP_ADMIN organization filter)
const TOKEN_KEY = 'tb.token'
const ORG_KEY = 'tb.org'

function storageGet(k: string): string | null {
  try { return localStorage.getItem(k) } catch { return null }
}
function storageSet(k: string, v: string | null) {
  try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v) } catch { /* private mode */ }
}

export const session = {
  get token() { return storageGet(TOKEN_KEY) },
  set token(v: string | null) { storageSet(TOKEN_KEY, v) },
  get orgFilter(): number | null { const v = storageGet(ORG_KEY); return v ? Number(v) : null },
  set orgFilter(v: number | null) { storageSet(ORG_KEY, v === null ? null : String(v)) },
  onUnauthorized: () => {},
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (session.token) headers.Authorization = `Bearer ${session.token}`
  // APP_ADMIN organization filter applies to every request (backend ignores it for CRO_ADMIN)
  if (session.orgFilter) url += (url.includes('?') ? '&' : '?') + `organization_id=${session.orgFilter}`
  const res = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  if (res.status === 401 && !url.startsWith('/api/auth/login')) session.onUnauthorized()
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`
    try {
      const data = await res.json()
      msg = typeof data.detail === 'string' ? data.detail : data.detail?.map((d: { msg: string }) => d.msg).join('; ') ?? msg
    } catch { /* keep status text */ }
    throw new Error(msg)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export function searchQuery(p: Partial<SearchParams>): string {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(p)) {
    if (v === null || v === undefined || v === '' || v === false) continue
    if (Array.isArray(v)) v.forEach((x) => qs.append(k, String(x)))
    else qs.set(k, String(v))
  }
  return qs.toString()
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; user: Me }>('POST', '/api/auth/login', { email, password }),
  me: () => request<Me>('GET', '/api/auth/me'),
  organizations: () => request<Organization[]>('GET', '/api/organizations'),

  indications: (q: string, areaId?: number | null) =>
    request<Indication[]>('GET', `/api/indications?${searchQuery({ q, area_id: areaId ?? undefined } as never)}`),
  indicationSource: () => request<{ source: string; codes: number }>('GET', '/api/indications/source'),
  areas: () => request<Area[]>('GET', '/api/therapeutic-areas'),

  search: (p: Partial<SearchParams>) => request<SearchResult>('GET', `/api/people?${searchQuery(p)}`),
  person: (id: number) => request<PersonProfile>('GET', `/api/people/${id}`),
  createPerson: (b: PersonInput) => request<PersonProfile>('POST', '/api/people', b),
  updatePerson: (id: number, b: PersonInput) => request<PersonProfile>('PUT', `/api/people/${id}`, b),
  deletePerson: (id: number) => request<void>('DELETE', `/api/people/${id}`),
  addQualification: (pid: number, b: QualificationInput) => request<PersonProfile>('POST', `/api/people/${pid}/qualifications`, b),
  updateQualification: (pid: number, id: number, b: QualificationInput) => request<PersonProfile>('PUT', `/api/people/${pid}/qualifications/${id}`, b),
  deleteQualification: (pid: number, id: number) => request<PersonProfile>('DELETE', `/api/people/${pid}/qualifications/${id}`),
  setAvailability: (pid: number, b: { availability_status: string; max_new_studies: number | null }) =>
    request<PersonProfile>('PUT', `/api/people/${pid}/availability`, b),
  setPersonIndications: (pid: number, b: { indication_id: number; years: number | null }[]) =>
    request<PersonProfile>('PUT', `/api/people/${pid}/indications`, b),

  addEmployment: (pid: number, b: EmploymentInput) => request<PersonProfile>('POST', `/api/people/${pid}/employments`, b),
  updateEmployment: (id: number, b: EmploymentInput) => request<PersonProfile>('PUT', `/api/employments/${id}`, b),
  deleteEmployment: (id: number) => request<PersonProfile>('DELETE', `/api/employments/${id}`),
  addEducation: (pid: number, b: EducationInput) => request<PersonProfile>('POST', `/api/people/${pid}/educations`, b),
  updateEducation: (id: number, b: EducationInput) => request<PersonProfile>('PUT', `/api/educations/${id}`, b),
  deleteEducation: (id: number) => request<PersonProfile>('DELETE', `/api/educations/${id}`),
  setSkills: (pid: number, b: PersonSkillInput[]) => request<PersonProfile>('PUT', `/api/people/${pid}/skills`, b),

  sites: (q?: string) => request<SiteListItem[]>('GET', `/api/sites?${searchQuery({ q } as never)}`),
  site: (id: number) => request<SiteProfile>('GET', `/api/sites/${id}`),
  createSite: (b: SiteInput) => request<SiteProfile>('POST', '/api/sites', b),
  updateSite: (id: number, b: SiteInput) => request<SiteProfile>('PUT', `/api/sites/${id}`, b),
  setSiteIndications: (id: number, b: { indication_id: number; patients_per_year: number | null; source: string }[]) =>
    request<SiteProfile>('PUT', `/api/sites/${id}/indications`, b),
  addStaff: (siteId: number, b: StaffInput) => request<SiteProfile>('POST', `/api/sites/${siteId}/staff`, b),
  updateStaff: (id: number, b: Omit<StaffInput, 'person_id'>) => request<SiteProfile>('PUT', `/api/site-staff/${id}`, b),
  deleteStaff: (id: number) => request<void>('DELETE', `/api/site-staff/${id}`),

  employers: (kind?: string) => request<EmployerListItem[]>('GET', `/api/employers?${searchQuery({ kind } as never)}`),
  employer: (id: number) => request<EmployerDetail>('GET', `/api/employers/${id}`),
  schools: () => request<School[]>('GET', '/api/schools'),
  skills: () => request<SkillListItem[]>('GET', '/api/skills'),

  searchSites: (b: SiteSearchInput) => request<SiteSearchResult>('POST', '/api/search/sites', b),
  searchOptions: () => request<SearchOptions>('GET', '/api/search/options'),

  shortlists: () => request<Shortlist[]>('GET', '/api/shortlists'),
  shortlist: (id: number) => request<ShortlistDetail>('GET', `/api/shortlists/${id}`),
  createShortlist: (b: { name: string; note: string | null; search_profile: SiteSearchInput }) =>
    request<ShortlistDetail>('POST', '/api/shortlists', b),
  updateShortlist: (id: number, b: { name: string; note: string | null }) => request<ShortlistDetail>('PUT', `/api/shortlists/${id}`, b),
  deleteShortlist: (id: number) => request<void>('DELETE', `/api/shortlists/${id}`),
  addShortlistItem: (id: number, b: { site_id: number; note: string | null }) => request<ShortlistDetail>('POST', `/api/shortlists/${id}/items`, b),
  updateShortlistItem: (id: number, note: string | null) => request<ShortlistDetail>('PUT', `/api/shortlist-items/${id}`, { note }),
  deleteShortlistItem: (id: number) => request<ShortlistDetail>('DELETE', `/api/shortlist-items/${id}`),
  exportShortlist: (id: number) => download(`/api/shortlists/${id}/export.csv`, `uzi-izbor-${id}.csv`),
  exportPerson: (id: number) => download(`/api/people/${id}/export`, `osoba-${id}.json`),
}

/** Authenticated file download (CSV, JSON): fetch with the token, then save through a temporary link. */
async function download(url: string, filename: string): Promise<void> {
  const headers: Record<string, string> = {}
  if (session.token) headers.Authorization = `Bearer ${session.token}`
  if (session.orgFilter) url += (url.includes('?') ? '&' : '?') + `organization_id=${session.orgFilter}`
  const res = await fetch(url, { headers })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  const href = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = href
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}

export function formatMonths(m: number): string {
  const y = Math.floor(m / 12)
  const r = m % 12
  if (!y) return `${r} mes.`
  return r ? `${y} god. ${r} mes.` : `${y} god.`
}

export function formatDate(d: string | null): string {
  return d ? new Date(d).toLocaleDateString('sr-Latn-RS', { day: 'numeric', month: 'numeric', year: 'numeric' }) : ''
}

export function formatPeriod(start: string, end: string | null): string {
  const f = (d: string) => new Date(d).toLocaleDateString('sr-Latn-RS', { month: 'short', year: 'numeric' })
  return `${f(start)} – ${end ? f(end) : 'danas'}`
}

export const LEVELS = ['', 'Početnik', 'Osnovno', 'Srednje', 'Napredno', 'Ekspert']

export function personName(p: { first_name: string; last_name: string; title?: string | null }): string {
  return [p.title, p.first_name, p.last_name].filter(Boolean).join(' ')
}

// ---------------------------------------------------------------- iteration 2: studies, ratings, compliance
export const STATUS_LABEL: Record<string, string> = {
  IDENTIFIED: 'Identifikovan', FEASIBILITY: 'Feasibility', QUALIFIED: 'Kvalifikovan', SELECTED: 'Izabran', NOT_SELECTED: 'Nije izabran',
  START_UP: 'Start-up', ACTIVATED: 'Aktiviran', ENROLLING: 'Uključuje', FOLLOW_UP: 'Praćenje', CLOSED: 'Zatvoren', HALTED: 'Obustavljen',
}
export const STATUSES = Object.keys(STATUS_LABEL)
export const DIMENSION_LABEL: Record<string, string> = {
  RESPONSIVENESS: 'Odziv', COMMUNICATION: 'Komunikacija', TIMELINESS: 'Poštovanje rokova', DATA_QUALITY: 'Kvalitet podataka',
  PROTOCOL_ADHERENCE: 'Poštovanje protokola', COMMITMENT: 'Posvećenost',
}
export const COMPLIANCE_LABEL: Record<string, string> = {
  AUDIT_FINDING: 'Nalaz audita', INSPECTION_483: 'Inspekcija (483)', WARNING_LETTER: 'Warning letter', DEBARMENT: 'Lista zabrana', OTHER: 'Ostalo',
}
export const SEVERITY_LABEL: Record<string, string> = { MINOR: 'manji', MAJOR: 'veći', CRITICAL: 'kritičan' }

export interface Study extends Owned {
  id: number; title: string; protocol_code: string | null; public_id: string | null; sponsor_name: string | null
  cro_name: string | null; phase: string | null; phase_label: string | null; indication: Indication | null
  therapeutic_area: AreaRef | null; conditions: string[]; public_status: string | null; submitted_on: string | null
  start_date: string | null; end_date: string | null; year: number | null; is_confidential: boolean; masked: boolean
  source_ref: string | null
}
export interface StudyListItem extends Study { site_count: number }
export interface Derived {
  enrollment_ratio: number | null; retention_rate: number | null; deviation_rate: number | null
  days_to_activation: number | null; days_to_first_patient: number | null; feasibility_response_days: number | null
}
export interface StudySiteSummary extends Owned {
  id: number; status: string; site: SiteRef; employer: EmployerRef; selected_on: string | null; activated_on: string | null
  first_patient_on: string | null; target_enrollment: number | null; randomized: number | null; derived: Derived
}
export interface StudyDetail extends Study { sites: StudySiteSummary[] }
export interface SiteStudyRow extends StudySiteSummary { study: Study }
export interface DimensionSummary { dimension: string; average: number | null; count: number }
export interface Rating extends Owned {
  id: number; study_site_id: number; person_id: number | null; dimension: string; score: number; comment: string | null
  replaces_id: number | null; created_by: number | null; created_at: string; replaced: boolean
}
export interface StudyRole extends Owned { id: number; person: PersonRef; role: string; start_date: string | null; end_date: string | null }
export interface StudySiteDetail extends StudySiteSummary {
  study: Study; feasibility_sent_on: string | null; feasibility_returned_on: string | null; last_patient_on: string | null
  closed_on: string | null; screened: number | null; screen_failed: number | null; discontinued: number | null
  major_deviations: number | null; avg_query_response_days: number | null; roles: StudyRole[]
  ratings: { summary: DimensionSummary[]; items: Rating[] }; is_public: boolean
}
export interface Compliance extends Owned {
  id: number; site_id: number | null; person_id: number | null; type: string; severity: string | null
  found_on: string; resolved_on: string | null; note: string | null; active: boolean
}
export interface StudyParticipation { id: number; role: string; start_date: string | null; end_date: string | null; study_site_id: number; status: string; study: Study; site: SiteRef }
export interface AreaExperience { area: string | null; public_studies: number; own_studies: number }
export interface StudyInput {
  title: string; protocol_code: string | null; public_id: string | null; sponsor_name: string | null; cro_name: string | null
  phase: string | null; indication_id: number | null; submitted_on: string | null; start_date: string | null; end_date: string | null
  is_confidential: boolean
}
export type StudySiteInput = Record<string, string | number | null> & { status: string; site_id?: number }
export interface ImportRun { id: number; source: string; source_file: string | null; started_at: string; finished_at: string | null; created: number; updated: number; skipped: number; errors: Record<string, unknown>[] }

export const studyApi = {
  list: (p: Record<string, unknown>) => request<{ total: number; items: StudyListItem[] }>('GET', `/api/studies?${searchQuery(p as never)}`),
  get: (id: number) => request<StudyDetail>('GET', `/api/studies/${id}`),
  create: (b: StudyInput) => request<StudyDetail>('POST', '/api/studies', b),
  update: (id: number, b: StudyInput) => request<StudyDetail>('PUT', `/api/studies/${id}`, b),
  addSite: (id: number, b: StudySiteInput) => request<StudySiteDetail>('POST', `/api/studies/${id}/sites`, b),
  studySite: (id: number) => request<StudySiteDetail>('GET', `/api/study-sites/${id}`),
  updateStudySite: (id: number, b: StudySiteInput) => request<StudySiteDetail>('PUT', `/api/study-sites/${id}`, b),
  addRole: (id: number, b: { person_id: number; role: string; start_date: string | null; end_date: string | null }) =>
    request<StudySiteDetail>('POST', `/api/study-sites/${id}/roles`, b),
  rate: (id: number, b: { person_id: number | null; dimension: string; score: number; comment: string | null; replaces_id: number | null }) =>
    request<Rating>('POST', `/api/study-sites/${id}/ratings`, b),
  addFlag: (b: Partial<Compliance>) => request<Compliance>('POST', '/api/compliance-flags', b),
  updateFlag: (id: number, b: Partial<Compliance>) => request<Compliance>('PUT', `/api/compliance-flags/${id}`, b),
  unmapped: () => request<{ id: number; public_id: string | null; title: string; conditions: string[]; data_source: string }[]>('GET', '/api/admin/unmapped-studies?limit=200'),
  mapIndication: (id: number, indication_id: number) => request<StudyDetail>('PUT', `/api/studies/${id}/indication`, { indication_id }),
  importRuns: () => request<ImportRun[]>('GET', '/api/import-runs'),
}

export function pct(v: number | null): string {
  return v == null ? '—' : `${Math.round(v * 100)}%`
}
