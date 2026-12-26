import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router'
import { setUnauthorizedHandler } from './api/client'
import LoginPage from './auth/LoginPage'
import { getToken } from './auth/token'
import SettingsPage from './SettingsPage'
import DonePage from './workout/DonePage'
import TargetsPage from './workout/TargetsPage'
import TodayPage from './workout/TodayPage'
import WorkoutPage from './workout/WorkoutPage'

export default function App() {
  const navigate = useNavigate()
  const [signedIn, setSignedIn] = useState(() => getToken() !== null)

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setSignedIn(false)
      navigate('/login')
    })
  }, [navigate])

  if (!signedIn) {
    return (
      <Routes>
        <Route path="*" element={<LoginPage onSignedIn={() => setSignedIn(true)} />} />
      </Routes>
    )
  }
  return (
    <Routes>
      <Route path="/" element={<TodayPage />} />
      <Route path="/workout" element={<WorkoutPage />} />
      <Route path="/done/:sessionId" element={<DonePage />} />
      <Route path="/targets/:templateId" element={<TargetsPage />} />
      <Route path="/settings" element={<SettingsPage onSignedOut={() => setSignedIn(false)} />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
