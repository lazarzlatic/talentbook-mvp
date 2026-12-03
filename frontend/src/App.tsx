import { AppBar, Box, Button, Container, Toolbar, Typography } from '@mui/material'
import PersonAddIcon from '@mui/icons-material/PersonAdd'
import { useState } from 'react'
import { NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import PersonFormDialog from './components/PersonFormDialog'
import EmployerPage from './pages/EmployerPage'
import EmployersPage from './pages/EmployersPage'
import PersonPage from './pages/PersonPage'
import SearchPage from './pages/SearchPage'
import SkillsPage from './pages/SkillsPage'

const nav = [
  { to: '/', label: 'People' },
  { to: '/skills', label: 'Skills' },
  { to: '/employers', label: 'Employers' },
]

export default function App() {
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()

  return (
    <Box sx={{ minHeight: '100vh' }}>
      <AppBar position="sticky" color="inherit" elevation={0} sx={{ borderBottom: '1px solid #e1e5ea' }}>
        <Toolbar sx={{ gap: 1 }}>
          <Typography variant="h6" sx={{ fontWeight: 800, color: 'primary.main', mr: 3 }}>TalentBook</Typography>
          {nav.map((n) => (
            <Button
              key={n.to}
              component={NavLink}
              to={n.to}
              end={n.to === '/'}
              color="inherit"
              sx={{ '&.active': { color: 'primary.main', fontWeight: 700 } }}
            >
              {n.label}
            </Button>
          ))}
          <Box sx={{ flex: 1 }} />
          <Button variant="contained" startIcon={<PersonAddIcon />} onClick={() => setCreating(true)}>
            Add person
          </Button>
        </Toolbar>
      </AppBar>
      <Container maxWidth="lg" sx={{ py: 3 }}>
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/people/:id" element={<PersonPage />} />
          <Route path="/skills" element={<SkillsPage />} />
          <Route path="/employers" element={<EmployersPage />} />
          <Route path="/employers/:id" element={<EmployerPage />} />
        </Routes>
      </Container>
      <PersonFormDialog
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(p) => { setCreating(false); navigate(`/people/${p.id}`) }}
      />
    </Box>
  )
}
