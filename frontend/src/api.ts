// Types mirror backend/app/schemas.py
export interface Employer { id: number; name: string; industry: string | null; location: string | null; website: string | null }
export interface EmployerListItem extends Employer { people_count: number; current_count: number }
export interface School { id: number; name: string; location: string | null }
export interface Skill { id: number; name: string; category: string | null }
export interface SkillListItem extends Skill { people_count: number }

export interface Employment {
  id: number; employer: Employer; title: string
  start_date: string; end_date: string | null; description: string | null; months: number
}
export interface Education {
  id: number; school: School; degree: string | null; field_of_study: string | null
  start_year: number | null; end_year: number | null
}
export interface PersonSkill { skill_id: number; name: string; category: string | null; level: number; years: number | null }

export interface PersonInput {
  first_name: string; last_name: string; headline: string | null
  email: string | null; location: string | null; summary: string | null
}
export interface Person extends PersonInput { id: number }
export interface PersonProfile extends Person {
  employments: Employment[]; educations: Education[]; skills: PersonSkill[]; total_experience_months: number
}

export interface EmploymentInput {
  employer_id?: number | null; employer_name?: string | null; title: string
  start_date: string; end_date: string | null; description: string | null
}
export interface EducationInput {
  school_id?: number | null; school_name?: string | null; degree: string | null
  field_of_study: string | null; start_year: number | null; end_year: number | null
}
export interface PersonSkillInput { name: string; level: number; years: number | null }

export interface MatchedSkill { name: string; level: number }
export interface PersonSearchItem {
  id: number; first_name: string; last_name: string; headline: string | null; location: string | null
  current_title: string | null; current_employer: string | null; total_experience_months: number
  matched_skills: MatchedSkill[]; top_skills: MatchedSkill[]; score: number
}
export interface SearchResult { total: number; items: PersonSearchItem[] }
export interface EmployerDetail extends Employer {
  people: { person_id: number; name: string; title: string; start_date: string; end_date: string | null; months: number }[]
}

export interface SearchParams {
  skills: string[]; mode: 'all' | 'any'; min_level: number; q: string
  employer_id: number | null; current_only: boolean; school_id: number | null
  min_years: number | null; location: string; limit: number; offset: number
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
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
  search: (p: Partial<SearchParams>) => request<SearchResult>('GET', `/api/people?${searchQuery(p)}`),
  person: (id: number) => request<PersonProfile>('GET', `/api/people/${id}`),
  createPerson: (b: PersonInput) => request<PersonProfile>('POST', '/api/people', b),
  updatePerson: (id: number, b: PersonInput) => request<PersonProfile>('PUT', `/api/people/${id}`, b),
  deletePerson: (id: number) => request<void>('DELETE', `/api/people/${id}`),

  addEmployment: (pid: number, b: EmploymentInput) => request<PersonProfile>('POST', `/api/people/${pid}/employments`, b),
  updateEmployment: (id: number, b: EmploymentInput) => request<PersonProfile>('PUT', `/api/employments/${id}`, b),
  deleteEmployment: (id: number) => request<PersonProfile>('DELETE', `/api/employments/${id}`),

  addEducation: (pid: number, b: EducationInput) => request<PersonProfile>('POST', `/api/people/${pid}/educations`, b),
  updateEducation: (id: number, b: EducationInput) => request<PersonProfile>('PUT', `/api/educations/${id}`, b),
  deleteEducation: (id: number) => request<PersonProfile>('DELETE', `/api/educations/${id}`),

  setSkills: (pid: number, b: PersonSkillInput[]) => request<PersonProfile>('PUT', `/api/people/${pid}/skills`, b),

  employers: () => request<EmployerListItem[]>('GET', '/api/employers'),
  employer: (id: number) => request<EmployerDetail>('GET', `/api/employers/${id}`),
  schools: () => request<School[]>('GET', '/api/schools'),
  skills: () => request<SkillListItem[]>('GET', '/api/skills'),
}

export function formatMonths(m: number): string {
  const y = Math.floor(m / 12)
  const r = m % 12
  if (!y) return `${r} mo`
  return r ? `${y} yr ${r} mo` : `${y} yr`
}

export function formatPeriod(start: string, end: string | null): string {
  const f = (d: string) => new Date(d).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })
  return `${f(start)} – ${end ? f(end) : 'Present'}`
}

export const LEVELS = ['', 'Beginner', 'Basic', 'Intermediate', 'Advanced', 'Expert']
