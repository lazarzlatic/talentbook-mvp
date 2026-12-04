import {
  AppBar, Box, Button, Container, Divider, IconButton, ListItemIcon, Menu, MenuItem, TextField, Toolbar, Typography,
} from '@mui/material'
import AccountCircle from '@mui/icons-material/AccountCircle'
import LogoutIcon from '@mui/icons-material/Logout'
import MenuIcon from '@mui/icons-material/Menu'
import PersonAddIcon from '@mui/icons-material/PersonAdd'
import { useEffect, useState } from 'react'
import { NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { api } from './api'
import { useAuth } from './auth'
import { Loading } from './components/common'
import PersonFormDialog from './components/PersonFormDialog'
import EmployerPage from './pages/EmployerPage'
import EmployersPage from './pages/EmployersPage'
import FindTeamPage from './pages/FindTeamPage'
import LoginPage from './pages/LoginPage'
import PersonPage from './pages/PersonPage'
import SearchPage from './pages/SearchPage'
import ShortlistPage from './pages/ShortlistPage'
import ShortlistsPage from './pages/ShortlistsPage'
import SitePage from './pages/SitePage'
import SitesPage from './pages/SitesPage'
import SkillsPage from './pages/SkillsPage'
import AdminPage from './pages/AdminPage'
import StudiesPage from './pages/StudiesPage'
import StudyPage from './pages/StudyPage'
import StudySitePage from './pages/StudySitePage'

const nav = [
  { to: '/', label: 'Nađi tim' },
  { to: '/shortlists', label: 'Uži izbor' },
  { to: '/people', label: 'Ljudi' },
  { to: '/sites', label: 'Centri' },
  { to: '/studies', label: 'Studije' },
  { to: '/employers', label: 'Ustanove' },
  { to: '/skills', label: 'Veštine' },
]

export default function App() {
  const { me, loading, logout, orgFilter, setOrgFilter, organizations, version } = useAuth()
  const [creating, setCreating] = useState(false)
  const [userMenu, setUserMenu] = useState<HTMLElement | null>(null)
  const [navMenu, setNavMenu] = useState<HTMLElement | null>(null)
  const [source, setSource] = useState<string | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    if (me) api.indicationSource().then((r) => setSource(r.source)).catch(() => setSource(null))
  }, [me])

  if (loading) return <Loading />
  if (!me) return <LoginPage />

  const links = me.role === 'APP_ADMIN' ? [...nav, { to: '/admin', label: 'Admin' }] : nav
  const orgName = me.role === 'APP_ADMIN' ? 'Administrator aplikacije' : me.organization?.name

  return (
    <Box sx={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <AppBar position="sticky" color="inherit" elevation={0} sx={{ borderBottom: '1px solid #e1e5ea' }}>
        <Toolbar sx={{ gap: 1, flexWrap: 'wrap', py: { xs: 1, md: 0 } }}>
          <IconButton sx={{ display: { md: 'none' } }} onClick={(e) => setNavMenu(e.currentTarget)}><MenuIcon /></IconButton>
          <Typography variant="h6" sx={{ fontWeight: 800, color: 'primary.main', mr: 2 }}>TalentBook</Typography>
          <Box sx={{ display: { xs: 'none', md: 'flex' }, gap: 0.5 }}>
            {links.map((n) => (
              <Button key={n.to} component={NavLink} to={n.to} end={n.to === '/'} color="inherit"
                sx={{ '&.active': { color: 'primary.main', fontWeight: 700 } }}>
                {n.label}
              </Button>
            ))}
          </Box>
          <Box sx={{ flex: 1 }} />
          {me.role === 'APP_ADMIN' && (
            <TextField
              select size="small" label="Organizacija" value={orgFilter ?? ''} sx={{ minWidth: 190 }}
              onChange={(e) => setOrgFilter(e.target.value === '' ? null : Number(e.target.value))}
            >
              <MenuItem value="">Sve</MenuItem>
              {organizations.map((o) => <MenuItem key={o.id} value={o.id}>{o.name}</MenuItem>)}
            </TextField>
          )}
          <Button variant="contained" startIcon={<PersonAddIcon />} onClick={() => setCreating(true)}>
            <Box component="span" sx={{ display: { xs: 'none', sm: 'inline' } }}>Dodaj osobu</Box>
          </Button>
          <Button color="inherit" startIcon={<AccountCircle />} onClick={(e) => setUserMenu(e.currentTarget)} sx={{ textAlign: 'left' }}>
            <Box sx={{ display: { xs: 'none', sm: 'block' }, lineHeight: 1.2 }}>
              <Typography variant="body2" sx={{ fontWeight: 600 }}>{me.full_name}</Typography>
              <Typography variant="caption" color="text.secondary">{orgName}</Typography>
            </Box>
          </Button>
          <Menu anchorEl={userMenu} open={!!userMenu} onClose={() => setUserMenu(null)}>
            <MenuItem disabled>
              <Box>
                <Typography variant="body2">{me.email}</Typography>
                <Typography variant="caption">{orgName}</Typography>
              </Box>
            </MenuItem>
            <Divider />
            <MenuItem onClick={() => { setUserMenu(null); logout(); navigate('/') }}>
              <ListItemIcon><LogoutIcon fontSize="small" /></ListItemIcon>Odjava
            </MenuItem>
          </Menu>
          <Menu anchorEl={navMenu} open={!!navMenu} onClose={() => setNavMenu(null)}>
            {links.map((n) => <MenuItem key={n.to} onClick={() => { setNavMenu(null); navigate(n.to) }}>{n.label}</MenuItem>)}
          </Menu>
        </Toolbar>
      </AppBar>
      <Container maxWidth="lg" sx={{ py: 3, flex: 1 }} key={version}>
        <Routes>
          <Route path="/" element={<FindTeamPage />} />
          <Route path="/people" element={<SearchPage />} />
          <Route path="/shortlists" element={<ShortlistsPage />} />
          <Route path="/shortlists/:id" element={<ShortlistPage />} />
          <Route path="/people/:id" element={<PersonPage />} />
          <Route path="/sites" element={<SitesPage />} />
          <Route path="/sites/:id" element={<SitePage />} />
          <Route path="/skills" element={<SkillsPage />} />
          <Route path="/studies" element={<StudiesPage />} />
          <Route path="/studies/:id" element={<StudyPage />} />
          <Route path="/study-sites/:id" element={<StudySitePage />} />
          <Route path="/admin" element={<AdminPage />} />
          <Route path="/employers" element={<EmployersPage />} />
          <Route path="/employers/:id" element={<EmployerPage />} />
        </Routes>
      </Container>
      {source && (
        <Typography component="footer" variant="caption" color="text.secondary" sx={{ textAlign: 'center', p: 2 }}>
          Šifarnik indikacija: {source}. Podaci označeni sa „DEMO” su izmišljeni.
        </Typography>
      )}
      <PersonFormDialog
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(p) => { setCreating(false); navigate(`/people/${p.id}`) }}
      />
    </Box>
  )
}
