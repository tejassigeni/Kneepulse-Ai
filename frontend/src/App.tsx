import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/AppLayout'
import { usePatientDashboard } from './hooks/usePatientDashboard'
import { PatientOverviewPage } from './pages/PatientOverviewPage'
import { PatientProfilePage } from './pages/PatientProfilePage'
import { PatientSessionsPage } from './pages/PatientSessionsPage'

export function AppRoutes() {
  const state = usePatientDashboard()

  return (
    <AppLayout
      patients={state.patients}
      selectedPatientId={state.selectedPatientId}
      onSelectPatient={state.setSelectedPatientId}
      onRefresh={() => void state.refreshAll()}
      loading={state.loading}
      error={state.error}
      actionMessage={state.actionMessage}
      onClearMessages={state.clearMessages}
    >
      <Routes>
        <Route path="/" element={<Navigate to="/patient" replace />} />
        <Route path="/patient" element={<PatientOverviewPage state={state} />} />
        <Route path="/patient/sessions" element={<PatientSessionsPage state={state} />} />
        <Route path="/patient/profile" element={<PatientProfilePage state={state} />} />
        <Route path="*" element={<Navigate to="/patient" replace />} />
      </Routes>
    </AppLayout>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
